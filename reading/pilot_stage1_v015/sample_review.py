#!/usr/bin/env python3
"""Make a deterministic 15-answer review bundle from candidate kept labels."""
import argparse,json
from pathlib import Path
from pilot_support import (VERSION,SET,artifact,selection,review_sample,plain_reading,
                           read,write,dump)

def final_result(directory,row,job):
    attempt=row['final_attempt']
    if attempt not in ('first','feedback'):raise ValueError('Unexpected final attempt')
    result=read(artifact(directory,row['id']+'_'+attempt+'_result',job))
    if result['id']!=row['id'] or result['hard_error_free']!=row['hard_error_free'] or result.get('minified_tokens')!=row.get('minified_tokens'):
        raise ValueError('Saved final result differs from report: '+row['id'])
    return result

def review_material(directory,report):
    if report.get('version')!=VERSION or report.get('set')!=SET or not report.get('run_complete'):
        raise ValueError('Expected completed stage-one 0.5 pilot')
    rows=report['answers'];job=report['job_id']
    sample=review_sample(rows)
    questions={q['id']:q for q in selection()['questions']}
    material=[]
    for item in sample['sample']:
        row=next(r for r in rows if r['id']==item['id'])
        result=final_result(directory,row,job)
        path=artifact(directory,row['id']+'_'+row['final_attempt']+'_raw',job,'txt')
        compact=json.loads(path.read_text())
        material.append({**item,'split':questions[item['id']]['split'],
                         'question':questions[item['id']]['prompt'],
                         'reading_plain':plain_reading(compact),
                         'raw_file':path.name,'pending_items_by_type':row.get('pending_items_by_type',{}),
                         'review_flags':result.get('validation',{}).get('review',[])})
    return sample,material

def write_review_bundle(directory,report):
    job=report['job_id'];sample,material=review_material(directory,report)
    write(artifact(directory,'review_sample',job),{'job_id':job,'version':VERSION,'set':SET,**sample})
    write(artifact(directory,'review_material',job),{'job_id':job,'version':VERSION,'set':SET,'answers':material})
    template={'job_id':job,'version':VERSION,'set':SET,'reviewer':'','reviewer_type':'','delegated_by':'',
              'answers':[{'id':item['id'],'decision':'pending','reason':''} for item in material]}
    write(artifact(directory,'review_template',job),template)
    def cell(text):return str(text).replace('|','\\|').replace('\n','<br>')
    lines=['# Stage-one 0.5 pilot: candidate-label meaning review','',
           f'Job `{job}`; {sample["candidate_count"]} candidate kept labels; {sample["sample_count"]} selected.',
           'Only final answers with no hard validator error and at most 700 minified r3 tokens are sampled.',
           'Pending flags still need separate sign-off before a candidate can train a student.','',
           '| ID | Original question | Model reading | Pending items |','|---|---|---|---|']
    for item in material:
        lines.append('| '+item['id']+' | '+cell(item['question'])+' | '+cell(item['reading_plain'])+' | '+cell(item['pending_items_by_type'])+' |')
    lines+=['','Fill the versioned `review_template` JSON with a named reviewer, accepted/rejected decisions and reasons.',
            'The 12/15 gate is scored only when all 15 candidate answers receive decisions.','']
    path=artifact(directory,'review_table',job,'md')
    with path.open('x',encoding='utf-8') as f:f.write('\n'.join(lines))
    return {'sample':sample,'material_count':len(material),'table':str(path)}

def main():
    p=argparse.ArgumentParser();p.add_argument('--run-dir',required=True,type=Path);p.add_argument('--job-id',required=True)
    a=p.parse_args();report=read(artifact(a.run_dir,'pilot_run',a.job_id))
    result=write_review_bundle(a.run_dir,report)
    print(dump(result))
    return 0
if __name__=='__main__':raise SystemExit(main())
