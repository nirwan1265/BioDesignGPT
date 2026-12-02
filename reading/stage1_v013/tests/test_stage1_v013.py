"""Versioned zero-count guard, pinned sets and one-feedback evaluation."""
import copy,hashlib,json,sys,unittest
from pathlib import Path
from jsonschema import Draft202012Validator
HERE=Path(__file__).resolve().parents[1]
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from contract import SCHEMA
from stage1_validate import validate
from measure_tokens import fixtures,selection,verify_source,verify_inputs,read
from dry_run import (VERSION,REVISION,TEACHER,decoder_schema,ordered,evaluate,
                     feedback_errors,feedback_messages,needs_feedback,summarize)
from review import summarize as review_summary
class Tokenizer:
 def encode(self,text,**kwargs):return [0]*100
class Stage103Tests(unittest.TestCase):
 def test_schema_rejects_zero_and_keeps_positive_count(self):
  self.assertEqual(SCHEMA,read(HERE/'schema.stage1.0.3.json'))
  zero={'v':'stage1.0.3','counts':[{'amount':0,'e':'0 plants','what':'plants'}]}
  self.assertFalse(Draft202012Validator(SCHEMA).is_valid(zero))
  self.assertFalse(Draft202012Validator(decoder_schema()).is_valid(ordered(zero,decoder_schema())))
  zero['counts'][0]['amount']=1
  self.assertTrue(Draft202012Validator(SCHEMA).is_valid(zero))
 def test_examples_have_new_version_and_saved_validation(self):
  self.assertEqual(len(fixtures()),6)
  for name,c,s in fixtures():
   with self.subTest(name=name):
    self.assertEqual(c['v'],'stage1.0.3')
    self.assertEqual(validate(c,s),read(HERE/'examples'/f'{name}.expanded.json'))
    self.assertTrue(Draft202012Validator(decoder_schema()).is_valid(ordered(c,decoder_schema())))
 def test_feedback_only_for_hard_failure_and_uses_own_errors(self):
  c={'v':'stage1.0.3','units':[{'name':'plots','e':'plots','role':'experimental'}],
     'counts':[{'amount':2,'e':'2 plants per plot','what':'plants','per':'plot'}]}
  source={'text':'2 plants per plot; plots randomised'}
  raw=json.dumps(ordered(c,decoder_schema()),separators=(',',':'))
  good=evaluate(raw,source,'stop',Tokenizer())
  self.assertTrue(good['hard_error_free']);self.assertFalse(good['fully_resolved'])
  self.assertFalse(needs_feedback(good))
  bad=evaluate('{"v":"stage1.0.3","counts":[{"amount":0,"e":"how many?","what":"plants"}]}',source,'stop',Tokenizer())
  self.assertFalse(bad['hard_error_free']);self.assertTrue(needs_feedback(bad))
  errors=feedback_errors(bad)
  self.assertEqual(errors[0]['code'],'schema')
  self.assertEqual(errors[0]['path'],'/counts/0/amount')
  messages=feedback_messages(source['text'],raw,errors)
  self.assertEqual(messages[-2]['content'],raw)
  self.assertIn('Validator errors:',messages[-1]['content'])
  self.assertEqual(c['counts'][0]['amount'],2)
 def test_validator_hard_errors_in_feedback_list(self):
  c={'v':'stage1.0.3','units':[{'name':'plots','e':'plots','role':'experimental'}],
     'counts':[{'amount':7,'e':'three plots','what':'plots'}]}
  raw=json.dumps(ordered(c,decoder_schema()),separators=(',',':'))
  out=evaluate(raw,{'text':'three plots'},'stop',Tokenizer())
  self.assertEqual([e['code'] for e in feedback_errors(out)],['number_not_supported'])
  self.assertTrue(needs_feedback(out))
 def test_summary_preserves_pending_and_interpreted_workload(self):
  ids=[q['id'] for q in selection('protocol')['questions']]
  rows=[]
  for i,identifier in enumerate(ids):
   rows.append({'id':identifier,'hard_error_free':i<5,'fully_resolved':i==0,
       'pending_items_by_type':{} if i==0 else {'count_name_unresolved':1},
       'validation':{'review':[{'code':'interpreted'}, {'code':'count_name_unresolved'}]},
       'minified_tokens':300})
  report=summarize(rows)
  self.assertEqual(report['hard_error_free_count'],5)
  self.assertEqual(report['fully_resolved_count'],1)
  self.assertEqual(report['pending_items_by_type'],{'count_name_unresolved':5})
  self.assertEqual(report['review_items_by_type'],{'count_name_unresolved':6,'interpreted':6})
  self.assertTrue(report['size_gate_passed'])
 def test_fresh_selection_is_hash_fixed_and_protocol_is_old_six(self):
  protocol=selection('protocol');fresh=selection('fresh')
  self.assertEqual([q['id'] for q in protocol['questions']],['pq_0260','pq_1251','pq_1446','pq_1532','pq_0318','pq_0261'])
  self.assertEqual([q['id'] for q in fresh['questions']],['pq_0020','pq_0757','pq_1590','pq_1112','pq_0814','pq_1617'])
  self.assertFalse({q['id'] for q in protocol['questions']}&{q['id'] for q in fresh['questions']})
  self.assertTrue(verify_source(ROOT,'protocol')['verified'])
  self.assertTrue(verify_source(ROOT,'fresh')['verified'])
  old=set()
  for p in (ROOT/'reading').rglob('dev_questions*.json'):
   if p.parent==HERE:continue
   old.update(q['id'] for q in json.loads(p.read_text()).get('questions',[]))
  self.assertFalse(old&{q['id'] for q in fresh['questions']})
  salt=fresh['selection_salt']
  rows=[json.loads(x) for x in (ROOT/fresh['source_path']).read_text().splitlines()]
  rank=sorted((hashlib.sha256((salt+r['id']).encode()).hexdigest(),r) for r in rows if r['id'] not in old)
  chosen=[];papers=set()
  for _,r in rank:
   if r['paper'] in papers:continue
   chosen.append(r['id']);papers.add(r['paper'])
   if len(chosen)==6:break
  self.assertEqual(chosen,[q['id'] for q in fresh['questions']])
 def test_review_requires_five_final_and_four_owner_acceptances(self):
  ids=[q['id'] for q in selection('fresh')['questions']]
  rows=[{'id':identifier,'hard_error_free':i<5,'fully_resolved':i==0} for i,identifier in enumerate(ids)]
  run={'version':VERSION,'set':'fresh','job_id':'fake','answers':rows,
      'first_pass_summary':{'hard_error_free_count':2},
      'after_feedback_summary':{'hard_error_free_count':5,'fully_resolved_count':1,
         'pending_items_by_type':{'evidence_ambiguous':3},'review_items_by_type':{'interpreted':5},'size_gate_passed':True}}
  decisions={'version':VERSION,'set':'fresh','job_id':'fake',
      'reviewer':'Claude (AI reviewer)','reviewer_type':'delegated_ai','delegated_by':'Nirwan Tandukar',
      'answers':[{'id':identifier,'decision':'accepted' if i<4 else 'rejected','reason':'checked'} for i,identifier in enumerate(ids)]}
  report=review_summary(run,decisions)
  self.assertTrue(report['fresh_both_bars_met'])
  self.assertEqual(len(report['intersection']),4)
  self.assertFalse(report['owner_review'])
  self.assertFalse(report['pilot_authorized'])
  decisions['delegated_by']=''
  with self.assertRaisesRegex(ValueError,'delegated_by'):review_summary(run,decisions)
  decisions['delegated_by']='Nirwan Tandukar'
  run['answers'][4]['hard_error_free']=False;run['after_feedback_summary']['hard_error_free_count']=4
  self.assertFalse(review_summary(run,decisions)['fresh_both_bars_met'])
  run['set']='protocol';decisions['set']='protocol'
  with self.assertRaisesRegex(ValueError,'fixed order'):review_summary(run,decisions)
 def test_saved_audit_and_manifest(self):
  audit=read(HERE/'AUDIT_2228196.json')
  self.assertEqual((audit['hard_error_free_count'],audit['fully_resolved_count'],sum(audit['pending_items_by_type'].values())),(2,0,9))
  self.assertEqual(audit['saved_summary_review_items_by_type'],{})
  self.assertEqual(audit['per_result_review_items_by_type']['interpreted'],29)
  self.assertEqual(audit['delegated_review']['semantic_acceptances'],4)
  self.assertEqual(audit['delegated_review']['intersection'],['pq_0261','pq_1446'])
  self.assertFalse(audit['delegated_review']['owner_review'])
  self.assertEqual(verify_inputs(),read(HERE/'INPUTS.stage1.0.3.json')['sha256'])
  self.assertEqual(TEACHER,'Qwen/Qwen2.5-72B-Instruct-AWQ')
  self.assertEqual(REVISION,'698703eae6604af048a3d2f509995dc302088217')
if __name__=='__main__':unittest.main()
