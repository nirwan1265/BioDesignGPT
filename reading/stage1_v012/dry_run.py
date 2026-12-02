#!/usr/bin/env python3
"""One six-case stage-one teacher pass after token and decoder gates."""
import argparse,copy,hashlib,importlib.metadata,json,math,os,subprocess,time,traceback
from collections import Counter
from pathlib import Path
from jsonschema import Draft202012Validator
from contract import HERE,SCHEMA
from stage1_validate import validate
from measure_tokens import dump,read,sha,selection,verify_source,fixtures,messages
TEACHER='Qwen/Qwen2.5-72B-Instruct-AWQ'
REVISION='698703eae6604af048a3d2f509995dc302088217'
VERSION='stage1_0.2'
def artifact(directory,kind,job,suffix='json'):
    p=Path(directory)/f'{kind}_{VERSION}_{job}.{suffix}'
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
    except Exception as e:result['error']=str(e)
    return result

def summarize(rows):
    sizes=[r['minified_tokens'] for r in rows if 'minified_tokens' in r]
    complete=len(rows)==6 and len({r['id'] for r in rows})==6
    p95=sorted(sizes)[math.ceil(.95*len(sizes))-1] if sizes else None
    hard=sum(bool(r.get('hard_error_free')) for r in rows)
    resolved=sum(bool(r.get('fully_resolved')) for r in rows)
    pending=Counter();review=Counter()
    for row in rows:
        pending.update(row.get('pending_items_by_type',{}))
        review.update(x['code'] for x in row.get('validation',{}).get('review',[]))
    return {'expected':6,'attempted':len(rows),'hard_error_free_count':hard,
            'pending_items_by_type':dict(sorted(pending.items())),
            'review_items_by_type':dict(sorted(review.items())),
            'fully_resolved_count':resolved,'canonical_passes':resolved,
            'hard_error_free_bar_met':complete and hard>=4,'p95_minified_tokens':p95,
            'size_gate_passed':complete and len(sizes)==6 and max(sizes)<=700 and p95<=640,
            'semantic_acceptances':None,'human_review':'pending','pilot_authorized':False}

