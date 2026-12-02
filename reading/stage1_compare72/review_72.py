#!/usr/bin/env python3
"""Separate human semantic review for six unmodified 72B answers."""
import argparse
from pathlib import Path
from compare_72 import VERSION,IDS,artifact,write,mt,BASELINE_JOB

def summarize(run,decisions,comparison):
    if run.get('version')!=VERSION or decisions.get('version')!=VERSION or run.get('job_id')!=decisions.get('job_id'):
        raise ValueError('Run/version mismatch')
    if [x.get('id') for x in decisions.get('answers',[])]!=list(IDS) or not decisions.get('reviewer','').strip():
        raise ValueError('Review all six pinned questions in order')
    rows=run.get('answers',[])
    if len(rows)!=6 or {r['id'] for r in rows}!=set(IDS):raise ValueError('Incomplete six-answer run')
    for d in decisions['answers']:
        if d.get('decision') not in ('accepted','rejected','pending'):raise ValueError('Decision must be accepted/rejected/pending')
        if d['decision']!='pending' and not d.get('reason','').strip():raise ValueError('Final decision needs a reason')
    complete=all(d['decision']!='pending' for d in decisions['answers'])
    accepted={d['id'] for d in decisions['answers'] if d['decision']=='accepted'}
    canonical={r['id'] for r in rows if r.get('canonical_pass')}
    result={'version':VERSION,'job_id':run['job_id'],'baseline_job':BASELINE_JOB,
            'reviewer':decisions['reviewer'],'denominator':6,'qwen72_canonical':len(canonical),
            'qwen72_semantic':len(accepted),'qwen72_intersection':sorted(canonical&accepted),
            'qwen32_canonical':comparison['qwen32_canonical'],'qwen32_semantic':'pending formal review',
            'review_complete':complete,'both_bars_met':complete and len(canonical)>=4 and len(accepted)>=4,
            'size_gate_passed':run.get('summary',{}).get('size_gate_passed',False),
            'fresh_dev_confirmation_required':True,'pilot_authorized':False,'training_eligible':False,
            'decisions':decisions['answers']}
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--run-dir',required=True,type=Path);p.add_argument('--job-id',required=True)
    p.add_argument('--decisions',required=True,type=Path);p.add_argument('--review-id',required=True);a=p.parse_args()
    if not a.review_id.replace('_','').replace('-','').isalnum():p.error('Invalid review ID')
    result=summarize(mt.read(artifact(a.run_dir,'dryrun',a.job_id)),mt.read(a.decisions),mt.read(artifact(a.run_dir,'comparison',a.job_id)))
    target=artifact(a.run_dir,'human_review_'+a.review_id,a.job_id);write(target,result)
    print(mt.dump({'report':str(target),'both_bars_met':result['both_bars_met'],'pilot_authorized':False}))
    return 0 if result['both_bars_met'] and result['size_gate_passed'] else 3
if __name__=='__main__':raise SystemExit(main())
