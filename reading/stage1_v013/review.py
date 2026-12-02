#!/usr/bin/env python3
"""Combine the owner's six fixed-case semantic decisions with both passes."""
import argparse
from pathlib import Path
from measure_tokens import dump,read,selection
from dry_run import VERSION,artifact,write

def summarize(run,decisions):
    case_set=run.get('set')
    if case_set not in ('protocol','fresh'):raise ValueError('Unknown question set')
    ids=[x['id'] for x in selection(case_set)['questions']]
    if run.get('version')!=VERSION or decisions.get('version')!=VERSION or run.get('job_id')!=decisions.get('job_id') or decisions.get('set')!=case_set:
        raise ValueError('Run/version/set mismatch')
    if [x.get('id') for x in decisions.get('answers',[])]!=ids or not decisions.get('reviewer','').strip():
        raise ValueError('Six named decisions required in fixed order')
    reviewer_type=decisions.get('reviewer_type')
    if reviewer_type not in ('owner_human','delegated_ai'):
        raise ValueError('Record reviewer_type as owner_human or delegated_ai')
    if reviewer_type=='delegated_ai' and not decisions.get('delegated_by','').strip():
        raise ValueError('Delegated AI review needs delegated_by')
    for x in decisions['answers']:
        if x.get('decision') not in ('accepted','rejected','pending'):raise ValueError('Invalid decision')
        if x['decision']!='pending' and not x.get('reason','').strip():raise ValueError('Review reason required')
    rows=run.get('answers',[])
    if len(rows)!=6 or [r.get('id') for r in rows]!=ids:raise ValueError('Incomplete or reordered outputs')
    final=run.get('after_feedback_summary',{})
    first=run.get('first_pass_summary',{})
    hard={r['id'] for r in rows if r.get('hard_error_free')}
    resolved={r['id'] for r in rows if r.get('fully_resolved')}
    if len(hard)!=final.get('hard_error_free_count') or len(resolved)!=final.get('fully_resolved_count'):
        raise ValueError('Saved summary does not match per-question results')
    accepted={x['id'] for x in decisions['answers'] if x['decision']=='accepted'}
    complete=all(x['decision']!='pending' for x in decisions['answers'])
    both=case_set=='fresh' and complete and len(hard)>=5 and len(accepted)>=4 and final.get('size_gate_passed',False)
    return {'version':VERSION,'job_id':run['job_id'],'set':case_set,'reviewer':decisions['reviewer'],
            'reviewer_type':reviewer_type,'delegated_by':decisions.get('delegated_by',''),
            'owner_review':reviewer_type=='owner_human',
            'denominator':6,'first_pass_hard_error_free_count':first.get('hard_error_free_count'),
            'after_feedback_hard_error_free_count':len(hard),
            'pending_items_by_type':final.get('pending_items_by_type',{}),
            'review_items_by_type':final.get('review_items_by_type',{}),
            'fully_resolved_count':len(resolved),'semantic_acceptances':len(accepted),
            'intersection':sorted(hard&accepted),'review_complete':complete,
            'fresh_both_bars_met':both,'size_gate_passed':final.get('size_gate_passed',False),
            'pilot_authorized':False,'training_eligible':False,'decisions':decisions['answers']}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--run-dir',required=True,type=Path);p.add_argument('--job-id',required=True)
    p.add_argument('--set',choices=('protocol','fresh'),required=True)
    p.add_argument('--decisions',required=True,type=Path);p.add_argument('--review-id',required=True)
    a=p.parse_args()
    if not a.review_id.replace('_','').replace('-','').isalnum():p.error('Invalid review ID')
    run=read(artifact(a.run_dir,'dryrun',a.job_id,a.set))
    result=summarize(run,read(a.decisions))
    target=artifact(a.run_dir,'human_review_'+a.review_id,a.job_id,a.set)
    write(target,result)
    print(dump({'report':str(target),'fresh_both_bars_met':result['fresh_both_bars_met'],
                'pilot_authorized':False}))
    return 0 if (result['review_complete'] if a.set=='protocol' else result['fresh_both_bars_met']) else 3
if __name__=='__main__':raise SystemExit(main())
