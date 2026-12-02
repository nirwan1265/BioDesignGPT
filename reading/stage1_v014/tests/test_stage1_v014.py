"""Synthetic structure and frozen-run protocol checks for stage-one 0.4."""
import copy,hashlib,json,sys,unittest
from pathlib import Path
from jsonschema import Draft202012Validator
HERE=Path(__file__).resolve().parents[1]
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from contract import SCHEMA
from stage1_validate import validate
from measure_tokens import fixtures,selection,verify_source,verify_inputs,read
from dry_run import VERSION,decoder_schema,ordered,evaluate,feedback_errors,needs_feedback,summarize
from review import summarize as review_summary

class Tokenizer:
    def encode(self,text,**kwargs):return [0]*100

class Stage104Tests(unittest.TestCase):
    def unit_case(self,child_role='experimental',parent_role='observation',inside=True):
        source={'text':'Nested wells in plates'}
        units=[{'name':'wells','e':'wells','role':child_role},
               {'name':'plates','e':'plates','role':parent_role}]
        if inside:units[0]['inside']={'name':'plates'}
        return {'v':'stage1.0.4','units':units},source

    def test_experimental_cannot_be_inside_observation(self):
        doc,source=self.unit_case()
        report=validate(doc,source)
        self.assertFalse(report['valid'])
        self.assertEqual([x['code'] for x in report['errors']],['experimental_inside_observation'])
        self.assertEqual(report['errors'][0]['path'],'/units/0/inside/name')
        raw=json.dumps(ordered(doc,decoder_schema()),separators=(',',':'))
        outcome=evaluate(raw,source,'stop',Tokenizer())
        self.assertTrue(needs_feedback(outcome))
        self.assertEqual(feedback_errors(outcome)[0]['code'],'experimental_inside_observation')

    def test_observation_inside_experimental_is_allowed(self):
        doc,source=self.unit_case('observation','experimental')
        self.assertTrue(validate(doc,source)['valid'])

    def test_experimental_inside_non_observation_is_allowed(self):
        for role in ('experimental','housing','sampling','lineage'):
            with self.subTest(role=role):
                doc,source=self.unit_case('experimental',role)
                self.assertTrue(validate(doc,source)['valid'])

    def test_inside_cycles_still_reported(self):
        doc,source=self.unit_case('experimental','observation')
        doc['units'][1]['inside']={'name':'wells'}
        codes=[x['code'] for x in validate(doc,source)['errors']]
        self.assertIn('experimental_inside_observation',codes)
        self.assertIn('unit_cycle',codes)
        doc['units'][0]['role']='observation'
        codes=[x['code'] for x in validate(doc,source)['errors']]
        self.assertNotIn('experimental_inside_observation',codes)
        self.assertIn('unit_cycle',codes)
        doc['units'][1]['inside']={'name':'plates'}
        self.assertIn('unit_cycle',[x['code'] for x in validate(doc,source)['errors']])

    def test_unknown_parent_still_hard_error(self):
        doc,source=self.unit_case()
        doc['units'][0]['inside']={'name':'undeclared'}
        self.assertIn('unlinked_name',[x['code'] for x in validate(doc,source)['errors']])

    def test_schema_examples_and_frozen_inputs(self):
        self.assertEqual(SCHEMA,read(HERE/'schema.stage1.0.4.json'))
        self.assertEqual(len(fixtures()),6)
        for name,c,s in fixtures():
            with self.subTest(name=name):
                self.assertEqual(c['v'],'stage1.0.4')
                self.assertEqual(validate(c,s),read(HERE/'examples'/f'{name}.expanded.json'))
                self.assertTrue(Draft202012Validator(decoder_schema()).is_valid(ordered(c,decoder_schema())))
        zero={'v':'stage1.0.4','counts':[{'amount':0,'e':'0 plants','what':'plants'}]}
        self.assertFalse(Draft202012Validator(SCHEMA).is_valid(zero))
        self.assertEqual(verify_inputs(),read(HERE/'INPUTS.stage1.0.4.json')['sha256'])

    def test_fresh_selection_pinned_and_new(self):
        fresh=selection('fresh')
        ids=[q['id'] for q in fresh['questions']]
        self.assertEqual(ids,['pq_0717','pq_1498','pq_0379','pq_0406','pq_0245','pq_0493'])
        self.assertTrue(verify_source(ROOT,'fresh')['verified'])
        old=set()
        for p in (ROOT/'reading').rglob('dev_questions*.json'):
            if p.parent==HERE:continue
            old.update(q['id'] for q in json.loads(p.read_text()).get('questions',[]))
        for p in (ROOT/'reading').rglob('protocol_questions*.json'):
            old.update(q['id'] for q in json.loads(p.read_text()).get('questions',[]))
        self.assertFalse(old&set(ids))
        rows=[json.loads(x) for x in (ROOT/fresh['source_path']).read_text().splitlines()]
        rank=sorted((hashlib.sha256((fresh['selection_salt']+r['id']).encode()).hexdigest(),r) for r in rows if r['id'] not in old)
        chosen=[];papers=set()
        for _,r in rank:
            if r['paper'] in papers:continue
            chosen.append(r['id']);papers.add(r['paper'])
            if len(chosen)==6:break
        self.assertEqual(chosen,ids)
        with self.assertRaises(ValueError):selection('protocol')

    def test_bars_and_review_provenance(self):
        ids=[q['id'] for q in selection('fresh')['questions']]
        rows=[{'id':identifier,'hard_error_free':i<5,'fully_resolved':i==0,
            'pending_items_by_type':{},'validation':{'review':[]},'minified_tokens':300} for i,identifier in enumerate(ids)]
        final=summarize(rows)
        self.assertEqual(final['hard_error_free_count'],5)
        run={'version':VERSION,'set':'fresh','job_id':'fake','answers':rows,
            'first_pass_summary':{'hard_error_free_count':3},'after_feedback_summary':final}
        decisions={'version':VERSION,'set':'fresh','job_id':'fake','reviewer':'Named AI reviewer',
            'reviewer_type':'delegated_ai','delegated_by':'Nirwan Tandukar',
            'answers':[{'id':identifier,'decision':'accepted' if i<4 else 'rejected','reason':'reviewed'} for i,identifier in enumerate(ids)]}
        scored=review_summary(run,decisions)
        self.assertTrue(scored['fresh_both_bars_met'])
        self.assertFalse(scored['owner_review'])
        self.assertFalse(scored['pilot_authorized'])
        rows[4]['hard_error_free']=False
        run['after_feedback_summary']=summarize(rows)
        self.assertFalse(review_summary(run,decisions)['fresh_both_bars_met'])

if __name__=='__main__':unittest.main()
