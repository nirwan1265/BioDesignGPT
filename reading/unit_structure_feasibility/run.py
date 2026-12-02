#!/usr/bin/env python3
"""Offline 72B structural extraction feasibility; owner submits the SLURM job."""
import argparse,hashlib,importlib.metadata,json,math,os,traceback,time
from pathlib import Path
from jsonschema import Draft202012Validator
from support import (HERE,ROOT,VERSION,TEACHER,REVISION,TOKENIZER_MANIFEST,sha,read,write,compact,artifact,
                     selection,verify_source,verify_inputs,examples,messages,ordered)
from feasibility_validate import SCHEMA,validate

def parse(raw):
    def no_duplicates(pairs):
        obj={}
        for k,v in pairs:
            if k in obj:raise ValueError('duplicate JSON key '+k)
            obj[k]=v
        return obj
    return json.loads(raw,object_pairs_hook=no_duplicates,parse_constant=lambda x:(_ for _ in ()).throw(ValueError('nonfinite '+x)))
def assess(raw,question,finish,r3):
    result={'finish_reason':finish,'raw_json_valid':False,'schema_valid':False,'hard_error_free':False,
            'raw_r3_tokens':len(r3.encode(raw,add_special_tokens=False))}
    try:
        document=parse(raw);result['raw_json_valid']=True
        errors=list(Draft202012Validator(SCHEMA).iter_errors(document))
        if errors:
            result['validation']={'valid':False,'errors':[{'code':'schema','path':'/'+ '/'.join(map(str,e.absolute_path)),'message':e.message} for e in errors],'pending':[]}
        else:
            result['schema_valid']=True
            result['minified_r3_tokens']=len(r3.encode(compact(document),add_special_tokens=False))
            result['validation']=validate(document,question)
        result['hard_error_free']=result['validation']['valid'] and finish=='stop'
    except Exception as exc:result['validation']={'valid':False,'errors':[{'code':'raw_json','path':'/','message':str(exc)}],'pending':[]}
    return result
GUIDANCE={
 'schema':'Match the test schema and provide the required fields for each relation type.',
 'raw_json':'Return one complete JSON object with no duplicate keys or commentary.',
 'incomplete_generation':'Return the full JSON object and stop cleanly.',
 'evidence_not_found':'Use an exact case-sensitive substring from the question, or remove the unsupported claim.',
 'unlinked_name':'Reuse a declared factor or unit name exactly, or declare the missing entity with its own quote.',
 'duplicate_name':'Declare a factor or unit name once.',
 'relation_fields':'Use only the fields required for this relation type; do not guess an unsupported relation.',
 'duplicate_relation':'Write a relation only once.',
 'self_relation':'An entity cannot be related to itself this way.',
 'inside_cycle':'Physical containment must not form a cycle.',
 'count_e_required':'Provide an exact quote containing the stated count.',
 'count_without_amount':'Remove the count quote or provide the supported count.',
 'number_not_supported':'The exact quote must contain this positive number in digits or a supported number word; otherwise omit the unsupported count.',
 'level_count_mismatch':'The stated factor level count cannot be below the number of named levels.',
 'duplicate_occasion':'List distinct occasions for repeated sampling.',
 'output_length':'Write compact JSON with no indentation and omit unsupported fields.'
}
def feedback(question,raw,result):
    errors=list(result['validation']['errors'])
    if result['finish_reason']!='stop':errors.append({'code':'incomplete_generation','path':'/'})
    if result.get('minified_r3_tokens',0)>700:errors.append({'code':'output_length','path':'/'})
    for e in errors:e['guidance']=GUIDANCE[e['code']]
    return errors,[{'role':'system','content':(HERE/'PROMPT.txt').read_text()},
                   {'role':'user','content':question},{'role':'assistant','content':raw},
                   {'role':'user','content':'Mechanical errors in your answer: '+compact(errors)+'\nReturn one complete corrected JSON object. Keep only facts supported by the question.'}]
def token_gate(r3_dir,teacher_tok):
    from transformers import AutoTokenizer
    manifest=read(TOKENIZER_MANIFEST)
    for name in ('tokenizer.json','tokenizer_config.json','chat_template.jinja'):
        if sha(Path(r3_dir)/name)!=manifest['files']['hf/'+name]['sha256']:raise ValueError('r3 tokenizer hash mismatch: '+name)
    r3=AutoTokenizer.from_pretrained(str(r3_dir),local_files_only=True,trust_remote_code=False)
    chats=[]
    for q in selection()['questions']:
        chat=teacher_tok.apply_chat_template(messages(q['prompt']),tokenize=False,add_generation_prompt=True)
        n=len(teacher_tok.encode(chat,add_special_tokens=False))
        if n+1536>8192:raise ValueError('Teacher context over 8192: '+q['id'])
        chats.append((q,chat,n))
    fixture=[]
    for name,question,answer in examples():
        answer_tokens=len(r3.encode(compact(answer),add_special_tokens=False))
        fixture.append({'name':name,'output_r3_tokens':answer_tokens})
    report={'passed':max(x['output_r3_tokens'] for x in fixture)<=700,'prompt_r3_tokens':len(r3.encode((HERE/'PROMPT.txt').read_text(),add_special_tokens=False)),
            'fixtures':fixture,'questions':[{'id':q['id'],'teacher_input_tokens':n} for q,_,n in chats],
            'r3_tokenizer_path':str(Path(r3_dir).resolve())}
    return r3,chats,report

