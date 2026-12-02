#!/usr/bin/env python3
"""Pinned 72B AWQ comparison of the same six stage-one dev questions."""
import argparse,hashlib,importlib.metadata,json,os,subprocess,sys,time,traceback
from pathlib import Path
HERE=Path(__file__).resolve().parent
STAGE1=HERE.parent/'stage1'
sys.path.insert(0,str(STAGE1))
import dry_run as base
import measure_tokens as mt
from contract import SCHEMA
from jsonschema import Draft202012Validator
TEACHER='Qwen/Qwen2.5-72B-Instruct-AWQ'
REVISION='698703eae6604af048a3d2f509995dc302088217'
VERSION='stage1_teacher72_v0.1'
BASELINE_JOB='2200530'
IDS=tuple(q['id'] for q in mt.selection()['questions'])

def artifact(directory,kind,job,suffix='json'):
    if not (kind.replace('_','').isalnum() and job.replace('_','').replace('-','').isalnum()):
        raise ValueError('Invalid artifact/job name')
    return Path(directory)/f'{kind}_{VERSION}_{job}.{suffix}'

def write(path,obj):
    with Path(path).open('x',encoding='utf-8') as f:
        json.dump(obj,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')

def load_baseline(directory):
    directory=Path(directory)
    old=mt.read(directory/f'tokens_stage1_0.1_{BASELINE_JOB}.json')
    if old.get('job_id')!=BASELINE_JOB or old.get('input_hashes')!=mt.verify_inputs():
        raise ValueError('32B baseline contract/prompt/selection hashes differ; no comparison')
    enforcement=mt.read(directory/f'enforcement_stage1_0.1_{BASELINE_JOB}.json')
    if not enforcement.get('passed') or enforcement.get('decoder_schema')!=base.decoder_schema():
        raise ValueError('32B decoder projection differs; no direct comparison')
    run=mt.read(directory/f'dryrun_stage1_0.1_{BASELINE_JOB}.json')
    if run.get('teacher')!='Qwen/Qwen2.5-32B-Instruct' or len(run.get('answers',[]))!=6:
        raise ValueError('32B baseline is incomplete or not the pinned teacher')
    rows=[]
    for question in mt.selection()['questions']:
        identifier=question['id'];path=directory/f'{identifier}_result_stage1_0.1_{BASELINE_JOB}.json'
        row=mt.read(path)
        if row.get('id')!=identifier or row.get('prompt')!=question['prompt']:
            raise ValueError('Baseline question differs: '+identifier)
        if not (directory/f'{identifier}_raw_stage1_0.1_{BASELINE_JOB}.txt').is_file():
            raise ValueError('Missing raw 32B answer: '+identifier)
        rows.append(row)
    return {'job_id':BASELINE_JOB,'directory':str(directory.resolve()),
            'input_hashes':old['input_hashes'],'input_sha256':mt.sha(directory/f'tokens_stage1_0.1_{BASELINE_JOB}.json'),
            'dryrun_sha256':mt.sha(directory/f'dryrun_stage1_0.1_{BASELINE_JOB}.json'),
            'rows':rows,'summary':run['summary']}

def error_codes(row):
    return [e['code'] for e in row.get('validation',{}).get('errors',[])]

def side_by_side(baseline,rows):
    old={r['id']:r for r in baseline['rows']};new={r['id']:r for r in rows}
    if len(old)!=6 or len(new)!=6 or set(old)!=set(IDS) or set(new)!=set(IDS):
        raise ValueError('Six exact IDs required for comparison')
    return {'purpose':'development teacher comparison; 32B scores unchanged',
      'same_contract_prompt_selection':True,'baseline_job':BASELINE_JOB,
      'rows':[{'id':i,'qwen32':{'canonical_pass':old[i].get('canonical_pass',False),
                              'minified_tokens':old[i].get('minified_tokens'),'errors':error_codes(old[i]),
                              'review':old[i].get('validation',{}).get('review',[])},
                    'qwen72':{'canonical_pass':new[i].get('canonical_pass',False),
                              'minified_tokens':new[i].get('minified_tokens'),'errors':error_codes(new[i]),
                              'review':new[i].get('validation',{}).get('review',[])}} for i in IDS],
      'qwen32_canonical':sum(bool(old[i].get('canonical_pass')) for i in IDS),
      'qwen72_canonical':sum(bool(new[i].get('canonical_pass')) for i in IDS),
      'qwen32_human_semantics':'pending','qwen72_human_semantics':'pending',
      'fresh_confirmation_required_if_both_bars_pass':True,'pilot_authorized':False}

def gpu_memory():
    import torch
    props=torch.cuda.get_device_properties(0)
    free,total=torch.cuda.mem_get_info(0)
    smi=subprocess.run(['nvidia-smi','--query-gpu=name,memory.total,memory.used,memory.free',
                        '--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
    return {'device_name':props.name,'compute_capability':list(torch.cuda.get_device_capability(0)),
            'total_bytes':total,'free_bytes':free,'used_bytes':total-free,
            'torch_max_reserved_bytes':torch.cuda.max_memory_reserved(0),
            'nvidia_smi':smi.stdout.strip()}

def engine_settings(snapshot):
    # Stage-one 32B settings, changing only the checkpoint and AWQ-required
    # quantization/float16. These values are written to the load-smoke report.
    return {'model':str(snapshot),'tokenizer':str(snapshot),'quantization':'awq','dtype':'float16',
        'max_model_len':8192,'max_num_seqs':2,'tensor_parallel_size':1,'gpu_memory_utilization':.90,
        'enforce_eager':True,'seed':1265,'trust_remote_code':False,'generation_config':'vllm',
        'structured_outputs_config':{'backend':'xgrammar','disable_any_whitespace':False}}

def run(directory,job,baseline):
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_DATASETS_OFFLINE='1',VLLM_NO_USAGE_STATS='1')
    hashes=mt.verify_inputs();mt.verify_source(HERE.parents[1])
    if importlib.metadata.version('vllm').split('.')[:2]!=['0','33']:
        raise ValueError('Requires reviewed vLLM 0.33.x')
    from huggingface_hub import snapshot_download
    from transformers import AutoConfig,AutoTokenizer
    from vllm import LLM,SamplingParams
    from vllm.config import StructuredOutputsConfig
    from vllm.engine.arg_utils import EngineArgs
    from vllm.sampling_params import StructuredOutputsParams
    from vllm.v1.structured_output.backend_xgrammar import XgrammarBackend,has_xgrammar_unsupported_json_features
    from vllm.v1.structured_output.backend_types import StructuredOutputOptions
    import torch
    snapshot=Path(snapshot_download(TEACHER,revision=REVISION,local_files_only=True)).resolve()
    if snapshot.name!=REVISION:raise ValueError('Cached teacher revision differs from pin')
    config=AutoConfig.from_pretrained(str(snapshot),local_files_only=True,trust_remote_code=False)
    q=getattr(config,'quantization_config',{})
    if q.get('quant_method')!='awq' or q.get('bits')!=4:
        raise ValueError('Expected AWQ 4-bit config')
    if not str(getattr(config,'torch_dtype','')).endswith('float16'):
        raise ValueError('Pinned AWQ config does not declare float16')
    tok=AutoTokenizer.from_pretrained(str(snapshot),local_files_only=True,trust_remote_code=False)
    candidates=mt.read(mt.TOKENIZER_MANIFEST)['files']
    r3_path=Path(baseline['directory'])/f'tokens_stage1_0.1_{BASELINE_JOB}.json'
    r3_dir=Path(mt.read(r3_path)['tokenizer_path'])
    for name in ('tokenizer.json','tokenizer_config.json','chat_template.jinja'):
        if mt.sha(r3_dir/name)!=candidates['hf/'+name]['sha256']:
            raise ValueError('Pinned r3 tokenizer changed')
    r3=AutoTokenizer.from_pretrained(str(r3_dir),local_files_only=True,trust_remote_code=False)
    inputs=[]
    for question in mt.selection()['questions']:
        prompt=tok.apply_chat_template(mt.messages(question['prompt']),tokenize=False,add_generation_prompt=True)
        count=len(tok.encode(prompt,add_special_tokens=False))
        if count+1536>8192:raise ValueError('Teacher context over 8192: '+question['id'])
        inputs.append((question,prompt,count))
    write(artifact(directory,'teacher_inputs',job),[{'id':q['id'],'tokens':n,'sha256':hashlib.sha256(p.encode()).hexdigest()} for q,p,n in inputs])
    ds=base.decoder_schema()
    if has_xgrammar_unsupported_json_features(ds):raise ValueError('Decoder unsupported features')
    kwargs=engine_settings(snapshot)
    vcfg=EngineArgs(**{**kwargs,'structured_outputs_config':StructuredOutputsConfig(**kwargs['structured_outputs_config'])}).create_engine_config()
    backend=XgrammarBackend(vcfg,tokenizer=tok,vocab_size=config.vocab_size)
    eos=tok.eos_token_id
    def accepts(text):
        g=backend.compile_grammar(StructuredOutputOptions.JSON,mt.dump(ds),stop_token_ids={eos})
        return g.matcher.accept_string(text) and g.matcher.accept_token(eos) and g.matcher.is_terminated()
    probes=[(name,mt.dump(base.ordered(c,ds)),True) for name,c,s in mt.fixtures()]
    probes += [('wrong_version',mt.dump({'v':'wrong'}),False),('extra_key',mt.dump({'v':'stage1.0.1','bad':1}),False),('wrong_type',mt.dump({'v':'stage1.0.1','factors':'bad'}),False)]
    checks=[{'name':name,'expected':expected,'accepted':accepts(raw)} for name,raw,expected in probes]
    enforcement={'passed':all(p['expected']==p['accepted'] for p in checks),'checks':checks,
                 'decoder_schema_sha256':hashlib.sha256(mt.dump(ds).encode()).hexdigest(),
                 'stage1_input_hashes':hashes,'teacher_revision':REVISION}
    write(artifact(directory,'enforcement',job),enforcement)
    if not enforcement['passed']:raise ValueError('Decoder enforcement failed before model load')
    before=gpu_memory()
    if before['total_bytes']<90*(1024**3):raise ValueError('Allocated GPU has less than 90 GiB')
    started=time.monotonic()
    try:llm=LLM(**kwargs)
    except Exception as e:
        write(artifact(directory,'load_smoke',job),{'passed':False,'error':str(e),'before':before,'seconds':time.monotonic()-started,'settings':kwargs})
        raise
    after=gpu_memory()
    smoke={'passed':True,'teacher':TEACHER,'revision':REVISION,'snapshot':str(snapshot),
           'config_sha256':mt.sha(snapshot/'config.json'),'quantization':q,'dtype':'float16',
           'settings':kwargs,'before':before,'after':after,'seconds':time.monotonic()-started,
           'vllm_version':importlib.metadata.version('vllm')}
    write(artifact(directory,'load_smoke',job),smoke)
    if llm.llm_engine.vllm_config.structured_outputs_config.backend!='xgrammar':
        raise ValueError('Loaded engine did not retain XGrammar backend')
    params=SamplingParams(temperature=0,max_tokens=1536,seed=1265,structured_outputs=StructuredOutputsParams(json=ds))
    rows=[]
    for question,prompt,n in inputs:
        output=llm.generate([prompt],params,use_tqdm=False)
        if len(output)!=1 or len(output[0].outputs)!=1:raise ValueError('Expected one completion, no retry')
        c=output[0].outputs[0]
        with artifact(directory,question['id']+'_raw',job,'txt').open('x',encoding='utf-8') as f:f.write(c.text)
        source={'id':question['id'],'text':question['prompt']}
        row={'id':question['id'],'prompt':question['prompt'],'source':source,'teacher_input_tokens':n,
             'teacher_output_tokens':len(c.token_ids),'teacher_output_token_ids':list(c.token_ids),
             **base.evaluate(c.text,source,c.finish_reason,r3)}
        write(artifact(directory,question['id']+'_result',job),row)
        rows.append(row)
    summary=base.summarize(rows)
    comparison=side_by_side(baseline,rows)
    write(artifact(directory,'comparison',job),comparison)
    return {'job_id':job,'version':VERSION,'teacher':TEACHER,'revision':REVISION,'baseline_job':BASELINE_JOB,
            'answers':[{k:v for k,v in row.items() if k not in ('expanded','validation','prompt','source')} for row in rows],
            'summary':summary,'technical_pass':summary['canonical_bar_met'] and summary['size_gate_passed'],
            'human_review':'pending','pilot_authorized':False,'confirmation_on_fresh_dev_required':True}

def main():
    p=argparse.ArgumentParser();p.add_argument('--out-root',required=True,type=Path);p.add_argument('--job-id',required=True)
    p.add_argument('--baseline-run-dir',required=True,type=Path);a=p.parse_args()
    if not a.job_id.replace('_','').replace('-','').isalnum():p.error('Invalid job ID')
    directory=a.out_root/f'reading_{VERSION}_{a.job_id}'
    directory.mkdir(parents=True,exist_ok=False)
    write(artifact(directory,'started',a.job_id),{'job_id':a.job_id,'version':VERSION})
    report={'job_id':a.job_id,'version':VERSION,'technical_pass':False,'pilot_authorized':False}
    try:
        baseline=load_baseline(a.baseline_run_dir)
        report=run(directory,a.job_id,baseline)
    except Exception as e:report.update(error=str(e),traceback=traceback.format_exc())
    write(artifact(directory,'dryrun',a.job_id),report)
    write(artifact(directory,'human_review_template',a.job_id),{'job_id':a.job_id,'version':VERSION,
        'reviewer':'Nirwan Tandukar','answers':[{'id':q['id'],'decision':'pending','reason':''} for q in mt.selection()['questions']]})
    print(mt.dump({'technical_pass':report['technical_pass'],'report':str(artifact(directory,'dryrun',a.job_id)),'pilot_authorized':False}))
    return 0 if report['technical_pass'] else 2
if __name__=='__main__':raise SystemExit(main())
