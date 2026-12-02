#!/usr/bin/env python3
"""Score the 15 candidate-label meaning decisions with a 95% Wilson interval."""
import argparse
from pathlib import Path
from pilot_support import VERSION,SET,artifact,read,write,dump,wilson

def score(sample,decisions):
    if sample.get('version')!=VERSION or sample.get('set')!=SET or decisions.get('version')!=VERSION or decisions.get('set')!=SET or sample.get('job_id')!=decisions.get('job_id'):
        raise ValueError('Review/sample version or job mismatch')
    ids=[x['id'] for x in sample['sample']]
    answers=decisions.get('answers',[])
    if [x.get('id') for x in answers]!=ids:raise ValueError('Review IDs/order do not match fixed sample')
    reviewer=decisions.get('reviewer','').strip();reviewer_type=decisions.get('reviewer_type')
    if not reviewer or reviewer_type not in ('owner_human','delegated_ai'):
        raise ValueError('Named reviewer and truthful reviewer_type required')
    if reviewer_type=='delegated_ai' and not decisions.get('delegated_by','').strip():
        raise ValueError('Delegated AI review requires delegated_by')
    for answer in answers:
        if answer.get('decision') not in ('accepted','rejected') or not answer.get('reason','').strip():
            raise ValueError('Every sampled answer needs accepted/rejected and a reason')
    correct=sum(x['decision']=='accepted' for x in answers)
    n=len(answers)
    by_id={x['id']:x['stratum'] for x in sample['sample']}
    strata={key:{'population':size,'sampled':0,'correct':0} for key,size in sample['stratum_sizes'].items()}
    for answer in answers:
        group=strata[by_id[answer['id']]]
        group['sampled']+=1
        group['correct']+=answer['decision']=='accepted'
    population=sample['candidate_count']
    represented=[x for x in strata.values() if x['population']]
    if population and all(x['sampled'] for x in represented):
        weighted_rate=sum(x['population']/population*x['correct']/x['sampled'] for x in represented)
        # Bonferroni-adjusted stratum intervals give a conservative combined
        # 95% interval for the weighted candidate-label rate.
        per_stratum_confidence=1-.05/len(represented)
        bounds=[(x['population']/population,wilson(x['correct'],x['sampled'],per_stratum_confidence)) for x in represented]
        weighted_interval={'method':'stratified weighted Wilson with Bonferroni adjustment',
                           'confidence':.95,
                           'lower':sum(weight*b['lower'] for weight,b in bounds),
                           'upper':sum(weight*b['upper'] for weight,b in bounds)}
    else:
        weighted_rate=None;weighted_interval=None
    return {'version':VERSION,'set':SET,'job_id':sample['job_id'],'reviewer':reviewer,
            'reviewer_type':reviewer_type,'delegated_by':decisions.get('delegated_by',''),
            'owner_review':reviewer_type=='owner_human',
            'candidate_kept_count':sample['candidate_count'],'sample_count':n,
            'stratum_sizes':sample['stratum_sizes'],'stratum_sample_counts':sample['stratum_sample_counts'],
            'meaning_correct_count':correct,'meaning_correct_rate':correct/n if n else None,
            'meaning_correct_wilson_95':wilson(correct,n),
            'kept_label_stratified_rate':weighted_rate,'kept_label_stratified_95':weighted_interval,
            'meaning_by_stratum':strata,
            'gate_required':'at least 12 of 15 candidate kept labels meaning-correct',
            'kept_label_meaning_gate_met':n==15 and correct>=12,
            'pending_signoff_required_count':sample['stratum_sizes']['pending'],
            'bulk_labelling_authorized':False,'student_training_authorized':False,
            'decisions':answers}

def main():
    p=argparse.ArgumentParser();p.add_argument('--run-dir',required=True,type=Path)
    p.add_argument('--job-id',required=True);p.add_argument('--decisions',required=True,type=Path)
    p.add_argument('--review-id',required=True);a=p.parse_args()
    if not a.review_id.replace('_','').replace('-','').isalnum():p.error('Invalid review ID')
    sample=read(artifact(a.run_dir,'review_sample',a.job_id))
    result=score(sample,read(a.decisions))
    path=artifact(a.run_dir,'review_score_'+a.review_id,a.job_id)
    write(path,result)
    print(dump({'report':str(path),'kept_label_meaning_gate_met':result['kept_label_meaning_gate_met'],
                'meaning_correct_rate':result['meaning_correct_rate'],
                'meaning_correct_wilson_95':result['meaning_correct_wilson_95'],
                'kept_label_stratified_rate':result['kept_label_stratified_rate'],
                'kept_label_stratified_95':result['kept_label_stratified_95'],
                'bulk_labelling_authorized':False}))
    return 0 if result['kept_label_meaning_gate_met'] else 3
if __name__=='__main__':raise SystemExit(main())
