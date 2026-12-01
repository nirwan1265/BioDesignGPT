"""Stage-one evidence, typed-name linking, six-case gates and saved examples."""
import copy,json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from contract import SCHEMA
from stage1_validate import validate
from measure_tokens import fixtures,selection,verify_source,read
from dry_run import decoder_schema,ordered,evaluate,summarize
from review import summarize as review_summary
from jsonschema import Draft202012Validator
class Tokenizer:
 def encode(self,text,**kwargs):return [0]*100
class Stage1Tests(unittest.TestCase):
 def test_examples_are_exact_and_can_be_expanded(self):
  self.assertEqual(len(fixtures()),5)
  for name,c,s in fixtures():
   with self.subTest(name=name):
    r=validate(c,s);self.assertTrue(r['canonical_pass']);self.assertFalse(r['training_eligible'])
    self.assertEqual(r,read(ROOT/'examples'/f'{name}.expanded.json'))
 def test_no_model_id_or_pointer_fields(self):
  for _,c,_ in fixtures():
   self.assertTrue(Draft202012Validator(SCHEMA).is_valid(c))
   for key in ('id','path','parent','applied_to'):
    self.assertNotIn('"'+key+'":',json.dumps(c))
  bad={'v':'stage1.0.1','factors':[{'id':'x','name':'x','e':'x','role':'applied'}]}
  self.assertFalse(Draft202012Validator(SCHEMA).is_valid(bad))
 def test_optional_judgements_mark_interpreted_but_copied_quote_is_hard(self):
  c={'v':'stage1.0.1','factors':[{'name':'drug','e':'drug','role':'applied','levels_complete':False}]}
  r=validate(c,{'text':'drug'});self.assertTrue(r['canonical_pass'])
  self.assertEqual(r['expanded']['factors'][0]['role_status'],'interpreted')
  self.assertEqual(r['expanded']['factors'][0]['levels_complete_status'],'interpreted')
  self.assertEqual({x['path'] for x in r['review']},{'/factors/0/role_e','/factors/0/levels_complete_e'})
  c['factors'][0]['role_e']='invented'
  self.assertIn('evidence_not_found',{e['code'] for e in validate(c,{'text':'drug'})['errors']})
  c['factors'][0]['e']='invented'
  self.assertIn('evidence_not_found',{e['code'] for e in validate(c,{'text':'drug'})['errors']})
 def test_complete_levels_and_allocation_unit_role(self):
  c={'v':'stage1.0.1','factors':[{'name':'drug','e':'drug','role':'applied','levels_complete':True,'assigned_to':{'name':'cells'}}],
     'units':[{'name':'cells','e':'cells','role':'observation'}]}
  r=validate(c,{'text':'drug cells'});self.assertEqual({e['code'] for e in r['errors']},{'levels_complete_without_levels','allocation_unit_role'})
 def test_schema_and_frozen_manifest(self):
  self.assertEqual(SCHEMA,read(ROOT/'schema.stage1.0.1.json'))
  from measure_tokens import verify_inputs
  self.assertEqual(verify_inputs(),read(ROOT/'INPUTS.stage1.0.1.json')['sha256'])
 def test_unlinked_plural_suggestion_never_autolinks(self):
  c={'v':'stage1.0.1','factors':[{'name':'diet','e':'diet','role':'applied','assigned_to':{'name':'cage'}}],
     'units':[{'name':'cages','e':'cages','role':'experimental'}]}
  r=validate(c,{'text':'diet in cages'});self.assertFalse(r['canonical_pass'])
  e=next(x for x in r['errors'] if x['code']=='unlinked_name')
  self.assertEqual(e['target'],'cage');self.assertEqual(e['closest_declared_names'],['cages'])
  self.assertIsNone(r['expanded']['factors'][0]['assigned_to']['id'])
 def test_each_unlinked_target_reported_separately(self):
  c={'v':'stage1.0.1','factors':[{'name':'diet','e':'diet','role':'applied','assigned_to':{'name':'cage'}},
    {'name':'batch','e':'batch','role':'blocking','observed_on':{'name':'plot'}}],
    'units':[{'name':'cages','e':'cages','role':'experimental'},{'name':'plots','e':'plots','role':'observation'}]}
  r=validate(c,{'text':'diet batch cages plots'});self.assertEqual([e['target'] for e in r['errors'] if e['code']=='unlinked_name'],['cage','plot'])
 def test_ambiguous_name_and_unit_cycle_are_errors(self):
  c={'v':'stage1.0.1','units':[{'name':'wells','e':'wells','role':'experimental','inside':{'name':'wells'}},
      {'name':'wells','e':'wells','role':'observation'}]}
  r=validate(c,{'text':'wells'});self.assertTrue({'duplicate_entity_name','unlinked_name'}<={e['code'] for e in r['errors']})
  c={'v':'stage1.0.1','units':[{'name':'a','e':'a','role':'experimental','inside':{'name':'b'}},
      {'name':'b','e':'b','role':'observation','inside':{'name':'a'}}]}
  r=validate(c,{'text':'a and b'});self.assertIn('unit_cycle',{e['code'] for e in r['errors']})
 def test_numbers_supported_only_by_own_quote(self):
  c={'v':'stage1.0.1','units':[{'name':'plots','e':'plots','role':'experimental'}],
     'counts':[{'amount':7,'e':'three plots','what':'plots'}]}
  r=validate(c,{'text':'three plots'});self.assertIn('number_not_supported',{e['code'] for e in r['errors']})
  c['counts'][0]['amount']=3;self.assertTrue(validate(c,{'text':'three plots'})['canonical_pass'])
  c['counts'][0].update(amount=90,e='90% plots')
  self.assertIn('number_not_supported',{e['code'] for e in validate(c,{'text':'90% plots'})['errors']})
 def test_genuine_ambiguity_is_retained_and_blocks_pass(self):
  c={'v':'stage1.0.1','ambiguity':{'question':'Is nitrogen applied or only measured?','e':'nitrogen response'}}
  r=validate(c,{'text':'nitrogen response'});self.assertTrue(r['valid']);self.assertFalse(r['canonical_pass'])
  self.assertIn('ambiguity_unresolved',{x['code'] for x in r['review']})
 def test_missing_question_has_no_path(self):
  c={'v':'stage1.0.1','missing':[{'question':'How many plots?'}]}
  r=validate(c,{'text':'A field study'});self.assertTrue(r['canonical_pass'])
  self.assertEqual(r['expanded']['missing'][0]['status'],'interpreted')
  c['missing'][0]['path']='/units/0';self.assertFalse(validate(c,{'text':'A field study'})['valid'])
 def test_six_new_dev_rows_and_source_hash(self):
  d=selection();self.assertEqual(len(d['questions']),6)
  self.assertTrue(verify_source(ROOT.parents[1])['verified'])
  old=[]
  for p in ('pilot_prep3/dev_questions.v0.1.3.prep3.json','pilot_prep4/dev_questions.v0.1.4.prep4.json'):
   old+=read(ROOT.parent/p)['questions']
  self.assertFalse({q['paper'] for q in d['questions']}&{q['paper'] for q in old})
 def test_decoder_projection_and_raw_scoring(self):
  ds=decoder_schema();self.assertTrue(Draft202012Validator.check_schema(ds) is None)
  for _,c,s in fixtures():
   txt=json.dumps(ordered(c,ds),separators=(',',':'))
   self.assertTrue(Draft202012Validator(ds).is_valid(json.loads(txt)))
   self.assertTrue(evaluate(txt,s,'stop',Tokenizer())['canonical_pass'])
  self.assertFalse(evaluate('{"v":"stage1.0.1","v":"stage1.0.1"}',{'text':'x'},'stop',Tokenizer())['raw_json_valid'])
 def test_four_of_six_validation_and_semantics_are_separate(self):
  ids=[q['id'] for q in selection()['questions']]
  rows=[{'id':q,'canonical_pass':i<4,'minified_tokens':500} for i,q in enumerate(ids)]
  summary=summarize(rows);self.assertTrue(summary['canonical_bar_met']);self.assertTrue(summary['size_gate_passed'])
  run={'version':'stage1_0.1','job_id':'x','answers':rows,'summary':summary}
  decisions={'version':'stage1_0.1','job_id':'x','reviewer':'Nirwan Tandukar','answers':[
     {'id':q,'decision':'accepted' if i>=2 else 'rejected','reason':'checked'} for i,q in enumerate(ids)]}
  r=review_summary(run,decisions);self.assertTrue(r['both_bars_met']);self.assertEqual(len(r['intersection']),2);self.assertFalse(r['pilot_authorized'])
  rows[0]['canonical_pass']=False;self.assertFalse(summarize(rows)['canonical_bar_met'])
  for x in decisions['answers']:
   if x['id'] in ids[2:4]:x['decision']='rejected'
  r=review_summary(run,decisions);self.assertTrue(r['stop_prompt_tuning']);self.assertEqual(r['next_fallback'],'larger_teacher')
if __name__=='__main__':unittest.main()
