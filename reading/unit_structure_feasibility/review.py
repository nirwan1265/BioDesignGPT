#!/usr/bin/env python3
"""Score all 24 final readings after an attributed semantic review."""
import argparse
from pathlib import Path
from support import VERSION,artifact,read,write,selection

def score(run,decisions):
    if not run.get('complete') or len(run.get('rows',[]))!=24:raise ValueError('Incomplete run')
    if decisions.get('version')!=VERSION or decisions.get('job_id')!=run['job_id']:raise ValueError('Wrong review version or job')
    if not decisions.get('reviewer') or decisions.get('reviewer_type') not in ('owner','human_delegate','delegated_ai'):
        raise ValueError('Attribution required')
    if decisions.get('owner_review') is not (decisions['reviewer_type']=='owner'):raise ValueError('Owner attribution inconsistent')
    byid={x['id']:x for x in decisions['decisions']}
    if len(byid)!=24 or set(byid)!={x['id'] for x in run['rows']}:raise ValueError('Review every final answer exactly once')
    rows=[]
    for item in run['rows']:
        decision=byid[item['id']]
        for field in ('all_relations_correct','factors_complete','invented_relation'):
            if type(decision.get(field)) is not bool:raise ValueError('Missing boolean '+item['id']+'/'+field)
        if not decision.get('reason'):raise ValueError('Explain decision '+item['id'])
        meaning=decision['all_relations_correct'] and decision['factors_complete'] and not decision['invented_relation']
        rows.append({'id':item['id'],'stratum':item['stratum'],'mechanical_pass':item['final_hard_error_free'],
                     'all_relations_correct':decision['all_relations_correct'],'factors_complete':decision['factors_complete'],
                     'invented_relation':decision['invented_relation'],'meaning_pass':meaning,
                     'combined_pass':item['final_hard_error_free'] and meaning,'reason':decision['reason']})
    combined=sum(x['combined_pass'] for x in rows)
    challenge_invented=sum(x['invented_relation'] for x in rows if x['stratum']=='challenge')
    result={'version':VERSION,'job_id':run['job_id'],'reviewer':decisions['reviewer'],
            'reviewer_type':decisions['reviewer_type'],'owner_review':decisions['owner_review'],
            'final_hard_error_free':run['final_hard_error_free'],
            'all_relations_correct_and_factors_complete':sum(x['meaning_pass'] for x in rows),
            'combined_mechanical_and_meaning':combined,
            'challenge_invented_relation_count':challenge_invented,
            'challenge_correct_count':sum(x['combined_pass'] for x in rows if x['stratum']=='challenge'),
            'bars':{'required_complete_correct':21,'required_zero_invented_challenge':0},
            'meaning_bar_passed':combined>=21,'invented_relation_bar_passed':challenge_invented==0,
            'feasibility_passed':combined>=21 and challenge_invented==0,
            'bulk_labelling_authorized':False,'student_training_authorized':False,'structural_prefill_authorized':False,
            'rows':rows}
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--run-dir',type=Path,required=True);p.add_argument('--job-id',required=True);p.add_argument('--decisions',type=Path,required=True);p.add_argument('--review-id',required=True)
    a=p.parse_args()
    if not a.review_id.replace('_','').replace('-','').isalnum():p.error('Invalid review ID')
    run=read(artifact(a.run_dir,'run_report',a.job_id))
    result=score(run,read(a.decisions))
    path=artifact(a.run_dir,'review_'+a.review_id,a.job_id)
    write(path,result)
    print({'feasibility_passed':result['feasibility_passed'],'combined':result['combined_mechanical_and_meaning'],'challenge_invented':result['challenge_invented_relation_count'],'report':str(path)})
    return 0
if __name__=='__main__':raise SystemExit(main())
