"""Pinned inputs and exclusive artifacts for a test-only structural extraction run."""
import hashlib,json
from pathlib import Path
from jsonschema import Draft202012Validator
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
VERSION='unit_structure_feasibility_1'
TEACHER='Qwen/Qwen2.5-72B-Instruct-AWQ'
REVISION='698703eae6604af048a3d2f509995dc302088217'
TOKENIZER_MANIFEST=ROOT/'reading/pilot/tokenizer.v0.1.2.prep1.json'
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text())
def compact(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def write(path,value):
    with Path(path).open('x',encoding='utf-8') as f:json.dump(value,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
def artifact(directory,kind,job,suffix='json'):
    if not kind.replace('_','').isalnum() or not job.replace('_','').replace('-','').isalnum():raise ValueError('Invalid artifact name')
    return Path(directory)/f'{kind}_{VERSION}_{job}.{suffix}'
def selection():
    data=read(HERE/'questions.json');questions=data['questions']
    if len(questions)!=24 or len({q['id'] for q in questions})!=24 or len({q['paper'] for q in questions})!=24:raise ValueError('Selection must contain 24 distinct papers')
    if sum(q['stratum']=='challenge' for q in questions)!=12 or sum(q['stratum']=='control' for q in questions)!=12:raise ValueError('Wrong strata')
    if {q['structure'] for q in questions if q['stratum']=='challenge'}!={'pooling','shared_source','repeated'} or any(sum(q['structure']==kind for q in questions)!=4 for kind in ('pooling','shared_source','repeated')):raise ValueError('Wrong challenge types')
    if any(hashlib.sha256(q['prompt'].encode()).hexdigest()!=q['prompt_sha256'] for q in questions):raise ValueError('Prompt hash mismatch')
    return data
def verify_source():
    data=selection();wanted={(q['split'],q['id']):q for q in data['questions']};seen=set()
    for split in ('dev','dev2'):
        record=data['source_files'][split];path=ROOT/record['path']
        if record['path']!=f'training/paper_questions/splits/{split}.jsonl' or sha(path)!=record['sha256']:raise ValueError('Source mismatch '+split)
        for n,line in enumerate(path.read_bytes().splitlines(keepends=True),1):
            row=json.loads(line);key=(split,row['id'])
            if key not in wanted:continue
            q=wanted[key]
            if key in seen or (row['paper'],row['prompt'],n,hashlib.sha256(line).hexdigest())!=(q['paper'],q['prompt'],q['source_line'],q['source_line_sha256']):raise ValueError('Selected row changed '+q['id'])
            seen.add(key)
    if seen!=set(wanted):raise ValueError('Selected question missing')
    prior=set();papers=set()
    for record in data['prior_selection_files']:
        path=ROOT/record['path']
        if sha(path)!=record['sha256']:raise ValueError('Prior selection changed '+str(path))
        for q in read(path).get('questions',[]):
            prior.add(q['id'])
            if q.get('paper'):papers.add(q['paper'])
    if len(prior)!=data['excluded_prior_id_count']:raise ValueError('Prior exclusion count changed')
    if prior.intersection(q['id'] for q in data['questions']) or papers.intersection(q['paper'] for q in data['questions']):raise ValueError('Prior question or paper reused')
    return {'passed':True,'questions':24,'excluded_prior_id_count':len(prior)}
def input_hashes():
    paths=[HERE/p for p in ('schema.json','PROMPT.txt','questions.json','support.py','feasibility_validate.py','run.py','review.py','prepare.slurm','tests/test_feasibility.py')]
    paths+=sorted((HERE/'examples').glob('*.json'))
    paths.append(TOKENIZER_MANIFEST)
    return {p.relative_to(ROOT).as_posix():sha(p) for p in paths}
def verify_inputs():
    expected=read(HERE/'INPUTS.json')['sha256'];actual=input_hashes()
    if expected!=actual:raise ValueError('Frozen feasibility inputs changed')
    return actual
def examples():
    from feasibility_validate import validate
    result=[]
    for p in sorted((HERE/'examples').glob('*.answer.json')):
        source=read(p.with_name(p.name.replace('.answer.json','.source.json')))['text'];answer=read(p)
        if not validate(answer,source)['valid']:raise ValueError('Invalid synthetic example '+p.name)
        result.append((p.stem,source,answer))
    if len(result)!=3:raise ValueError('Expected three synthetic examples')
    return result
def messages(question):
    chat=[{'role':'system','content':(HERE/'PROMPT.txt').read_text()}]
    for _,source,answer in examples():chat.extend([{'role':'user','content':source},{'role':'assistant','content':compact(answer)}])
    chat.append({'role':'user','content':question})
    return chat
def ordered(value,schema):
    if isinstance(value,dict) and schema.get('type')=='object':return {k:ordered(value[k],node) for k,node in schema['properties'].items() if k in value}
    if isinstance(value,list) and schema.get('type')=='array':return [ordered(x,schema['items']) for x in value]
    return value
