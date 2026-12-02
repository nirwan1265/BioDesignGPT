"""Synthetic pilot sampling, gate, provenance and frozen-source checks."""
import hashlib,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parents[1]
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from pilot_support import (VERSION,SET,SAMPLE_SALT,artifact,selection,verify_source,verify_inputs,
                           review_sample,wilson,plain_reading,frozen_run,frozen_tokens,write,read)
from pilot_run import summarize
from sample_review import write_review_bundle
from score_review import score

class PilotTests(unittest.TestCase):
    def rows(self,kept=30,pending=15):
        return [{'id':f'synthetic_{i:02d}','hard_error_free':i<kept,'fully_resolved':i<kept-pending,
                 'pending_items_by_type':{'evidence_ambiguous':1} if kept-pending<=i<kept else {},
                 'minified_tokens':300,'validation':{'review':[],'errors':[]},'final_attempt':'first'}
                for i in range(60)]

    def test_selection_is_pinned_to_permitted_development_sources(self):
        d=selection();self.assertEqual(len(d['questions']),60)
        self.assertEqual([q['split'] for q in d['questions']],['dev']*40+['dev2']*20)
        self.assertTrue(verify_source(ROOT)['verified'])
        old=set()
        for pattern in ('dev_questions*.json','protocol_questions*.json'):
            for p in (ROOT/'reading').rglob(pattern):
                old.update(q['id'] for q in json.loads(p.read_text()).get('questions',[]))
        self.assertFalse(old&{q['id'] for q in d['questions']})
        papers=set();chosen=[]
        for split,target in (('dev',40),('dev2',20)):
            src=ROOT/d['source_files'][split]['path']
            rows=[json.loads(line) for line in src.read_text().splitlines()]
            ranked=sorted((hashlib.sha256((d['selection_salt']+row['id']).encode()).hexdigest(),row)
                          for row in rows if row['id'] not in old)
            count=0
            for _,row in ranked:
                if row['paper'] in papers:continue
                papers.add(row['paper']);chosen.append(row['id']);count+=1
                if count==target:break
        self.assertEqual(chosen,[q['id'] for q in d['questions']])
        self.assertEqual(verify_inputs(),read(HERE/'INPUTS.pilot_stage1.0.5.json')['sha256'])

    def test_pilot_uses_frozen_reader_functions(self):
        self.assertEqual(VERSION,'stage1_0.5')
        self.assertEqual(frozen_run.VERSION,'stage1_0.5')
        self.assertEqual(frozen_run.TEACHER,'Qwen/Qwen2.5-72B-Instruct-AWQ')
        self.assertEqual(len(frozen_tokens.fixtures()),7)
        messages=frozen_tokens.messages('Synthetic question?')
        self.assertEqual(messages[-1]['content'],'Synthetic question?')
        self.assertEqual(len(messages),10)  # system + four synthetic demonstrations + question

    def test_candidate_sample_is_stratified_reproducible_and_kept_only(self):
        rows=self.rows(30,15);sample=review_sample(rows)
        self.assertEqual(sample['candidate_count'],30)
        self.assertEqual(sample['sample_count'],15)
        self.assertEqual(sum(sample['stratum_sample_counts'].values()),15)
        self.assertEqual(sample['stratum_sizes'],{'no_pending':15,'pending':15})
        self.assertTrue({x['id'] for x in sample['sample']}<=
                        {r['id'] for r in rows if r['hard_error_free']})
        self.assertEqual(sample,review_sample(rows))
        self.assertEqual(len({x['id'] for x in sample['sample']}),15)
        for x in sample['sample']:
            self.assertEqual(x['selection_sha256'],hashlib.sha256((SAMPLE_SALT+x['id']).encode()).hexdigest())
        rows[0]['minified_tokens']=701
        self.assertEqual(review_sample(rows)['candidate_count'],29)

    def test_small_stratum_and_fewer_than_fifteen(self):
        sample=review_sample(self.rows(60,1))
        self.assertEqual(sample['stratum_sample_counts']['pending'],1)
        self.assertEqual(sample['sample_count'],15)
        sample=review_sample(self.rows(10,1))
        self.assertEqual(sample['sample_count'],10)
        self.assertFalse(sample['sample_complete'])
        self.assertEqual(sample['candidate_count'],10)

    def test_score_requires_twelve_of_fifteen_and_attributes_reviewer(self):
        sample=review_sample(self.rows(30,15));sample.update(version=VERSION,set=SET,job_id='synthetic_job')
        answers=[{'id':x['id'],'decision':'accepted' if i<12 else 'rejected','reason':'checked'}
                 for i,x in enumerate(sample['sample'])]
        decisions={'version':VERSION,'set':SET,'job_id':'synthetic_job','reviewer':'Named reviewer',
                   'reviewer_type':'delegated_ai','delegated_by':'Nirwan Tandukar','answers':answers}
        result=score(sample,decisions)
        self.assertTrue(result['kept_label_meaning_gate_met'])
        self.assertFalse(result['owner_review'])
        self.assertFalse(result['bulk_labelling_authorized'])
        self.assertEqual(result['meaning_correct_rate'],.8)
        interval=result['meaning_correct_wilson_95']
        self.assertLess(interval['lower'],.8)
        self.assertGreater(interval['upper'],.8)
        self.assertIsNotNone(result['kept_label_stratified_rate'])
        weighted=result['kept_label_stratified_95']
        self.assertLess(weighted['lower'],result['kept_label_stratified_rate'])
        self.assertGreater(weighted['upper'],result['kept_label_stratified_rate'])
        answers[11]['decision']='rejected'
        self.assertFalse(score(sample,decisions)['kept_label_meaning_gate_met'])
        answers[11]['decision']='accepted'
        decisions['answers']=answers[:-1]
        with self.assertRaises(ValueError):score(sample,decisions)
        small=review_sample(self.rows(10,1));small.update(version=VERSION,set=SET,job_id='synthetic_job')
        decisions['answers']=[{'id':x['id'],'decision':'accepted','reason':'checked'} for x in small['sample']]
        self.assertFalse(score(small,decisions)['kept_label_meaning_gate_met'])

    def test_summary_and_plain_reading_use_synthetic_cases(self):
        rows=self.rows(60,10)
        result=summarize(rows)
        self.assertTrue(result['complete'])
        self.assertEqual(result['candidate_kept_count'],60)
        self.assertTrue(result['size_gate_passed'])
        rows[0]['minified_tokens']=701
        self.assertFalse(summarize(rows)['size_gate_passed'])
        compact={'v':'stage1.0.5','factors':[{'name':'dose','role':'applied','e':'dose','levels':[{'name':'low','e':'low'}]}],
                 'units':[{'name':'wells','e':'wells','role':'experimental'}],
                 'counts':[{'amount_min':2,'amount_max':4,'e':'2–4 wells','what':'wells'}]}
        plain=plain_reading(compact)
        self.assertIn('Factor dose (applied)',plain)
        self.assertIn('Count: 2–4 wells',plain)

    def test_review_bundle_contains_only_synthetic_candidate_answers(self):
        rows=self.rows(15,5);report={'version':VERSION,'set':SET,'job_id':'synthetic_job',
                                     'run_complete':True,'answers':rows}
        synthetic={'questions':[{'id':r['id'],'split':'dev','prompt':'How many synthetic wells?'} for r in rows]}
        with tempfile.TemporaryDirectory() as temp,patch('sample_review.selection',return_value=synthetic):
            directory=Path(temp);sample=review_sample(rows)
            for item in sample['sample']:
                row=next(x for x in rows if x['id']==item['id'])
                write(artifact(directory,row['id']+'_first_result','synthetic_job'),
                      {'id':row['id'],'hard_error_free':True,'minified_tokens':300,'validation':{'review':[]}})
                artifact(directory,row['id']+'_first_raw','synthetic_job','txt').write_text('{"v":"stage1.0.5"}')
            result=write_review_bundle(directory,report)
            self.assertEqual(result['material_count'],15)
            material=read(artifact(directory,'review_material','synthetic_job'))
            self.assertEqual(len(material['answers']),15)
            self.assertTrue(all(x['question']=='How many synthetic wells?' for x in material['answers']))
            self.assertTrue(Path(result['table']).is_file())

if __name__=='__main__':unittest.main()
