"""Contract 0.2: counts, unnamed levels, frozen selection and gates."""
import copy,hashlib,json,sys,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from jsonschema import Draft202012Validator
from contract import SCHEMA
from stage1_validate import validate
from measure_tokens import fixtures,selection,verify_source,verify_inputs,read
from dry_run import decoder_schema,ordered,evaluate,summarize,TEACHER,REVISION
from review import summarize as review_summary
class Tokenizer:
 def encode(self,text,**kwargs):return [0]*100
class Stage102Tests(unittest.TestCase):
 def test_schema_and_examples(self):
  self.assertEqual(SCHEMA,read(HERE/'schema.stage1.0.2.json'))
  self.assertEqual(len(fixtures()),6)
  for name,c,s in fixtures():
   with self.subTest(name=name):
    report=validate(c,s)
    self.assertTrue(report['valid'])
    self.assertFalse(report['training_eligible'])
    self.assertEqual(report,read(HERE/'examples'/f'{name}.expanded.json'))
    self.assertTrue(Draft202012Validator(decoder_schema()).is_valid(ordered(c,decoder_schema())))
    raw=json.dumps(ordered(c,decoder_schema()),separators=(',',':'))
    self.assertTrue(evaluate(raw,s,'stop',Tokenizer())['schema_valid'])
 def test_unnamed_level_count_is_complete_reading(self):
  d={'v':'stage1.0.2','factors':[{'name':'genotypes','e':'genotypes','role':'grouping',
      'n_levels':{'amount':39,'e':'39 genotypes'},'levels_complete':True}]}
  r=validate(d,{'text':'39 genotypes'});self.assertTrue(r['valid']);self.assertTrue(r['canonical_pass'])
  self.assertEqual(r['expanded']['factors'][0]['n_levels']['amount'],39)
  self.assertFalse(r['expanded']['factors'][0]['level_names_complete'])
  self.assertNotIn('level_names_missing',{x['code'] for x in r['review']})
  self.assertEqual(r['pending_items_by_type'],{})
  d['factors'][0]['n_levels']['amount']=40
  self.assertIn('number_not_supported',{x['code'] for x in validate(d,{'text':'39 genotypes'})['errors']})
  d['factors'][0]['n_levels']['amount']=39;d['factors'][0]['n_levels']['e']='genotypes'
  self.assertIn('number_not_supported',{x['code'] for x in validate(d,{'text':'39 genotypes'})['errors']})
 def test_partly_named_levels_stay_pending(self):
  d={'v':'stage1.0.2','factors':[{'name':'genotypes','e':'genotypes','role':'grouping',
      'levels':[{'name':'A','e':'A'}],
      'n_levels':{'amount':3,'e':'3 genotypes'},'levels_complete':True}]}
  r=validate(d,{'text':'3 genotypes including A'})
  self.assertTrue(r['valid']);self.assertFalse(r['canonical_pass'])
  self.assertEqual(r['pending_items_by_type'],{'level_names_missing':1})
 def test_named_levels_and_count_agree(self):
  d={'v':'stage1.0.2','factors':[{'name':'diet','e':'diet','role':'applied',
      'levels':[{'name':'A','e':'A'},{'name':'B','e':'B'}],
      'n_levels':{'amount':2,'e':'two diets'},'levels_complete':True}]}
  r=validate(d,{'text':'two diets: diet A and B'});self.assertTrue(r['canonical_pass'])
  self.assertTrue(r['expanded']['factors'][0]['level_names_complete'])
  d['factors'][0]['n_levels']['amount']=1
  self.assertIn('level_count_below_named_levels',{x['code'] for x in validate(d,{'text':'two diets: diet A and B'})['errors']})
  d['factors'][0].pop('n_levels');d['factors'][0]['levels']=[]
  self.assertIn('levels_complete_without_levels',{x['code'] for x in validate(d,{'text':'diet'})['errors']})
 def test_literal_count_names_review_and_exact_evidence(self):
  d={'v':'stage1.0.2','units':[{'name':'pots','e':'pots','role':'experimental'}],
    'counts':[{'amount':5,'e':'5 plants per pot','what':'plants','per':'pot'}]}
  r=validate(d,{'text':'5 plants per pot; pots randomised'});self.assertTrue(r['valid']);self.assertFalse(r['canonical_pass'])
  self.assertEqual({x['target'] for x in r['review'] if x['code']=='count_name_unresolved'},{'plants','pot'})
  self.assertEqual(r['pending_items_by_type'],{'count_name_unresolved':2})
  self.assertIsNone(r['expanded']['counts'][0]['per']['id'])
  d['counts'][0]['per']='pots'
  r=validate(d,{'text':'5 plants per pot; pots randomised'});self.assertTrue(r['valid'])
  self.assertEqual({x['target'] for x in r['review'] if x['code']=='count_name_unresolved'},{'plants'})
  d['counts'][0]['what']='invented'
  self.assertIn('evidence_not_found',{x['code'] for x in validate(d,{'text':'5 plants per pot; pots randomised'})['errors']})
  d['counts'][0]['what']='plants';d['counts'][0]['what_e']='plants'
  self.assertFalse(Draft202012Validator(SCHEMA).is_valid(d))
 def test_unknown_zero_and_relationships_still_hard(self):
  d={'v':'stage1.0.2','units':[{'name':'piglets','e':'piglets','role':'experimental'}],
      'factors':[{'name':'weaning','e':'weaning','role':'applied','observed_on':{'name':'piglets'}}],
      'counts':[{'amount':0,'e':'how many piglets?','what':'piglets'}]}
  r=validate(d,{'text':'weaning of piglets: how many piglets?'})
  self.assertEqual({e['code'] for e in r['errors']},{'relationship_role','number_not_supported'})
  d['factors'][0].pop('observed_on');d['factors'][0]['assigned_to']={'name':'piglet'}
  self.assertIn('unlinked_name',{e['code'] for e in validate(d,{'text':'weaning of piglets: how many piglets?'})['errors']})
 def test_selection_is_fresh_and_pinned(self):
  d=selection();self.assertEqual(len(d['questions']),6)
  self.assertEqual([q['id'] for q in d['questions']],['pq_0260','pq_1251','pq_1446','pq_1532','pq_0318','pq_0261'])
  self.assertTrue(verify_source(ROOT)['verified'])
  old=set()
  for p in (ROOT/'reading').rglob('dev_questions*.json'):
   if p.resolve()==(HERE/'dev_questions.stage1.0.2.json').resolve():continue
   old.update(q['id'] for q in json.loads(p.read_text()).get('questions',[]))
  self.assertFalse(old&{q['id'] for q in d['questions']})
  salt=d['selection_salt']
  rows=[json.loads(line) for line in (ROOT/d['source_path']).read_text().splitlines()]
  rank=sorted((hashlib.sha256((salt+r['id']).encode()).hexdigest(),r) for r in rows if r['id'] not in old)
  ids=[];papers=set()
  for _,r in rank:
   if r['paper'] in papers:continue
   papers.add(r['paper']);ids.append(r['id'])
   if len(ids)==6:break
  self.assertEqual(ids,[q['id'] for q in d['questions']])
 def test_saved_audit_is_affected_records_not_rescore(self):
  a=read(HERE/'AUDIT_2226170.json')
  self.assertEqual((a['hard_error_total'],a['count_name_link_errors'],a['count_name_link_affected_records'],a['unnamed_level_count_errors'],a['unnamed_level_count_affected_records'],a['either_change_affected_records']),(12,6,4,2,2,5))
  self.assertIsNone(a['rescored_passes'])
  for row in a['records']:
   p=ROOT/'reading_runs/reading_stage1_teacher72_v0.1_2226170'/f"{row['id']}_result_stage1_teacher72_v0.1_2226170.json"
   self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),row['result_sha256'])
 def test_frozen_inputs_and_review_bars(self):
  self.assertEqual(verify_inputs(),read(HERE/'INPUTS.stage1.0.2.json')['sha256'])
  self.assertEqual((TEACHER,REVISION),('Qwen/Qwen2.5-72B-Instruct-AWQ','698703eae6604af048a3d2f509995dc302088217'))
  ids=[q['id'] for q in selection()['questions']]
  rows=[{'id':x,'hard_error_free':i<4,'fully_resolved':False,'canonical_pass':False,
         'pending_items_by_type':{'count_name_unresolved':1} if i<4 else {},
         'validation':{'review':[{'code':'count_name_unresolved'}]} if i<4 else {},
         'minified_tokens':500} for i,x in enumerate(ids)]
  summary=summarize(rows);self.assertTrue(summary['hard_error_free_bar_met']);self.assertTrue(summary['size_gate_passed'])
  self.assertEqual(summary['hard_error_free_count'],4)
  self.assertEqual(summary['pending_items_by_type'],{'count_name_unresolved':4})
  self.assertEqual(summary['fully_resolved_count'],0)
  run={'version':'stage1_0.2','job_id':'x','answers':rows,'summary':summary}
  decisions={'version':'stage1_0.2','job_id':'x','reviewer':'Nirwan Tandukar','answers':[{'id':x,'decision':'accepted' if i>=2 else 'rejected','reason':'checked'} for i,x in enumerate(ids)]}
  reviewed=review_summary(run,decisions);self.assertTrue(reviewed['both_bars_met']);self.assertEqual(len(reviewed['intersection']),2);self.assertFalse(reviewed['pilot_authorized'])
  self.assertEqual(reviewed['fully_resolved_count'],0)
 def test_pending_does_not_erase_hard_error_free(self):
  d={'v':'stage1.0.2','units':[{'name':'pots','e':'pots','role':'experimental'}],
    'counts':[{'amount':5,'e':'5 plants per pot','what':'plants','per':'pot'}]}
  source={'text':'5 plants per pot; pots randomised'}
  out=evaluate(json.dumps(ordered(d,decoder_schema()),separators=(',',':')),source,'stop',Tokenizer())
  self.assertTrue(out['hard_error_free']);self.assertFalse(out['fully_resolved'])
  self.assertEqual(out['pending_items_by_type'],{'count_name_unresolved':2})
if __name__=='__main__':unittest.main()
