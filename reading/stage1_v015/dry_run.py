#!/usr/bin/env python3
"""One 12-case stage-one teacher pass after token and decoder gates."""
import argparse,copy,hashlib,importlib.metadata,json,math,os,subprocess,time,traceback
from collections import Counter
from pathlib import Path
from jsonschema import Draft202012Validator,ValidationError
from contract import HERE,SCHEMA
from stage1_validate import validate
from measure_tokens import dump,read,sha,selection,verify_source,fixtures,messages
from feedback_guidance import explain_errors
TEACHER='Qwen/Qwen2.5-72B-Instruct-AWQ'
REVISION='698703eae6604af048a3d2f509995dc302088217'
VERSION='stage1_0.5'
def artifact(directory,kind,job,case_set,suffix='json'):
    p=Path(directory)/f'{kind}_{VERSION}_{case_set}_{job}.{suffix}'
    if not kind.replace('_','').isalnum():raise ValueError('invalid artifact kind')
    return p
def write(path,data):
    with Path(path).open('x') as f:json.dump(data,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
def decoder_schema():
    s=copy.deepcopy(SCHEMA)
    def walk(x):
        if isinstance(x,dict):
            if 'oneOf' in x:x['anyOf']=x.pop('oneOf')
            for v in x.values():walk(v)
        elif isinstance(x,list):
            for v in x:walk(v)
    walk(s);return s

def ordered(value,node,root=None):
    if 'anyOf' in node:
        node=next(n for n in node['anyOf'] if Draft202012Validator(n).is_valid(value))
    if isinstance(value,dict) and node.get('type')=='object':
        return {k:ordered(value[k],n) for k,n in node['properties'].items() if k in value}
    if isinstance(value,list) and node.get('type')=='array':return [ordered(v,node['items']) for v in value]
    return value

def evaluate(raw,source,finish,tokenizer):
    result={'raw_json_valid':False,'schema_valid':False,'hard_error_free':False,
            'fully_resolved':False,'canonical_pass':False,'technical_pass':False,
            'pending_items_by_type':{},'finish_reason':finish,'raw_tokens':len(tokenizer.encode(raw,add_special_tokens=False)),
            'human_review':'pending'}
    try:
        def unique(pairs):
            d={}
            for k,v in pairs:
                if k in d:raise ValueError('duplicate key '+k)
                d[k]=v
            return d
        d=json.loads(raw,object_pairs_hook=unique,parse_constant=lambda x:(_ for _ in ()).throw(ValueError('nonfinite '+x)))
        result['raw_json_valid']=True
        Draft202012Validator(SCHEMA).validate(d);result['schema_valid']=True
        result['minified_tokens']=len(tokenizer.encode(dump(d),add_special_tokens=False))
        v=validate(d,source);result['validation']={k:x for k,x in v.items() if k!='expanded'}
        result['expanded']=v['expanded'];result['pending_items_by_type']=v['pending_items_by_type']
        result['hard_error_free']=v['valid'] and finish=='stop'
        result['fully_resolved']=v['canonical_pass'] and finish=='stop'
        result['canonical_pass']=result['fully_resolved']
        result['technical_pass']=result['hard_error_free'] and result['minified_tokens']<=700
    except ValidationError as e:
        result['error']=e.message
        result['schema_error_path']='/'+'/'.join(map(str,e.absolute_path))
    except Exception as e:result['error']=str(e)
    return result

def summarize(rows):
    sizes=[r['minified_tokens'] for r in rows if 'minified_tokens' in r]
    complete=len(rows)==12 and len({r['id'] for r in rows})==12
    p95=sorted(sizes)[math.ceil(.95*len(sizes))-1] if sizes else None
    hard=sum(bool(r.get('hard_error_free')) for r in rows)
    resolved=sum(bool(r.get('fully_resolved')) for r in rows)
    pending=Counter();review=Counter()
    for row in rows:
        pending.update(row.get('pending_items_by_type',{}))
        review.update(x['code'] for x in row.get('validation',{}).get('review',[]))
    return {'expected':12,'attempted':len(rows),'hard_error_free_count':hard,
            'pending_items_by_type':dict(sorted(pending.items())),
            'review_items_by_type':dict(sorted(review.items())),
            'fully_resolved_count':resolved,'canonical_passes':resolved,
            'p95_minified_tokens':p95,
            'size_gate_passed':complete and len(sizes)==12 and max(sizes)<=700 and p95<=640,
            'semantic_acceptances':None,'human_review':'pending','pilot_authorized':False}

def feedback_errors(result):
    """Only observed validator/decoder failures; no inferred study facts."""
    errors=list(result.get('validation',{}).get('errors',[]))
    if result.get('error'):
        errors.append({'code':'schema' if 'schema_error_path' in result else 'raw_json',
                       'path':result.get('schema_error_path'),'message':result['error']})
    if result.get('finish_reason')!='stop':
        errors.append({'code':'incomplete_generation','finish_reason':result.get('finish_reason')})
    if not errors:raise ValueError('Feedback requires a first-pass hard error')
    return errors

def feedback_messages(question,raw,errors):
    result=messages(question)
    result.extend([{'role':'assistant','content':raw},
       {'role':'user','content':'The previous JSON failed validation. Return one complete replacement JSON under the same schema, citing only the original question. Validator errors and repair guidance: '+dump(explain_errors(errors))}])
    return result

def needs_feedback(result):
    return not result['hard_error_free']

def gpu_memory():
    import torch
    props=torch.cuda.get_device_properties(0)
    free,total=torch.cuda.mem_get_info(0)
    smi=subprocess.run(['nvidia-smi','--query-gpu=name,memory.total,memory.used,memory.free',
                        '--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
    return {'device_name':props.name,'compute_capability':list(torch.cuda.get_device_capability(0)),
            'total_bytes':total,'free_bytes':free,'used_bytes':total-free,
            'torch_max_reserved_bytes':torch.cuda.max_memory_reserved(0),'nvidia_smi':smi.stdout.strip()}

def run(directory,job,case_set):
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_DATASETS_OFFLINE='1',VLLM_NO_USAGE_STATS='1')
    token=read(artifact(directory,'tokens',job,case_set))
    if not token['passed'] or token['job_id']!=job or token['set']!=case_set:
        raise ValueError('Token gate or question set mismatch')
    from measure_tokens import verify_inputs
    if token['input_hashes']!=verify_inputs():raise ValueError('Inputs changed after token measurement')
    assert verify_source(HERE.parents[1],case_set)['verified']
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
    from measure_tokens import TOKENIZER_MANIFEST
    pinned=read(TOKENIZER_MANIFEST)
    for name in ('tokenizer.json','tokenizer_config.json','chat_template.jinja'):
        if sha(Path(token['tokenizer_path'])/name)!=pinned['files']['hf/'+name]['sha256']:
            raise ValueError('r3 tokenizer changed after measurement')
    r3=AutoTokenizer.from_pretrained(token['tokenizer_path'],local_files_only=True,trust_remote_code=False)
    config=AutoConfig.from_pretrained(str(snapshot),local_files_only=True,trust_remote_code=False)
    quant=getattr(config,'quantization_config',{})
    if quant.get('quant_method')!='awq' or quant.get('bits')!=4:raise ValueError('Expected AWQ 4-bit config')
    if not str(getattr(config,'torch_dtype','')).endswith('float16'):raise ValueError('Expected float16 AWQ config')
    inputs=[]
    for q in selection(case_set)['questions']:
        prompt=tok.apply_chat_template(messages(q['prompt']),tokenize=False,add_generation_prompt=True)
        n=len(tok.encode(prompt,add_special_tokens=False))
        if n+1536>8192:raise ValueError('Teacher input exceeds 8192: '+q['id'])
        inputs.append((q,prompt,n))
    write(artifact(directory,'teacher_inputs',job,case_set),
          [{'id':q['id'],'tokens':n,'sha256':hashlib.sha256(p.encode()).hexdigest()} for q,p,n in inputs])
    ds=decoder_schema()
    if has_xgrammar_unsupported_json_features(ds):raise ValueError('Decoder reports unsupported JSON features')
    kwargs={'model':str(snapshot),'tokenizer':str(snapshot),'quantization':'awq','dtype':'float16',
      'max_model_len':8192,'max_num_seqs':2,'tensor_parallel_size':1,'gpu_memory_utilization':.90,
      'enforce_eager':True,'seed':1265,'trust_remote_code':False,'generation_config':'vllm',
      'structured_outputs_config':{'backend':'xgrammar','disable_any_whitespace':False}}
    vcfg=EngineArgs(**{**kwargs,'structured_outputs_config':StructuredOutputsConfig(**kwargs['structured_outputs_config'])}).create_engine_config()
    backend=XgrammarBackend(vcfg,tokenizer=tok,vocab_size=config.vocab_size)
    eos=tok.eos_token_id
    def accepts(text):
        g=backend.compile_grammar(StructuredOutputOptions.JSON,dump(ds),stop_token_ids={eos})
        return g.matcher.accept_string(text) and g.matcher.accept_token(eos) and g.matcher.is_terminated()
    probes=[(name,dump(ordered(c,ds)),True) for name,c,s in fixtures()]
    probes.extend([('wrong_version',dump({'v':'wrong'}),False),
       ('extra_key',dump({'v':'stage1.0.5','bad':1}),False),
       ('wrong_type',dump({'v':'stage1.0.5','factors':'bad'}),False),
       ('zero_count',dump({'v':'stage1.0.5','counts':[{'amount':0,'e':'0 plots','what':'plots'}]}),False),
       ('range_missing_bound',dump({'v':'stage1.0.5','counts':[{'amount_min':2,'e':'2–5 plots','what':'plots'}]}),False),
       ('exact_and_range',dump({'v':'stage1.0.5','counts':[{'amount':2,'amount_min':2,'amount_max':5,'e':'2–5 plots','what':'plots'}]}),False)])
    checks=[{'name':name,'expected':want,'accepted':accepts(raw)} for name,raw,want in probes]
    passed=all(x['expected']==x['accepted'] for x in checks)
    write(artifact(directory,'enforcement',job,case_set),
          {'passed':passed,'decoder_schema':ds,'checks':checks,'teacher_snapshot':str(snapshot)})
    if not passed:raise ValueError('Decoder enforcement failed before model load')
    before=gpu_memory()
    if before['total_bytes']<90*(1024**3):raise ValueError('Allocated GPU has less than 90 GiB')
    started=time.monotonic()
    try:llm=LLM(**kwargs)
    except Exception as e:
        write(artifact(directory,'load_smoke',job,case_set),
              {'passed':False,'error':str(e),'before':before,'seconds':time.monotonic()-started,'settings':kwargs})
        raise
    write(artifact(directory,'load_smoke',job,case_set),
          {'passed':True,'teacher':TEACHER,'revision':REVISION,'snapshot':str(snapshot),
           'config_sha256':sha(snapshot/'config.json'),'quantization':quant,'dtype':'float16',
           'settings':kwargs,'before':before,'after':gpu_memory(),
           'seconds':time.monotonic()-started,'vllm_version':importlib.metadata.version('vllm')})
    if llm.llm_engine.vllm_config.structured_outputs_config.backend!='xgrammar':
        raise ValueError('Loaded engine did not retain XGrammar')
    params=SamplingParams(temperature=0,max_tokens=1536,seed=1265,
                          structured_outputs=StructuredOutputsParams(json=ds))
    first_rows=[];final_rows=[];report_rows=[]
    def generate_one(prompt):
        output=llm.generate([prompt],params,use_tqdm=False)
        if len(output)!=1 or len(output[0].outputs)!=1:raise ValueError('Expected one completion per attempt')
        return output[0].outputs[0]
    for q,p,n in inputs:
        source={'id':q['id'],'text':q['prompt']}
        first_completion=generate_one(p)
        with artifact(directory,q['id']+'_first_raw',job,case_set,'txt').open('x',encoding='utf-8') as f:
            f.write(first_completion.text)
        first={'id':q['id'],'prompt':q['prompt'],'source':source,'attempt':'first',
               'teacher_input_tokens':n,'teacher_output_tokens':len(first_completion.token_ids),
               'teacher_output_token_ids':list(first_completion.token_ids),
               **evaluate(first_completion.text,source,first_completion.finish_reason,r3)}
        write(artifact(directory,q['id']+'_first_result',job,case_set),first)
        first_rows.append(first)
        final=first;feedback_attempted=False
        if needs_feedback(first):
            errors=feedback_errors(first)
            write(artifact(directory,q['id']+'_feedback_errors',job,case_set),errors)
            msg=feedback_messages(q['prompt'],first_completion.text,errors)
            feedback_prompt=tok.apply_chat_template(msg,tokenize=False,add_generation_prompt=True)
            feedback_tokens=len(tok.encode(feedback_prompt,add_special_tokens=False))
            if feedback_tokens+1536>8192:raise ValueError('Feedback input exceeds 8192: '+q['id'])
            write(artifact(directory,q['id']+'_feedback_input',job,case_set),
                  {'messages':msg,'tokens':feedback_tokens,
                   'sha256':hashlib.sha256(feedback_prompt.encode()).hexdigest()})
            feedback_attempted=True
            second_completion=generate_one(feedback_prompt)
            with artifact(directory,q['id']+'_feedback_raw',job,case_set,'txt').open('x',encoding='utf-8') as f:
                f.write(second_completion.text)
            final={'id':q['id'],'prompt':q['prompt'],'source':source,'attempt':'feedback',
                   'teacher_input_tokens':feedback_tokens,
                   'teacher_output_tokens':len(second_completion.token_ids),
                   'teacher_output_token_ids':list(second_completion.token_ids),
                   **evaluate(second_completion.text,source,second_completion.finish_reason,r3)}
            write(artifact(directory,q['id']+'_feedback_result',job,case_set),final)
        final_rows.append(final)
        report_rows.append({'id':q['id'],'first_hard_error_free':first['hard_error_free'],
            'feedback_attempted':feedback_attempted,'final_attempt':final['attempt'],
            'hard_error_free':final['hard_error_free'],'fully_resolved':final['fully_resolved'],
            'pending_items_by_type':final['pending_items_by_type'],
            'minified_tokens':final.get('minified_tokens'),'human_review':'pending'})
    first_summary=summarize(first_rows)
    final_summary=summarize(final_rows)
    feedback_count=sum(x['feedback_attempted'] for x in report_rows)
    run_complete=len(report_rows)==12
    fresh_technical_pass=case_set=='fresh' and run_complete and final_summary['size_gate_passed'] and final_summary['hard_error_free_count']>=10
    return {'job_id':job,'version':VERSION,'set':case_set,'teacher':TEACHER,'teacher_revision':REVISION,
            'answers':report_rows,'first_pass_summary':first_summary,'after_feedback_summary':final_summary,
            'first_pass_hard_error_free_rate':first_summary['hard_error_free_count']/12,
            'after_feedback_hard_error_free_rate':final_summary['hard_error_free_count']/12,
            'feedback_attempted_count':feedback_count,
            'feedback_hard_error_free_count':sum(x['feedback_attempted'] and x['hard_error_free'] for x in report_rows),
            'validator_pass_candidate_ids':[x['id'] for x in report_rows if x['hard_error_free']],
            'validator_rejected_ids':[x['id'] for x in report_rows if not x['hard_error_free']],
            'run_complete':run_complete,'fresh_technical_pass':fresh_technical_pass,
            'fresh_bar':{'after_feedback_hard_error_free_required':10,'named_semantic_required':8} if case_set=='fresh' else None,
            'human_review':'pending','pilot_authorized':False,'training_eligible':False}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out-root',required=True,type=Path);p.add_argument('--job-id',required=True)
    p.add_argument('--set',choices=('fresh',),required=True)
    a=p.parse_args()
    if not a.job_id.replace('_','').replace('-','').isalnum():p.error('Invalid job ID')
    directory=a.out_root/f'reading_{VERSION}_{a.set}_{a.job_id}'
    if not directory.is_dir():p.error('Run token measurement first')
    write(artifact(directory,'dryrun_started',a.job_id,a.set),
          {'job_id':a.job_id,'version':VERSION,'set':a.set})
    report={'job_id':a.job_id,'version':VERSION,'set':a.set,
            'run_complete':False,'fresh_technical_pass':False,'pilot_authorized':False}
    try:report=run(directory,a.job_id,a.set)
    except Exception as e:report.update(error=str(e),traceback=traceback.format_exc())
    write(artifact(directory,'dryrun',a.job_id,a.set),report)
    write(artifact(directory,'human_review_template',a.job_id,a.set),
          {'job_id':a.job_id,'version':VERSION,'set':a.set,'reviewer':'',
           'reviewer_type':'','delegated_by':'',
           'answers':[{'id':q['id'],'decision':'pending','reason':''} for q in selection(a.set)['questions']]})
    print(dump({'run_complete':report['run_complete'],
                'fresh_technical_pass':report['fresh_technical_pass'],
                'report':str(artifact(directory,'dryrun',a.job_id,a.set)),
                'pilot_authorized':False}))
    return 0 if report['fresh_technical_pass'] else 2
if __name__=='__main__':raise SystemExit(main())
