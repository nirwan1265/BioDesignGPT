"""Pinned 60-question selection, versioned outputs and kept-label review math."""
import hashlib,json,math,sys
from pathlib import Path
from statistics import NormalDist
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
FROZEN=HERE.parent/'stage1_v015'
sys.path.insert(0,str(FROZEN))
import measure_tokens as frozen_tokens
import dry_run as frozen_run
from contract import SCHEMA
VERSION='stage1_0.5'
CONTRACT_VERSION='stage1.0.5'
SET='pilot60'
SAMPLE_SALT='stage1.0.5/pilot60/review15/'
QUESTION_FILE=HERE/'pilot_questions.stage1.0.5.json'

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def dump(data):return json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def read(path):return json.loads(Path(path).read_text())
def write(path,data):
    with Path(path).open('x',encoding='utf-8') as f:json.dump(data,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
def artifact(directory,kind,job,suffix='json'):
    if not kind.replace('_','').isalnum() or not job.replace('_','').replace('-','').isalnum():
        raise ValueError('invalid artifact name or job ID')
    return Path(directory)/f'{kind}_{VERSION}_{SET}_{job}.{suffix}'

def selection():
    d=read(QUESTION_FILE)
    if d['version']!=CONTRACT_VERSION or d['set']!=SET or len(d['questions'])!=60:
        raise ValueError('Expected pinned 60-question pilot selection')
    ids=[q['id'] for q in d['questions']]
    if len(set(ids))!=60 or len({q['paper'] for q in d['questions']})!=60:
        raise ValueError('Duplicate pilot question or paper')
    if [q['split'] for q in d['questions']]!=['dev']*40+['dev2']*20:
        raise ValueError('Expected 40 dev and 20 dev2 questions')
    if any(hashlib.sha256(q['prompt'].encode()).hexdigest()!=q['prompt_sha256'] for q in d['questions']):
        raise ValueError('Pilot prompt hash changed')
    return d

def verify_source(repo=ROOT):
    d=selection();wanted={(q['split'],q['id']):q for q in d['questions']};seen=set()
    for split in ('dev','dev2'):
        spec=d['source_files'][split]
        if spec['path']!=f'training/paper_questions/splits/{split}.jsonl':raise ValueError('Non-development source')
        path=Path(repo)/spec['path']
        if sha(path)!=spec['sha256']:raise ValueError('Source hash changed: '+split)
        for line_no,line in enumerate(path.read_bytes().splitlines(keepends=True),1):
            row=json.loads(line);key=(split,row['id'])
            if key not in wanted:continue
            q=wanted[key]
            if key in seen or row['paper']!=q['paper'] or row['prompt']!=q['prompt'] or line_no!=q['source_line'] or hashlib.sha256(line).hexdigest()!=q['source_line_sha256']:
                raise ValueError('Selected question changed: '+q['id'])
            seen.add(key)
    if seen!=set(wanted):raise ValueError('Selected question missing from source')
    return {'verified':True,'question_count':60,'source_sha256':{k:v['sha256'] for k,v in d['source_files'].items()}}

def input_hashes():
    names=['pilot_questions.stage1.0.5.json','pilot_support.py','pilot_tokens.py','pilot_run.py',
           'sample_review.py','score_review.py','prepare.slurm','tests/test_pilot_stage1_v015.py']
    paths=[HERE/name for name in names]+[FROZEN/'INPUTS.stage1.0.5.json']
    return {p.relative_to(ROOT).as_posix():sha(p) for p in paths}

def verify_inputs():
    expected=read(HERE/'INPUTS.pilot_stage1.0.5.json')['sha256']
    actual=input_hashes()
    if expected!=actual:raise ValueError('Frozen pilot inputs changed')
    frozen_tokens.verify_inputs()
    return actual

def hash_rank(identifier):return hashlib.sha256((SAMPLE_SALT+identifier).encode()).hexdigest()

def candidates(rows):
    return [r for r in rows if r.get('hard_error_free') and isinstance(r.get('minified_tokens'),int) and r['minified_tokens']<=700]

def review_sample(rows):
    if len(rows)!=60 or len({r['id'] for r in rows})!=60:raise ValueError('Incomplete pilot rows')
    eligible=candidates(rows);n=min(15,len(eligible))
    strata={'no_pending':[],'pending':[]}
    for row in eligible:
        group='pending' if sum(row.get('pending_items_by_type',{}).values()) else 'no_pending'
        strata[group].append(row)
    sizes={key:len(value) for key,value in strata.items()}
    if n==0:alloc={key:0 for key in strata}
    else:
        raw={key:n*size/len(eligible) for key,size in sizes.items()}
        alloc={key:min(size,math.floor(raw[key])) for key,size in sizes.items()}
        for key in sorted(strata,key=lambda k:(-(raw[k]-math.floor(raw[k])),k)):
            if sum(alloc.values())>=n:break
            if alloc[key]<sizes[key]:alloc[key]+=1
        if n>=2 and all(sizes.values()):
            for key in strata:
                if alloc[key]==0:
                    donor=next(k for k in strata if k!=key and alloc[k]>1)
                    alloc[donor]-=1;alloc[key]+=1
    picked=[]
    for key in strata:
        picked.extend({**row,'review_stratum':key,'selection_sha256':hash_rank(row['id'])}
                      for row in sorted(strata[key],key=lambda r:hash_rank(r['id']))[:alloc[key]])
    picked.sort(key=lambda r:r['selection_sha256'])
    return {'candidate_count':len(eligible),'sample_count':len(picked),
            'stratum_sizes':sizes,'stratum_sample_counts':alloc,
            'sample':[{'id':r['id'],'stratum':r['review_stratum'],'selection_sha256':r['selection_sha256']} for r in picked],
            'sample_complete':len(picked)==15,'large_scale_labelling_authorized':False}

def wilson(correct,total,confidence=.95):
    if total<=0:return None
    if not 0<confidence<1:raise ValueError('confidence must be between zero and one')
    z=NormalDist().inv_cdf((1+confidence)/2);p=correct/total;z2=z*z
    center=(p+z2/(2*total))/(1+z2/total)
    margin=z*math.sqrt(p*(1-p)/total+z2/(4*total*total))/(1+z2/total)
    return {'method':'Wilson score','confidence':confidence,'lower':max(0,center-margin),'upper':min(1,center+margin)}

def plain_reading(document):
    if not isinstance(document,dict):return 'No complete JSON reading.'
    lines=[]
    if document.get('request'):lines.append('Request: '+document['request']['name'])
    if document.get('organisms'):lines.append('Organisms: '+', '.join(x['name'] for x in document['organisms']))
    for factor in document.get('factors',[]):
        part=f"Factor {factor['name']} ({factor['role']})"
        if factor.get('levels'):part+='; levels: '+', '.join(x['name'] for x in factor['levels'])
        if factor.get('n_levels'):
            n=factor['n_levels'];part+='; levels count: '+(str(n['amount']) if 'amount' in n else f"{n['amount_min']}–{n['amount_max']}")
        for field in ('assigned_to','observed_on'):
            if field in factor:part+=f"; {field}: {factor[field]['name']}"
        lines.append(part)
    for unit in document.get('units',[]):
        part=f"Unit {unit['name']} ({unit['role']})"
        if unit.get('inside'):part+='; inside '+unit['inside']['name']
        lines.append(part)
    if document.get('responses'):lines.append('Responses: '+', '.join(x['name'] for x in document['responses']))
    for count in document.get('counts',[]):
        amount=str(count['amount']) if 'amount' in count else f"{count['amount_min']}–{count['amount_max']}"
        lines.append('Count: '+amount+' '+count['what']+(' per '+count['per'] if count.get('per') else ''))
    for missing in document.get('missing',[]):lines.append('Missing: '+missing['question'])
    if document.get('ambiguity'):lines.append('Ambiguity: '+document['ambiguity']['question'])
    return '\n'.join(lines) or 'No study fields were recorded.'
