"""Validate stage-one 0.5 evidence, ranges, links and unit structure."""
import difflib
import re
from collections import Counter
from pathlib import Path
import sys
from jsonschema import Draft202012Validator
from contract import SCHEMA
ROOT=Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT))
sys.path.append(str(ROOT/'v014'))
from evidence_v014 import resolve_piece, raw_evidence
import normalization_v2 as arithmetic
PENDING_CODES=frozenset({'evidence_ambiguous','level_names_missing','count_name_unresolved','ambiguity_unresolved'})
INTEGER=r'(?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*)'
RANGES=(
    re.compile(rf'(?<![\w.,+\-])(?P<low>{INTEGER})\s*(?:-|–|—|\bto\b)\s*(?P<high>{INTEGER})(?![\w.,+\-])',re.I),
    re.compile(rf'(?<![\w.,+\-])between\s+(?P<low>{INTEGER})\s+and\s+(?P<high>{INTEGER})(?![\w.,+\-])',re.I),
)


def validate(document, source):
    report={'schema_version':'stage1.0.5','valid':False,'canonical_pass':False,'training_eligible':False,
            'human_review_required':True,'errors':[],'review':[],'pending_items_by_type':{},'expanded':None}
    def err(code,path,**kw):report['errors'].append({'code':code,'path':path,**kw})
    def flag(code,path,**kw):report['review'].append({'code':code,'path':path,**kw})
    for name,value,schema in [('compact',document,SCHEMA),('source',source,{'type':'object','properties':{'text':{'type':'string'},'id':{'type':'string'}},'required':['text'],'additionalProperties':False})]:
        for e in Draft202012Validator(schema).iter_errors(value):err('schema','/'+name+'/'+'/'.join(map(str,e.absolute_path)),message=e.message)
    if report['errors']:return report
    text=source['text'];pending=False
    def evidence(value,path):
        nonlocal pending
        if value is None:
            flag('interpreted',path)
            return None
        piece=resolve_piece(value,text)
        if piece['resolution']=='absent':err('evidence_not_found',path,quote=piece['quote'])
        elif piece['resolution']=='invalid_occurrence':err('evidence_occurrence',path,quote=piece['quote'])
        elif piece['resolution']=='ambiguous':pending=True;flag('evidence_ambiguous',path,quote=piece['quote'],candidates=piece['candidates'])
        return piece
    def supported_number(amount,piece,path):
        if piece and piece['resolution']=='resolved':
            opts=arithmetic.candidates(text,raw_evidence(text,[piece]),False)
            if '%' in piece['quote'] or not any(c['value']==amount for c in opts):
                err('number_not_supported',path,value=amount,quote=piece['quote'])
    def supported_range(low,high,piece,path):
        if low>=high:
            err('range_order',path,amount_min=low,amount_max=high)
        if piece and piece['resolution']=='resolved':
            span=piece['span'];quote=piece['quote']
            matches=[]
            for pattern in RANGES:
                for match in pattern.finditer(quote):
                    a,b=span['start']+match.start(),span['start']+match.end()
                    # The evidence must contain the complete numeric expression.
                    if a and re.search(r'[\w.,+\-]',text[a-1]):continue
                    if b<len(text) and re.match(r'[\w.,+\-]',text[b]):continue
                    if re.match(r'\s*(?:%|percent\b)',text[b:],re.I):continue
                    matches.append((int(match['low'].replace(',','')),int(match['high'].replace(',',''))))
            if matches!=[(low,high)]:
                err('range_not_supported',path,amount_min=low,amount_max=high,quote=quote)
    def quantity(x,piece,path):
        if 'amount' in x:
            supported_number(x['amount'],piece,path+'/amount')
            return {'amount':x['amount'],'evidence':piece}
        low,high=x['amount_min'],x['amount_max']
        supported_range(low,high,piece,path)
        return {'amount_min':low,'amount_max':high,'evidence':piece}
    expanded={'v':'stage1.0.5','source':source,'request':None,'organisms':[], 'factors':[], 'units':[], 'responses':[], 'counts':[], 'missing':[]}
    if 'request' in document:
        x=document['request'];expanded['request']={**x,'evidence':evidence(x['e'],'/request/e')}
    for kind in ('organisms','factors','units','responses'):
        for i,x in enumerate(document.get(kind,[])):
            path=f'/{kind}/{i}';row={'id':kind[:-1]+'_'+str(i+1),'name':x['name'],'name_evidence':evidence(x['e'],path+'/e')}
            if kind=='factors':
                row['role']=x['role'];row['role_status']='quoted' if 'role_e' in x else 'interpreted';row['role_evidence']=evidence(x.get('role_e'),path+'/role_e')
                row['levels']=[{'name':lv['name'],'evidence':evidence(lv['e'],f'{path}/levels/{j}/e')} for j,lv in enumerate(x.get('levels',[]))]
                if 'n_levels' in x:
                    n=x['n_levels'];piece=evidence(n['e'],path+'/n_levels/e')
                    row['n_levels']=quantity(n,piece,path+'/n_levels')
                    lower=n.get('amount',n.get('amount_min'))
                    upper=n.get('amount',n.get('amount_max'))
                    if upper<len(row['levels']):
                        err('level_count_below_named_levels',path+'/n_levels',factor=x['name'],count=upper,named=len(row['levels']))
                    elif 0<len(row['levels'])<upper:
                        pending=True;flag('level_names_missing',path+'/levels',total=upper,named=len(row['levels']))
                if x.get('levels_complete') is True and not x.get('levels') and 'n_levels' not in x:
                    err('levels_complete_without_levels',path+'/levels_complete',factor=x['name'])
                if 'levels_complete' in x:
                    row['levels_complete']=x['levels_complete'];row['levels_complete_status']='quoted' if 'levels_complete_e' in x else 'interpreted';row['levels_complete_evidence']=evidence(x.get('levels_complete_e'),path+'/levels_complete_e')
                row['level_names_complete']=bool(x.get('levels_complete') and row['levels'] and
                    ('n_levels' not in x or ('amount' in x['n_levels'] and x['n_levels']['amount']==len(row['levels']))))
                for field in ('assigned_to','observed_on'):
                    if field in x:
                        t=x[field];row[field]={'name':t['name'],'evidence':evidence(t.get('e'),path+'/'+field+'/e'),'status':'quoted' if 'e' in t else 'interpreted','id':None}
            if kind=='units':
                row['role']=x['role'];row['role_status']='quoted' if 'role_e' in x else 'interpreted';row['role_evidence']=evidence(x.get('role_e'),path+'/role_e')
                if 'inside' in x:
                    t=x['inside'];row['inside']={'name':t['name'],'evidence':evidence(t.get('e'),path+'/inside/e'),'status':'quoted' if 'e' in t else 'interpreted','id':None}
            expanded[kind].append(row)
    # No stemming or synonym resolution. Duplicate same-kind names remain distinct
    # and block an ambiguous link rather than being merged.
    for kind in ('factors','units'):
        for i,row in enumerate(expanded[kind]):
            if sum(other['name']==row['name'] for other in expanded[kind])>1:
                err('duplicate_entity_name',f'/{kind}/{i}/name',name=row['name'])
    for i,row in enumerate(expanded['factors']):
        if 'assigned_to' in row and row['role']!='applied':
            err('relationship_role',f'/factors/{i}/assigned_to',factor=row['name'],role=row['role'])
        if 'observed_on' in row and row['role']=='applied':
            err('relationship_role',f'/factors/{i}/observed_on',factor=row['name'],role=row['role'])
    names={kind:[r['name'] for r in expanded[kind]] for kind in ('factors','units')}
    def link(target,kind,path):
        nonlocal pending
        hits=[r for r in expanded[kind] if r['name']==target['name']]
        if len(hits)==1:target['id']=hits[0]['id'];return
        pending=True
        err('unlinked_name',path,target=target['name'],target_kind=kind,
            candidates=[r['name'] for r in hits],closest_declared_names=difflib.get_close_matches(target['name'],names[kind],n=3,cutoff=0))
    for i,row in enumerate(expanded['factors']):
        for f in ('assigned_to','observed_on'):
            if f in row:
                link(row[f],'units',f'/factors/{i}/{f}/name')
                if f=='assigned_to' and row[f]['id']:
                    unit=next(u for u in expanded['units'] if u['id']==row[f]['id'])
                    if unit['role']!='experimental':err('allocation_unit_role',f'/factors/{i}/{f}/name',unit=unit['name'],unit_role=unit['role'])
    for i,row in enumerate(expanded['units']):
        if 'inside' in row:link(row['inside'],'units',f'/units/{i}/inside/name')
    units_by_id={row['id']:row for row in expanded['units']}
    for i,row in enumerate(expanded['units']):
        parent_id=row.get('inside',{}).get('id')
        if parent_id and row['role']=='experimental' and units_by_id[parent_id]['role']=='observation':
            err('experimental_inside_observation',f'/units/{i}/inside/name',
                child=row['name'],parent=units_by_id[parent_id]['name'])
    parents={r['id']:r['inside']['id'] for r in expanded['units'] if 'inside' in r and r['inside']['id']}
    for i,row in enumerate(expanded['units']):
        seen=set();current=row['id']
        while current in parents:
            if current in seen:
                err('unit_cycle',f'/units/{i}/inside/name',unit=row['name']);break
            seen.add(current);current=parents[current]
    for i,x in enumerate(document.get('counts',[])):
        path=f'/counts/{i}';piece=evidence(x['e'],path+'/e')
        row={'id':'count_'+str(i+1),**quantity(x,piece,path),'what':{'name':x['what'],'id':None,
             'evidence':evidence(x['what'],path+'/what'),'status':'quoted'}}
        if 'per' in x:row['per']={'name':x['per'],'id':None,'evidence':evidence(x['per'],path+'/per'),'status':'quoted'}
        for field in ('what','per'):
            if field in row:
                target=row[field];matches=[(kind,r) for kind in ('units','factors') for r in expanded[kind] if r['name']==target['name']]
                if len(matches)==1:target['id']=matches[0][1]['id']
                else:
                    pending=True;flag('count_name_unresolved',path+'/'+field,target=target['name'],target_kind='unit_or_factor',
                        candidates=[r['name'] for _,r in matches],closest_declared_names=difflib.get_close_matches(target['name'],names['units']+names['factors'],n=3,cutoff=0))
        expanded['counts'].append(row)
    for i,x in enumerate(document.get('missing',[])):
        expanded['missing'].append({'question':x['question'],'status':'quoted' if 'e' in x else 'interpreted','evidence':evidence(x.get('e'),f'/missing/{i}/e')})
    if 'ambiguity' in document:
        x=document['ambiguity'];expanded['ambiguity']={'question':x['question'],'evidence':evidence(x.get('e'),'/ambiguity/e')}
        pending=True;flag('ambiguity_unresolved','/ambiguity',question=x['question'])
    report['expanded']=expanded;report['valid']=not report['errors'];report['canonical_pass']=report['valid'] and not pending
    report['pending_items_by_type']=dict(sorted(Counter(x['code'] for x in report['review'] if x['code'] in PENDING_CODES).items()))
    return report
