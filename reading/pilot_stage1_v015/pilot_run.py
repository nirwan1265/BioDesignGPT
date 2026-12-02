#!/usr/bin/env python3
"""Run 60 pinned dev questions with the unchanged stage-one 0.5 teacher protocol."""
import argparse,hashlib,importlib.metadata,math,os,subprocess,time,traceback
from collections import Counter
from pathlib import Path
from pilot_support import (VERSION,SET,artifact,selection,verify_source,verify_inputs,
                           frozen_tokens,frozen_run,sha,read,dump,write)

TEACHER=frozen_run.TEACHER
REVISION=frozen_run.REVISION

def summarize(rows):
    sizes=[r['minified_tokens'] for r in rows if isinstance(r.get('minified_tokens'),int)]
    complete=len(rows)==60 and len({r['id'] for r in rows})==60
    pending=Counter();review=Counter();errors=Counter()
    for row in rows:
        pending.update(row.get('pending_items_by_type',{}))
        review.update(item['code'] for item in row.get('validation',{}).get('review',[]))
        errors.update(item['code'] for item in row.get('validation',{}).get('errors',[]))
    p95=sorted(sizes)[math.ceil(.95*len(sizes))-1] if sizes else None
    return {'expected':60,'attempted':len(rows),'hard_error_free_count':sum(bool(r.get('hard_error_free')) for r in rows),
            'candidate_kept_count':sum(bool(r.get('hard_error_free')) and isinstance(r.get('minified_tokens'),int) and r['minified_tokens']<=700 for r in rows),
            'fully_resolved_count':sum(bool(r.get('fully_resolved')) for r in rows),
            'pending_items_by_type':dict(sorted(pending.items())),'review_items_by_type':dict(sorted(review.items())),
            'hard_errors_by_type':dict(sorted(errors.items())),
            'p95_minified_tokens':p95,'max_minified_tokens':max(sizes) if sizes else None,
            'size_gate_passed':complete and len(sizes)==60 and max(sizes)<=700 and p95<=640,
            'complete':complete,'meaning_review':'pending','bulk_labelling_authorized':False}

