"""Pinned teacher comparison and human review; no GPU or model download."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import compare_72 as c
import review_72 as review
BASELINE=ROOT.parents[1]/'reading_runs/reading_stage1_0.1_2200530'
class CompareTests(unittest.TestCase):
 def test_pinned_teacher_and_awq_settings(self):
  self.assertEqual(c.REVISION,'698703eae6604af048a3d2f509995dc302088217')
  self.assertEqual(c.TEACHER,'Qwen/Qwen2.5-72B-Instruct-AWQ')
  k=c.engine_settings('/cached/pinned/snapshot')
  self.assertEqual((k['dtype'],k['quantization'],k['tensor_parallel_size']),('float16','awq',1))
  self.assertEqual((k['max_model_len'],k['max_num_seqs'],k['seed']),(8192,2,1265))
  self.assertEqual(k['structured_outputs_config'],{'backend':'xgrammar','disable_any_whitespace':False})
 def test_baseline_exact_six_and_same_frozen_contract(self):
  b=c.load_baseline(BASELINE)
  self.assertEqual([r['id'] for r in b['rows']],list(c.IDS))
  self.assertEqual(b['summary']['canonical_passes'],0)
  self.assertEqual(sum(map(lambda r:len(c.error_codes(r)),b['rows'])),12)
  self.assertEqual(b['input_hashes'],c.mt.verify_inputs())
 def test_baseline_mutation_blocks_comparison(self):
  b=c.load_baseline(BASELINE)
  rows=copy.deepcopy(b['rows']);rows[0]['prompt']+=' changed'
  with self.assertRaises(ValueError):c.side_by_side(b,rows[:-1])
  with tempfile.TemporaryDirectory() as d:
   directory=Path(d)
   for f in BASELINE.glob('*.json'):
    if f.name.startswith(('dryrun_','enforcement_','tokens_','pq_')): (directory/f.name).write_bytes(f.read_bytes())
   for f in BASELINE.glob('pq_*_raw_*.txt'):(directory/f.name).write_bytes(f.read_bytes())
   path=directory/f'tokens_stage1_0.1_{c.BASELINE_JOB}.json';token=json.loads(path.read_text());token['input_hashes']['contract.py']='forged';path.write_text(json.dumps(token))
   with self.assertRaisesRegex(ValueError,'hashes differ'):c.load_baseline(directory)
 def test_side_by_side_preserves_old_scores_and_flags_human_pending(self):
  b=c.load_baseline(BASELINE);new=copy.deepcopy(b['rows']);new[0]['canonical_pass']=True
  report=c.side_by_side(b,new)
  self.assertEqual(report['qwen32_canonical'],0);self.assertEqual(report['qwen72_canonical'],1)
  self.assertEqual(report['rows'][0]['qwen32']['canonical_pass'],False)
  self.assertEqual(report['qwen32_human_semantics'],'pending')
  self.assertFalse(report['pilot_authorized'])
 def test_human_bar_requires_all_six_and_fresh_confirmation(self):
  b=c.load_baseline(BASELINE);rows=copy.deepcopy(b['rows'])
  for i,row in enumerate(rows):row['canonical_pass']=i<4
  comparison=c.side_by_side(b,rows)
  run={'version':c.VERSION,'job_id':'fake','answers':rows,'summary':{'size_gate_passed':True}}
  decisions={'version':c.VERSION,'job_id':'fake','reviewer':'Nirwan Tandukar','answers':[
   {'id':identifier,'decision':'accepted' if i>=2 else 'rejected','reason':'reviewed'} for i,identifier in enumerate(c.IDS)]}
  r=review.summarize(run,decisions,comparison)
  self.assertTrue(r['both_bars_met']);self.assertEqual(len(r['qwen72_intersection']),2)
  self.assertTrue(r['fresh_dev_confirmation_required']);self.assertFalse(r['pilot_authorized'])
  decisions['answers'][0]['decision']='pending';self.assertFalse(review.summarize(run,decisions,comparison)['both_bars_met'])
 def test_exclusive_artifact_naming(self):
  with tempfile.TemporaryDirectory() as d:
   p=c.artifact(d,'smoke','123');c.write(p,{'ok':True})
   with self.assertRaises(FileExistsError):c.write(p,{'ok':False})
if __name__=='__main__':unittest.main()
