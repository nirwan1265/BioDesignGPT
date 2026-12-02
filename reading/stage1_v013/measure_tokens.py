#!/usr/bin/env python3
"""Pinned r3 token measurement; no model inference."""
import argparse,hashlib,json,math
from pathlib import Path
from contract import HERE,SCHEMA
from stage1_validate import validate
TOKENIZER_MANIFEST=HERE.parent/'pilot/tokenizer.v0.1.2.prep1.json'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def read(p):return json.loads(Path(p).read_text())
def selection(case_set='protocol'):
    if case_set not in ('protocol','fresh'):raise ValueError('Unknown question set')
    name='protocol_questions.stage1.0.3.json' if case_set=='protocol' else 'dev_questions.stage1.0.3.fresh.json'
    d=read(HERE/name)
    assert d['set']==case_set
    assert d['source_path']=='training/paper_questions/splits/dev.jsonl'
    assert len(d['questions'])==6 and len({q['paper'] for q in d['questions']})==6
    assert all(q['split']=='dev' and hashlib.sha256(q['prompt'].encode()).hexdigest()==q['prompt_sha256'] for q in d['questions'])
    return d

def verify_source(repo,case_set='protocol'):
    d=selection(case_set);p=Path(repo)/d['source_path'];assert sha(p)==d['source_sha256']
    wanted={q['id']:q for q in d['questions']};seen=set()
    for n,line in enumerate(p.read_bytes().splitlines(keepends=True),1):
        row=json.loads(line)
        if row['id'] in wanted:
            q=wanted[row['id']]
            assert row['id'] not in seen and row['paper']==q['paper'] and row['prompt']==q['prompt'] and n==q['source_line'] and hashlib.sha256(line).hexdigest()==q['source_line_sha256']
            seen.add(row['id'])
    assert seen==set(wanted)
    return {'verified':True,'questions':6,'source_sha256':sha(p)}

def fixtures():
    result=[]
    for p in sorted((HERE/'examples').glob('*.compact.json')):
        name=p.name.removesuffix('.compact.json');c=read(p);s=read(HERE/'examples'/f'{name}.source.json')
        r=validate(c,s)
        if not r['valid']:raise ValueError('Invalid example: '+name)
        result.append((name,c,s))
    return result

def messages(question,shots=True):
    result=[{'role':'system','content':(HERE/'PROMPT.stage1.0.3.txt').read_text()}]
    if shots:
        for name,c,s in fixtures():
            if name in ('typed_relationships','numeric_boundary','unnamed_level_count'):
                result.extend([{'role':'user','content':s['text']},{'role':'assistant','content':dump(c)}])
    result.append({'role':'user','content':question})
    return result

def measure(tokenizer_dir,case_set):
    from transformers import AutoTokenizer
    manifest=read(TOKENIZER_MANIFEST);dir=Path(tokenizer_dir)
    for name in ('tokenizer.json','tokenizer_config.json','chat_template.jinja'):
        assert sha(dir/name)==manifest['files']['hf/'+name]['sha256'],name
    tok=AutoTokenizer.from_pretrained(str(dir),local_files_only=True,trust_remote_code=False)
    count=lambda x:len(tok.encode(x,add_special_tokens=False))
    prompt=(HERE/'PROMPT.stage1.0.3.txt').read_text()
    rows=[]
    for name,c,s in fixtures():
        answer=dump(c);training=tok.apply_chat_template(messages(s['text'],shots=False)+[{'role':'assistant','content':answer}],tokenize=False,add_generation_prompt=False)
        rows.append({'name':name,'compact_tokens':count(answer),'training_tokens':count(training)})
    dev=[]
    for q in selection(case_set)['questions']:
        chat=tok.apply_chat_template(messages(q['prompt']),tokenize=False,add_generation_prompt=True)
        dev.append({'id':q['id'],'question_tokens':count(q['prompt']),'teacher_input_tokens':count(chat)})
    sizes=[r['compact_tokens'] for r in rows]
    return {'version':'stage1.0.3','set':case_set,'prompt_tokens':count(prompt),'rows':rows,'dev':dev,
            'output_max':max(sizes),'output_p95':sorted(sizes)[math.ceil(.95*len(sizes))-1],
            'passed':count(prompt)<=512 and max(sizes)<=700 and max(r['training_tokens'] for r in rows)<=2048 and all(x['teacher_input_tokens']+1536<=8192 for x in dev),
            'tokenizer_files_sha256':{name:sha(dir/name) for name in ('tokenizer.json','tokenizer_config.json','chat_template.jinja')}}

def main():
    p=argparse.ArgumentParser();p.add_argument('--tokenizer-dir',required=True);p.add_argument('--out-root',required=True,type=Path);p.add_argument('--job-id',required=True);p.add_argument('--set',choices=('protocol','fresh'),required=True);a=p.parse_args()
    if not a.job_id.replace('_','').replace('-','').isalnum():p.error('invalid job ID')
    hashes=verify_inputs();verify_source(HERE.parents[1],a.set);result=measure(a.tokenizer_dir,a.set);result['job_id']=a.job_id;result['tokenizer_path']=str(Path(a.tokenizer_dir).resolve());result['input_hashes']=hashes
    directory=a.out_root/f'reading_stage1_0.3_{a.set}_{a.job_id}'
    directory.mkdir(parents=True,exist_ok=False)
    path=directory/f'tokens_stage1_0.3_{a.set}_{a.job_id}.json'
    with path.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(dump({'passed':result['passed'],'report':str(path)}))
    return 0 if result['passed'] else 2

# The batch job invokes this after the module is loaded. Keep all input hashes
# independent of output reports and job IDs.
def input_hashes():
    paths=[HERE/'schema.stage1.0.3.json',HERE/'contract.py',HERE/'stage1_validate.py',
           HERE/'measure_tokens.py',HERE/'dry_run.py',HERE/'review.py',HERE/'prepare.slurm',
           HERE/'PROMPT.stage1.0.3.txt',HERE/'protocol_questions.stage1.0.3.json',
           HERE/'dev_questions.stage1.0.3.fresh.json']
    paths+=list((HERE/'examples').glob('*.compact.json'))+list((HERE/'examples').glob('*.source.json'))
    return {p.relative_to(HERE).as_posix():sha(p) for p in paths}

def verify_inputs():
    expected=read(HERE/'INPUTS.stage1.0.3.json')['sha256']
    actual=input_hashes()
    if actual!=expected:raise ValueError('Frozen stage-one inputs changed')
    return actual

if __name__=='__main__':raise SystemExit(main())
