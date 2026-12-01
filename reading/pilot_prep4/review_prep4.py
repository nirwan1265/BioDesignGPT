#!/usr/bin/env python3
"""Combine explicit human decisions with saved scores; never edit raw answers."""
import argparse
from pathlib import Path
from support_prep4 import VERSION, PREP, EXPECTED, artifact, read_json, write_json, sha, dumps, run_tag


def summarize(report, review):
    ids = EXPECTED['main']
    if (review.get('schema_version') != VERSION or review.get('preparation_version') != PREP
        or review.get('run_id') != report.get('run_id') or report.get('schema_version') != VERSION
        or report.get('preparation_version') != PREP or not review.get('reviewer', '').strip()):
        raise ValueError('Review identity/version/run mismatch')
    decisions = review.get('answers', [])
    if [r.get('id') for r in decisions] != list(ids):
        raise ValueError('Review all six pinned IDs once, in order')
    for row in decisions:
        if row.get('decision') not in ('accepted', 'rejected', 'pending'):
            raise ValueError('Decision must be accepted, rejected or pending')
        if row['decision'] != 'pending' and not row.get('reason', '').strip():
            raise ValueError('Final decisions require a semantic-review reason')
    answers = report.get('answers', [])
    if len({a['id'] for a in answers}) != len(answers) or any(a['id'] not in ids for a in answers):
        raise ValueError('Duplicate/unexpected run result')
    generated = {a['id'] for a in answers if not a.get('generation_error')}
    accepted = {r['id'] for r in decisions if r['decision'] == 'accepted'}
    if accepted - generated:
        raise ValueError('Cannot accept a missing or generation-error answer')
    canonical = {a['id'] for a in answers if a.get('canonical_pass') and a.get('finish_reason') == 'stop'}
    complete = all(r['decision'] != 'pending' for r in decisions)
    generation_complete = len(generated) == 6
    both = generation_complete and len(canonical) >= 4 and len(accepted) >= 4 and complete
    stop = generation_complete and (len(canonical) < 4 or (complete and len(accepted) < 4))
    return {'schema_version': VERSION, 'preparation_version': PREP, 'run_id': report['run_id'],
            'reviewer': review['reviewer'], 'denominator': 6, 'generation_complete': generation_complete,
            'canonical_count': len(canonical), 'semantic_count': len(accepted),
            'intersection_count': len(canonical & accepted), 'intersection_ids': sorted(canonical & accepted),
            'review_complete': complete, 'both_bars_met': both, 'stop_prompt_tuning': stop,
            'size_gate_passed': report.get('groups', {}).get('main', {}).get('compact_size_gate', False),
            'first_fallback': 'reduced_first_stage_reading', 'pilot_authorized': False,
            'training_eligible': False, 'decisions': decisions}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run-dir', required=True, type=Path)
    p.add_argument('--run-id', required=True)
    p.add_argument('--decisions', required=True, type=Path)
    p.add_argument('--review-id', required=True, help='Unique identifier for this human review; no overwrites')
    a = p.parse_args()
    run_tag(a.review_id)
    report_path = artifact(a.run_dir, 'dryrun', a.run_id)
    report, review = read_json(report_path), read_json(a.decisions)
    result = summarize(report, review)
    result.update(dryrun_sha256=sha(report_path), decisions_sha256=sha(a.decisions))
    target = artifact(a.run_dir, 'human_review_' + a.review_id, a.run_id)
    write_json(target, result)
    print(dumps({'report': str(target), **result}))
    return 0 if result['both_bars_met'] and result['size_gate_passed'] else 3


if __name__ == '__main__':
    raise SystemExit(main())