def gpu_memory():
    import torch
    props=torch.cuda.get_device_properties(0)
    free,total=torch.cuda.mem_get_info(0)
    smi=subprocess.run(['nvidia-smi','--query-gpu=name,memory.total,memory.used,memory.free',
                        '--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
    return {'device_name':props.name,'compute_capability':list(torch.cuda.get_device_capability(0)),
            'total_bytes':total,'free_bytes':free,'used_bytes':total-free,
            'torch_max_reserved_bytes':torch.cuda.max_memory_reserved(0),'nvidia_smi':smi.stdout.strip()}

def run(directory,job):
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_DATASETS_OFFLINE='1',VLLM_NO_USAGE_STATS='1')
    token=read(artifact(directory,'tokens',job));assert token['passed'] and token['job_id']==job
    from measure_tokens import verify_inputs
    if token['input_hashes']!=verify_inputs():raise ValueError('Inputs changed after token measurement')
    assert verify_source(HERE.parents[1])['verified']
    assert importlib.metadata.version('vllm').split('.')[:2]==['0','33']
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
    teacher_inputs=[]
    for q in selection()['questions']:
        prompt=tok.apply_chat_template(messages(q['prompt']),tokenize=False,add_generation_prompt=True)
        n=len(tok.encode(prompt,add_special_tokens=False))
        if n+1536>8192:raise ValueError('teacher input exceeds 8192: '+q['id'])
        teacher_inputs.append((q,prompt,n))
    write(artifact(directory,'teacher_inputs',job),[{'id':q['id'],'tokens':n,'sha256':hashlib.sha256(p.encode()).hexdigest()} for q,p,n in teacher_inputs])
    ds=decoder_schema()
    if has_xgrammar_unsupported_json_features(ds):raise ValueError('decoder reports unsupported JSON features')
    kwargs={'model':str(snapshot),'tokenizer':str(snapshot),'quantization':'awq','dtype':'float16','max_model_len':8192,'max_num_seqs':2,'tensor_parallel_size':1,'gpu_memory_utilization':.90,'enforce_eager':True,'seed':1265,'trust_remote_code':False,'generation_config':'vllm','structured_outputs_config':{'backend':'xgrammar','disable_any_whitespace':False}}
    vcfg=EngineArgs(**{**kwargs,'structured_outputs_config':StructuredOutputsConfig(**kwargs['structured_outputs_config'])}).create_engine_config()
    backend=XgrammarBackend(vcfg,tokenizer=tok,vocab_size=config.vocab_size)
    eos=tok.eos_token_id
    def accepts(text):
        g=backend.compile_grammar(StructuredOutputOptions.JSON,dump(ds),stop_token_ids={eos})
        return g.matcher.accept_string(text) and g.matcher.accept_token(eos) and g.matcher.is_terminated()
    probes=[]
    for name,c,s in fixtures():probes.append((name,dump(ordered(c,ds)),True))
    probes.extend([('wrong_version',dump({'v':'wrong'}),False),('extra_key',dump({'v':'stage1.0.2','bad':1}),False),('wrong_type',dump({'v':'stage1.0.2','factors':'bad'}),False)])
    checks=[{'name':name,'expected':want,'accepted':accepts(raw)} for name,raw,want in probes]
    passed=all(x['expected']==x['accepted'] for x in checks)
    write(artifact(directory,'enforcement',job),{'passed':passed,'decoder_schema':ds,'checks':checks,'teacher_snapshot':str(snapshot)})
    if not passed:raise ValueError('decoder enforcement failed; no generation')
    before=gpu_memory()
    if before['total_bytes']<90*(1024**3):raise ValueError('Allocated GPU has less than 90 GiB')
    started=time.monotonic()
    try:llm=LLM(**kwargs)
    except Exception as e:
        write(artifact(directory,'load_smoke',job),{'passed':False,'error':str(e),'before':before,'seconds':time.monotonic()-started,'settings':kwargs})
        raise
    write(artifact(directory,'load_smoke',job),{'passed':True,'teacher':TEACHER,'revision':REVISION,'snapshot':str(snapshot),
        'config_sha256':sha(snapshot/'config.json'),'quantization':quant,'dtype':'float16','settings':kwargs,
        'before':before,'after':gpu_memory(),'seconds':time.monotonic()-started,'vllm_version':importlib.metadata.version('vllm')})
    if llm.llm_engine.vllm_config.structured_outputs_config.backend!='xgrammar':raise ValueError('Loaded engine did not retain XGrammar')
    params=SamplingParams(temperature=0,max_tokens=1536,seed=1265,structured_outputs=StructuredOutputsParams(json=ds))
    rows=[]
    for q,p,n in teacher_inputs:
        output=llm.generate([p],params,use_tqdm=False)
        if len(output)!=1 or len(output[0].outputs)!=1:raise ValueError('expected exactly one completion')
        c=output[0].outputs[0]
        with artifact(directory,q['id']+'_raw',job,'txt').open('x') as f:f.write(c.text)
        r={'id':q['id'],'prompt':q['prompt'],'source':{'id':q['id'],'text':q['prompt']},
           'teacher_input_tokens':n,'teacher_output_tokens':len(c.token_ids),'teacher_output_token_ids':list(c.token_ids),
           **evaluate(c.text,{'id':q['id'],'text':q['prompt']},c.finish_reason,r3)}
        write(artifact(directory,q['id']+'_result',job),r)
        rows.append({k:v for k,v in r.items() if k not in ('expanded','validation','prompt','source')})
    summary=summarize(rows)
    return {'job_id':job,'version':VERSION,'teacher':TEACHER,'teacher_revision':REVISION,'answers':rows,'summary':summary,
            'technical_pass':summary['hard_error_free_bar_met'] and summary['size_gate_passed'],
            'semantic_bar_met':None,'pilot_authorized':False,'stop_prompt_tuning':not summary['hard_error_free_bar_met']}

def main():
    p=argparse.ArgumentParser();p.add_argument('--out-root',required=True,type=Path);p.add_argument('--job-id',required=True);a=p.parse_args()
    directory=a.out_root/f'reading_{VERSION}_{a.job_id}'
    if not directory.is_dir():p.error('Run token measurement first')
    write(artifact(directory,'dryrun_started',a.job_id),{'job_id':a.job_id,'version':VERSION})
    report={'job_id':a.job_id,'version':VERSION,'technical_pass':False,'pilot_authorized':False}
    try:report=run(directory,a.job_id)
    except Exception as e:report['error']=str(e);report['traceback']=traceback.format_exc()
    write(artifact(directory,'dryrun',a.job_id),report)
    write(artifact(directory,'human_review_template',a.job_id),{'job_id':a.job_id,'version':VERSION,'reviewer':'Nirwan Tandukar','answers':[{'id':q['id'],'decision':'pending','reason':''} for q in selection()['questions']]})
    print(dump({'technical_pass':report['technical_pass'],'report':str(artifact(directory,'dryrun',a.job_id)),'pilot_authorized':False}))
    return 0 if report['technical_pass'] else 2
if __name__=='__main__':raise SystemExit(main())
