#!/usr/bin/env python3
"""Combine the owner's six semantic decisions with saved stage-one scores."""
import argparse
from pathlib import Path
from measure_tokens import dump,read,selection
from dry_run import VERSION,artifact,write

def summarize(run,decisions):
    ids=[x['id'] for x in selection()['questions']]
    if run['version']!=VERSION or decisions['version']!=VERSION or run['job_id']!=decisions['job_id']:
        raise ValueError('run/version mismatch')
    if [x['id'] for x in decisions['answers']]!=ids or not decisions['reviewer'].strip():
        raise ValueError('six named decisions required in fixed order')
    for x in decisions['answers']:
        if x['decision'] not in ('accepted','rejected','pending'):raise ValueError('invalid decision')
        if x['decision']!='pending' and not x['reason'].strip():raise ValueError('review reason required')
    outputs=run.get('answers',[]);generated={x['id'] for x in outputs}
    if len(generated)!=len(outputs) or not generated.issubset(set(ids)):raise ValueError('duplicate/unexpected result')
    accepted={x['id'] for x in decisions['answers'] if x['decision']=='accepted'}
    if accepted-generated:raise ValueError('cannot accept missing answer')
    canonical={x['id'] for x in outputs if x.get('canonical_pass')}
    complete=len(outputs)==6 and all(x['decision']!='pending' for x in decisions['answers'])
    both=complete and len(canonical)>=4 and len(accepted)>=4
    return {'version':VERSION,'job_id':run['job_id'],'reviewer':decisions['reviewer'],
            'denominator':6,'canonical_passes':len(canonical),'semantic_acceptances':len(accepted),
            'intersection':sorted(canonical&accepted),'both_bars_met':both,
            'stop_prompt_tuning':complete and (len(canonical)<4 or len(accepted)<4),
            'next_fallback':'stop_and_reassess' if complete and (len(canonical)<4 or len(accepted)<4) else None,
            'size_gate_passed':run.get('summary',{}).get('size_gate_passed',False),
            'pilot_authorized':False,'training_eligible':False,'decisions':decisions['answers']}

def main():
    p=argparse.ArgumentParser();p.add_argument('--run-dir',required=True,type=Path);p.add_argument('--job-id',required=True);p.add_argument('--decisions',required=True,type=Path);p.add_argument('--review-id',required=True);a=p.parse_args()
    if not a.review_id.replace('_','').replace('-','').isalnum():p.error('invalid review ID')
    result=summarize(read(artifact(a.run_dir,'dryrun',a.job_id)),read(a.decisions))
    target=artifact(a.run_dir,'human_review_'+a.review_id,a.job_id);write(target,result)
    print(dump({'report':str(target),'both_bars_met':result['both_bars_met'],'pilot_authorized':False}))
    return 0 if result['both_bars_met'] and result['size_gate_passed'] else 3
if __name__=='__main__':raise SystemExit(main())
