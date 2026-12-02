"""Mechanical checks only; relation meaning and factor completeness need review."""
import json,re,sys
from pathlib import Path
from jsonschema import Draft202012Validator
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[0]/'v014'))
from evidence_v014 import resolve_piece
SCHEMA=json.loads((HERE/'schema.json').read_text())
NUMBER_WORDS=json.loads((HERE.parent/'number_rules.v2.json').read_text())['words']
def supported_count(amount,quote):
    if re.search(r'\bbetween\b|(?<!\w)\d+\s*(?:-|–|—|\bto\b)\s*\d+|\b(?:one|two|three|four|five|six|seven|eight|nine|ten)\s+to\s+(?:one|two|three|four|five|six|seven|eight|nine|ten)\b',quote,re.I):return False
    digits=[int(x.replace(',','')) for x in re.findall(r'(?<![\w.,+\-–—/:])[1-9]\d{0,2}(?:,\d{3})+(?![\w.,+\-–—/:])|(?<![\w.,+\-–—/:])[1-9]\d*(?![\w.,+\-–—/:])',quote)]
    words=[value for word,value in NUMBER_WORDS.items() if re.search(r'(?<!\w)'+re.escape(word)+r'(?!\w)',quote,re.I)]
    return amount in digits+words

FIELDS={'assigned_to':('factor','unit'),'inside':('child','parent'),'source_from':('recipient','source'),'pooled_into':('contributors','sample'),'measured_at':('subject','occasions')}
def validate(document,text):
    errors=[];pending=[]
    def err(code,path,**details):errors.append({'code':code,'path':path,**details})
    for e in Draft202012Validator(SCHEMA).iter_errors(document):err('schema','/'+ '/'.join(map(str,e.absolute_path)),message=e.message)
    if errors:return {'valid':False,'errors':errors,'pending':pending}
    def evidence(quote,path):
        piece=resolve_piece(quote,text)
        if piece['resolution']=='absent':err('evidence_not_found',path,quote=quote)
        elif piece['resolution']=='ambiguous':pending.append({'code':'evidence_ambiguous','path':path,'quote':quote})
        return piece
    factors={x['name'] for x in document['factors']};units={x['name'] for x in document['units']}
    for kind in ('factors','units'):
        names=[x['name'] for x in document[kind]]
        if len(names)!=len(set(names)):err('duplicate_name','/'+kind)
        for i,x in enumerate(document[kind]):
            path=f'/{kind}/{i}';evidence(x['e'],path+'/e')
            if kind=='factors':
                for j,level in enumerate(x.get('levels',[])):evidence(level['e'],f'{path}/levels/{j}/e')
                if 'n_levels' in x:
                    if 'n_levels_e' not in x:err('count_e_required',path+'/n_levels_e')
                    else:
                        evidence(x['n_levels_e'],path+'/n_levels_e')
                        if not supported_count(x['n_levels'],x['n_levels_e']):err('number_not_supported',path+'/n_levels',amount=x['n_levels'],quote=x['n_levels_e'])
                    if len(x.get('levels',[]))>x['n_levels']:err('level_count_mismatch',path+'/n_levels')
                elif 'n_levels_e' in x:err('count_without_amount',path+'/n_levels_e')
    pairs=set();inside={}
    for i,relation in enumerate(document['relations']):
        path=f'/relations/{i}';type=relation['type'];evidence(relation['e'],path+'/e')
        required={'type','e',*FIELDS[type]}
        if type=='pooled_into' and 'count' in relation:required.add('count_e')
        if required-set(relation):err('relation_fields',path,missing=sorted(required-set(relation)))
        permitted=required|({'count','count_e'} if type=='pooled_into' else set())
        if set(relation)-permitted:err('relation_fields',path,extra=sorted(set(relation)-permitted))
        for field in FIELDS[type]:
            if field not in relation:continue
            if field=='occasions':
                names=[x['name'] for x in relation[field]]
                if len(names)!=len(set(names)):err('duplicate_occasion',path+'/occasions')
                for j,x in enumerate(relation[field]):evidence(x['e'],f'{path}/occasions/{j}/e')
            elif relation[field] not in (factors if field=='factor' else units):err('unlinked_name',path+'/'+field,name=relation[field])
        if 'count_e' in relation:
            evidence(relation['count_e'],path+'/count_e')
            if 'count' not in relation:err('count_without_amount',path+'/count_e')
            elif not supported_count(relation['count'],relation['count_e']):err('number_not_supported',path+'/count',amount=relation['count'],quote=relation['count_e'])
        key=(type,tuple((f,str(relation.get(f))) for f in FIELDS[type]))
        if key in pairs:err('duplicate_relation',path)
        pairs.add(key)
        if type=='inside' and {'child','parent'}<=set(relation):inside[relation['child']]=relation['parent']
        if type in ('inside','source_from','pooled_into'):
            a,b=FIELDS[type]
            if a in relation and b in relation and relation[a]==relation[b]:err('self_relation',path)
    for child in inside:
        seen=set();cursor=child
        while cursor in inside:
            if cursor in seen:err('inside_cycle','/relations',unit=child);break
            seen.add(cursor);cursor=inside[cursor]
    return {'valid':not errors,'errors':errors,'pending':pending,'meaning_review_required':True}