def run(directory,job,r3_dir):
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_DATASETS_OFFLINE='1',VLLM_NO_USAGE_STATS='1')
    hashes=verify_inputs();source=verify_source()
    if importlib.metadata.version('vllm').split('.')[:2]!=['0','33']:raise ValueError('Requires vLLM 0.33.x')
    from huggingface_hub import snapshot_download
    from transformers import AutoTokenizer,AutoConfig
    from vllm import LLM,SamplingParams
    from vllm.config import StructuredOutputsConfig
    from vllm.engine.arg_utils import EngineArgs
    from vllm.sampling_params import StructuredOutputsParams
    from vllm.v1.structured_output.backend_xgrammar import XgrammarBackend,has_xgrammar_unsupported_json_features
    from vllm.v1.structured_output.backend_types import StructuredOutputOptions
    snapshot=Path(snapshot_download(TEACHER,revision=REVISION,local_files_only=True)).resolve()
    if snapshot.name!=REVISION:raise ValueError('Cached teacher revision mismatch')
    tok=AutoTokenizer.from_pretrained(str(snapshot),local_files_only=True,trust_remote_code=False)
    r3,chats,tokens=token_gate(r3_dir,tok)
    tokens.update(job_id=job,input_hashes=hashes,source_verification=source)
    write(artifact(directory,'tokens',job),tokens)
    if not tokens['passed']:raise ValueError('Synthetic output exceeds 700 r3 tokens')
    config=AutoConfig.from_pretrained(str(snapshot),local_files_only=True,trust_remote_code=False)
    quant=getattr(config,'quantization_config',{})
    if quant.get('quant_method')!='awq' or quant.get('bits')!=4 or not str(getattr(config,'torch_dtype','')).endswith('float16'):
        raise ValueError('Expected pinned float16 AWQ 4-bit teacher')
    if has_xgrammar_unsupported_json_features(SCHEMA):raise ValueError('Decoder reports unsupported schema feature')
    kwargs={'model':str(snapshot),'tokenizer':str(snapshot),'quantization':'awq','dtype':'float16','max_model_len':8192,
            'max_num_seqs':2,'tensor_parallel_size':1,'gpu_memory_utilization':.90,'enforce_eager':True,'seed':1265,
            'trust_remote_code':False,'generation_config':'vllm',
            'structured_outputs_config':{'backend':'xgrammar','disable_any_whitespace':False}}
    vcfg=EngineArgs(**{**kwargs,'structured_outputs_config':StructuredOutputsConfig(**kwargs['structured_outputs_config'])}).create_engine_config()
    backend=XgrammarBackend(vcfg,tokenizer=tok,vocab_size=config.vocab_size);eos=tok.eos_token_id
    def accepts(raw):
        g=backend.compile_grammar(StructuredOutputOptions.JSON,compact(SCHEMA),stop_token_ids={eos})
        return g.matcher.accept_string(raw) and g.matcher.accept_token(eos) and g.matcher.is_terminated()
    probes=[]
    for name,_,answer in examples():probes.append({'name':name,'expected':True,'accepted':accepts(compact(ordered(answer,SCHEMA)))})
    probes.append({'name':'wrong_version','expected':False,'accepted':accepts(compact({'v':'wrong','factors':[],'units':[],'relations':[]}))})
    probes.append({'name':'wrong_relation','expected':False,'accepted':accepts(compact({'v':'unit-structure-feasibility-1','factors':[],'units':[],'relations':[{'type':'invented','e':'x'}]}))})
    passed=all(p['expected']==p['accepted'] for p in probes)
    write(artifact(directory,'enforcement',job),{'passed':passed,'probes':probes})
    if not passed:raise ValueError('Decoder enforcement gate failed')
    import torch
    gpu=torch.cuda.get_device_properties(0)
    if gpu.total_memory<90*(1024**3):raise ValueError('GPU has less than 90 GiB')
    start=time.monotonic();llm=LLM(**kwargs)
    write(artifact(directory,'load_smoke',job),{'passed':True,'teacher':TEACHER,'revision':REVISION,'snapshot':str(snapshot),
          'config_sha256':sha(snapshot/'config.json'),'seconds':time.monotonic()-start,'vllm':importlib.metadata.version('vllm'),'settings':kwargs})
    params=SamplingParams(temperature=0,max_tokens=1536,seed=1265,structured_outputs=StructuredOutputsParams(json=SCHEMA))
    def generate(chat):
        result=llm.generate([chat],params,use_tqdm=False)
        if len(result)!=1 or len(result[0].outputs)!=1:raise ValueError('Expected one completion')
        return result[0].outputs[0]
    rows=[]
    for q,chat,n in chats:
        first=generate(chat)
        with artifact(directory,q['id']+'_first_raw',job,'txt').open('x',encoding='utf-8') as f:f.write(first.text)
        first_result={'id':q['id'],'attempt':'first','input_tokens':n,'teacher_output_tokens':len(first.token_ids),
                      'teacher_output_token_ids':list(first.token_ids),**assess(first.text,q['prompt'],first.finish_reason,r3)}
        write(artifact(directory,q['id']+'_first_result',job),first_result)
        final=first_result;feedback_used=False
        if not first_result['hard_error_free'] or first_result.get('minified_r3_tokens',0)>700:
            errors,msg=feedback(q['prompt'],first.text,first_result)
            write(artifact(directory,q['id']+'_feedback_input',job),{'errors':errors,'messages':msg})
            retry=tok.apply_chat_template(msg,tokenize=False,add_generation_prompt=True)
            retry_n=len(tok.encode(retry,add_special_tokens=False))
            if retry_n+1536>8192:raise ValueError('Feedback context over 8192: '+q['id'])
            second=generate(retry)
            with artifact(directory,q['id']+'_feedback_raw',job,'txt').open('x',encoding='utf-8') as f:f.write(second.text)
            final={'id':q['id'],'attempt':'feedback','input_tokens':retry_n,'teacher_output_tokens':len(second.token_ids),
                   'teacher_output_token_ids':list(second.token_ids),**assess(second.text,q['prompt'],second.finish_reason,r3)}
            write(artifact(directory,q['id']+'_feedback_result',job),final);feedback_used=True
        rows.append({'id':q['id'],'split':q['split'],'stratum':q['stratum'],'structure':q['structure'],
                     'first_hard_error_free':first_result['hard_error_free'],'final_hard_error_free':final['hard_error_free'],
                     'feedback_used':feedback_used,'final_attempt':final['attempt'],'final_minified_r3_tokens':final.get('minified_r3_tokens'),
                     'final_validation':final['validation']})
    sizes=sorted(x['final_minified_r3_tokens'] for x in rows if isinstance(x['final_minified_r3_tokens'],int))
    report={'version':VERSION,'job_id':job,'teacher':TEACHER,'revision':REVISION,'complete':len(rows)==24,
            'first_hard_error_free':sum(x['first_hard_error_free'] for x in rows),
            'final_hard_error_free':sum(x['final_hard_error_free'] for x in rows),
            'feedback_attempted':sum(x['feedback_used'] for x in rows),
            'max_minified_r3_tokens':max(sizes) if sizes else None,
            'p95_minified_r3_tokens':sizes[math.ceil(.95*len(sizes))-1] if sizes else None,
            'rows':rows,'meaning_review':'pending','bulk_labelling_authorized':False,'student_training_authorized':False}
    template={'version':VERSION,'job_id':job,'reviewer':'','reviewer_type':'','owner_review':False,
              'decisions':[{'id':x['id'],'all_relations_correct':None,'factors_complete':None,'invented_relation':None,'reason':''} for x in rows]}
    write(artifact(directory,'review_template',job),template)
    return report

def main():
    p=argparse.ArgumentParser();p.add_argument('--out-root',type=Path,required=True);p.add_argument('--job-id',required=True);p.add_argument('--r3-tokenizer-dir',type=Path,required=True)
    args=p.parse_args()
    if not args.job_id.replace('_','').replace('-','').isalnum():p.error('Invalid job ID')
    directory=args.out_root/f'reading_{VERSION}_{args.job_id}'
    directory.mkdir(parents=True,exist_ok=False)
    report={'version':VERSION,'job_id':args.job_id,'complete':False,'bulk_labelling_authorized':False}
    try:report=run(directory,args.job_id,args.r3_tokenizer_dir)
    except Exception as e:report.update(error=str(e),traceback=traceback.format_exc())
    write(artifact(directory,'run_report',args.job_id),report)
    print(compact({'complete':report['complete'],'report':str(artifact(directory,'run_report',args.job_id))}))
    return 0 if report['complete'] else 2
if __name__=='__main__':raise SystemExit(main())