def run(directory,job):
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_DATASETS_OFFLINE='1',VLLM_NO_USAGE_STATS='1')
    token=read(artifact(directory,'tokens',job))
    if not token['passed'] or token['job_id']!=job or token['set']!=SET or token['input_hashes']!=verify_inputs():
        raise ValueError('Pilot token gate, job or frozen input hashes mismatch')
    verify_source()
    if importlib.metadata.version('vllm').split('.')[:2]!=['0','33']:
        raise ValueError('Requires vLLM 0.33.x')
    from huggingface_hub import snapshot_download
    from transformers import AutoTokenizer,AutoConfig
    from vllm import LLM,SamplingParams
    from vllm.config import StructuredOutputsConfig
    from vllm.engine.arg_utils import EngineArgs
    from vllm.sampling_params import StructuredOutputsParams
    from vllm.v1.structured_output.backend_xgrammar import XgrammarBackend,has_xgrammar_unsupported_json_features
    from vllm.v1.structured_output.backend_types import StructuredOutputOptions
    snapshot=Path(snapshot_download(TEACHER,revision=REVISION,local_files_only=True)).resolve()
    if snapshot.name!=REVISION:raise ValueError('Cached teacher revision differs from pin')
    tok=AutoTokenizer.from_pretrained(str(snapshot),local_files_only=True,trust_remote_code=False)
    pinned=read(frozen_tokens.TOKENIZER_MANIFEST)
    for name in ('tokenizer.json','tokenizer_config.json','chat_template.jinja'):
        if sha(Path(token['tokenizer_path'])/name)!=pinned['files']['hf/'+name]['sha256']:
            raise ValueError('r3 tokenizer changed after pilot token measurement')
    r3=AutoTokenizer.from_pretrained(token['tokenizer_path'],local_files_only=True,trust_remote_code=False)
    config=AutoConfig.from_pretrained(str(snapshot),local_files_only=True,trust_remote_code=False)
    quant=getattr(config,'quantization_config',{})
    if quant.get('quant_method')!='awq' or quant.get('bits')!=4:raise ValueError('Expected AWQ 4-bit config')
    if not str(getattr(config,'torch_dtype','')).endswith('float16'):raise ValueError('Expected float16 AWQ config')
    inputs=[]
    for q in selection()['questions']:
        prompt=tok.apply_chat_template(frozen_tokens.messages(q['prompt']),tokenize=False,add_generation_prompt=True)
        n=len(tok.encode(prompt,add_special_tokens=False))
        if n+1536>8192:raise ValueError('Teacher input exceeds 8192: '+q['id'])
        inputs.append((q,prompt,n))
    write(artifact(directory,'teacher_inputs',job),
          [{'id':q['id'],'split':q['split'],'tokens':n,'sha256':hashlib.sha256(prompt.encode()).hexdigest()} for q,prompt,n in inputs])
    ds=frozen_run.decoder_schema()
    if has_xgrammar_unsupported_json_features(ds):raise ValueError('Decoder reports unsupported JSON features')
    kwargs={'model':str(snapshot),'tokenizer':str(snapshot),'quantization':'awq','dtype':'float16',
      'max_model_len':8192,'max_num_seqs':2,'tensor_parallel_size':1,'gpu_memory_utilization':.90,
      'enforce_eager':True,'seed':1265,'trust_remote_code':False,'generation_config':'vllm',
      'structured_outputs_config':{'backend':'xgrammar','disable_any_whitespace':False}}
    vcfg=EngineArgs(**{**kwargs,'structured_outputs_config':StructuredOutputsConfig(**kwargs['structured_outputs_config'])}).create_engine_config()
    backend=XgrammarBackend(vcfg,tokenizer=tok,vocab_size=config.vocab_size)
    eos=tok.eos_token_id
    def accepts(raw):
        grammar=backend.compile_grammar(StructuredOutputOptions.JSON,dump(ds),stop_token_ids={eos})
        return grammar.matcher.accept_string(raw) and grammar.matcher.accept_token(eos) and grammar.matcher.is_terminated()
    probes=[(name,dump(frozen_run.ordered(compact,ds)),True) for name,compact,_ in frozen_tokens.fixtures()]
    probes.extend([('wrong_version',dump({'v':'wrong'}),False),
       ('extra_key',dump({'v':'stage1.0.5','bad':1}),False),
       ('wrong_type',dump({'v':'stage1.0.5','factors':'bad'}),False),
       ('zero_count',dump({'v':'stage1.0.5','counts':[{'amount':0,'e':'0 plots','what':'plots'}]}),False),
       ('range_missing_bound',dump({'v':'stage1.0.5','counts':[{'amount_min':2,'e':'2–5 plots','what':'plots'}]}),False),
       ('exact_and_range',dump({'v':'stage1.0.5','counts':[{'amount':2,'amount_min':2,'amount_max':5,'e':'2–5 plots','what':'plots'}]}),False)])
    checks=[{'name':name,'expected':expected,'accepted':accepts(raw)} for name,raw,expected in probes]
    passed=all(x['expected']==x['accepted'] for x in checks)
    write(artifact(directory,'enforcement',job),{'passed':passed,'decoder_schema':ds,'checks':checks,'teacher_snapshot':str(snapshot)})
    if not passed:raise ValueError('Decoder enforcement failed before model load')
    before=frozen_run.gpu_memory()
    if before['total_bytes']<90*(1024**3):raise ValueError('Allocated GPU has less than 90 GiB')
    started=time.monotonic()
    try:llm=LLM(**kwargs)
    except Exception as e:
        write(artifact(directory,'load_smoke',job),{'passed':False,'error':str(e),'before':before,
              'seconds':time.monotonic()-started,'settings':kwargs})
        raise
    write(artifact(directory,'load_smoke',job),{'passed':True,'teacher':TEACHER,'revision':REVISION,
          'snapshot':str(snapshot),'config_sha256':sha(snapshot/'config.json'),'quantization':quant,
          'dtype':'float16','settings':kwargs,'before':before,'after':frozen_run.gpu_memory(),
          'seconds':time.monotonic()-started,'vllm_version':importlib.metadata.version('vllm')})
    if llm.llm_engine.vllm_config.structured_outputs_config.backend!='xgrammar':
        raise ValueError('Loaded engine did not retain XGrammar')
    params=SamplingParams(temperature=0,max_tokens=1536,seed=1265,
                          structured_outputs=StructuredOutputsParams(json=ds))
    def generate_one(prompt):
        output=llm.generate([prompt],params,use_tqdm=False)
        if len(output)!=1 or len(output[0].outputs)!=1:raise ValueError('Expected one completion per attempt')
        return output[0].outputs[0]
    first_rows=[];final_rows=[];report_rows=[]
    for q,prompt,n in inputs:
        source={'id':q['id'],'text':q['prompt']}
        completion=generate_one(prompt)
        with artifact(directory,q['id']+'_first_raw',job,'txt').open('x',encoding='utf-8') as f:f.write(completion.text)
        first={'id':q['id'],'split':q['split'],'source':source,'attempt':'first',
               'teacher_input_tokens':n,'teacher_output_tokens':len(completion.token_ids),
               'teacher_output_token_ids':list(completion.token_ids),
               **frozen_run.evaluate(completion.text,source,completion.finish_reason,r3)}
        write(artifact(directory,q['id']+'_first_result',job),first)
        first_rows.append(first);final=first;feedback_attempted=False
        if frozen_run.needs_feedback(first):
            errors=frozen_run.feedback_errors(first)
            write(artifact(directory,q['id']+'_feedback_errors',job),errors)
            msg=frozen_run.feedback_messages(q['prompt'],completion.text,errors)
            feedback_prompt=tok.apply_chat_template(msg,tokenize=False,add_generation_prompt=True)
            feedback_tokens=len(tok.encode(feedback_prompt,add_special_tokens=False))
            if feedback_tokens+1536>8192:raise ValueError('Feedback input exceeds 8192: '+q['id'])
            write(artifact(directory,q['id']+'_feedback_input',job),
                  {'messages':msg,'tokens':feedback_tokens,'sha256':hashlib.sha256(feedback_prompt.encode()).hexdigest()})
            feedback_attempted=True
            second=generate_one(feedback_prompt)
            with artifact(directory,q['id']+'_feedback_raw',job,'txt').open('x',encoding='utf-8') as f:f.write(second.text)
            final={'id':q['id'],'split':q['split'],'source':source,'attempt':'feedback',
                   'teacher_input_tokens':feedback_tokens,'teacher_output_tokens':len(second.token_ids),
                   'teacher_output_token_ids':list(second.token_ids),
                   **frozen_run.evaluate(second.text,source,second.finish_reason,r3)}
            write(artifact(directory,q['id']+'_feedback_result',job),final)
        final_rows.append(final)
        report_rows.append({'id':q['id'],'split':q['split'],'first_hard_error_free':first['hard_error_free'],
            'feedback_attempted':feedback_attempted,'final_attempt':final['attempt'],
            'hard_error_free':final['hard_error_free'],'fully_resolved':final['fully_resolved'],
            'pending_items_by_type':final['pending_items_by_type'],'minified_tokens':final.get('minified_tokens'),
            'human_review':'pending'})
    first_summary=summarize(first_rows);final_summary=summarize(final_rows)
    return {'job_id':job,'version':VERSION,'set':SET,'teacher':TEACHER,'teacher_revision':REVISION,
            'answers':report_rows,'first_pass_summary':first_summary,'after_feedback_summary':final_summary,
            'feedback_attempted_count':sum(r['feedback_attempted'] for r in report_rows),
            'feedback_hard_error_free_count':sum(r['feedback_attempted'] and r['hard_error_free'] for r in report_rows),
            'candidate_kept_ids':[r['id'] for r in report_rows if r['hard_error_free'] and isinstance(r.get('minified_tokens'),int) and r['minified_tokens']<=700],
            'run_complete':final_summary['complete'],'meaning_review':'pending','bulk_labelling_authorized':False}

def main():
    p=argparse.ArgumentParser();p.add_argument('--out-root',required=True,type=Path);p.add_argument('--job-id',required=True)
    a=p.parse_args();directory=a.out_root/f'reading_pilot_{VERSION}_{a.job_id}'
    if not directory.is_dir():p.error('Run pilot_tokens first')
    write(artifact(directory,'pilot_started',a.job_id),{'job_id':a.job_id,'version':VERSION,'set':SET})
    report={'job_id':a.job_id,'version':VERSION,'set':SET,'run_complete':False,'bulk_labelling_authorized':False}
    try:report=run(directory,a.job_id)
    except Exception as e:report.update(error=str(e),traceback=traceback.format_exc())
    write(artifact(directory,'pilot_run',a.job_id),report)
    if report.get('run_complete'):
        from sample_review import write_review_bundle
        write_review_bundle(directory,report)
    print(dump({'run_complete':report['run_complete'],'candidate_kept_count':report.get('after_feedback_summary',{}).get('candidate_kept_count'),
                'report':str(artifact(directory,'pilot_run',a.job_id)),'bulk_labelling_authorized':False}))
    return 0 if report['run_complete'] else 2
if __name__=='__main__':raise SystemExit(main())
