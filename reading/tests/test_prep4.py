"""Prep4 boundaries, pinned decoder/selection, one-pass scoring and human stop bar."""
import copy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from jsonschema import Draft202012Validator
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pilot_prep4'))
import support_prep4 as support
import dry_run_prep4 as dry
import review_prep4 as review
import decoder_profile_v014 as decoder
import schema_probes_prep4 as probes
from evidence_v014 import candidate_spans


class Tokenizer:
    """Only a test double; never used for real token claims."""
    def encode(self, text, **kwargs): return [0] * 100
    def apply_chat_template(self, messages, **kwargs): return json.dumps(messages)


class LLM:
    def __init__(self, fail_at=None): self.calls = []; self.fail_at = fail_at
    def generate(self, prompts, params, use_tqdm):
        self.calls.append(prompts)
        if len(self.calls) == self.fail_at: raise RuntimeError('stop, no retry')
        c = SimpleNamespace(text='{"v":"0.1.4","r":[{"id":"r1","study":{}}]}', token_ids=[1], stop_reason=None, finish_reason='stop')
        return [SimpleNamespace(outputs=[c], prompt_token_ids=[1])]


class Prep4Tests(unittest.TestCase):
    def test_written_boundary_table_on_both_sides(self):
        yes = [('25°C', '25'), ('25 °C', '25'), ('25 C', '25'), ('day-14', '14'),
               ('14-day', '14'), ('5-fold', '5'), ('(14)', '14'), ('day 14', '14'),
               ('14 days', '14'), ('on day -14', '-14'), ('at +25°C', '+25°C'),
               ('1-2 weeks', '1-2 weeks'), ('10%loss', '10%')]
        no = [('10% loss', '10'), ('10 % loss', '10'), ('10%loss', '10'), ('10 percent loss', '10'),
              ('25C', '25'), ('C25', '25'), ('B73', '73'), ('1-2 weeks', '1'), ('1-2 weeks', '2'),
              ('1–2 weeks', '2'), ('1/2', '1'), ('1:2', '2'), ('day-14', '-14'), ('day+14', '+14'),
              ('on day -14', '14'), ('at +25°C', '25'), ('3e-2', '2'), ('6.25', '25'), ('1,000', '000')]
        for text, quote in yes:
            with self.subTest(text=text, quote=quote): self.assertEqual(len(candidate_spans(text, quote)), 1)
        for text, quote in no:
            with self.subTest(text=text, quote=quote): self.assertEqual(candidate_spans(text, quote), [])

    def test_projection_only_changes_version_and_metadata_from_r2(self):
        d, policy = decoder.derive(support.read_json(support.SCHEMA))
        self.assertEqual(d, support.read_json(support.DECODER))
        old = support.read_json(ROOT / 'schemas/study_reading.decoder.v0.1.3.xgrammar-r2.schema.json')
        old.update({k:d[k] for k in ('$id', 'title')})
        old['properties']['v']['const'] = '0.1.4'
        self.assertEqual(d, old)
        self.assertEqual(len(policy['equivalent_unions']), 23)
        self.assertEqual(len(policy['deferred_constraints']), 1)
        self.assertEqual(len(policy['decoder_narrowings']), 1)
        self.assertEqual(policy['schema_version'], '0.1.4')

    def test_all_622_probe_expectations_and_order(self):
        rows = probes.build_probes(support.read_json(support.DECODER))
        self.assertEqual(len(rows), 622)
        self.assertEqual(sum(r['classification'] == 'documented_decoder_narrowing' for r in rows), 7)
        for p in rows:
            self.assertEqual(Draft202012Validator(p['schema']).is_valid(json.loads(p['text'])), p['expected'])
        fixture = next(p for p in rows if p['name'] == 'fixture/ambiguous_nitrogen')
        keys = list(json.loads(fixture['text'])['a'][0])
        self.assertEqual(keys, ['evidence', 'alternatives', 'question'])

    def test_five_new_compacts_are_decoder_shape_valid_not_all_canonical_passes(self):
        fs = support.new_fixtures()
        self.assertEqual(len(fs), 5)
        self.assertTrue(all(Draft202012Validator(support.read_json(support.DECODER)).is_valid(f['compact']) for f in fs))
        self.assertEqual(sum(f['canonical_pass'] for f in fs), 3)

    def test_fresh_selection_and_no_other_questions_in_context(self):
        rows = support.questions(); old = support.prep3.questions()
        self.assertEqual(len(rows), 6)
        self.assertEqual(len({q['paper'] for q in rows}), 6)
        self.assertFalse({q['id'] for q in rows} & {q['id'] for q in old})
        self.assertFalse({q['paper'] for q in rows} & {q['paper'] for q in old})
        self.assertTrue(all(q['split'] == 'dev' for q in rows))
        msgs = support.messages(rows[0]['prompt'], shots=True)
        self.assertEqual(len(msgs), 8)
        self.assertEqual(msgs[-1]['content'], rows[0]['prompt'])
        for q in rows[1:] + old: self.assertNotIn(q['prompt'], '\n'.join(m['content'] for m in msgs))
        for f in support.teaching_examples(): self.assertNotIn(f['source']['text'], {q['prompt'] for q in rows})

    def test_changed_selection_is_rejected(self):
        original = support.read_json(support.SELECTION)
        reader = support.read_json
        for mutation in ('id', 'paper', 'text', 'split', 'source', 'exclusions'):
            doc = copy.deepcopy(original)
            if mutation == 'id': doc['questions'][0]['id'] = 'pq_0066'
            if mutation == 'paper': doc['questions'][0]['paper'] = 'paper_0066'
            if mutation == 'text': doc['questions'][0]['prompt'] += ' changed'
            if mutation == 'split': doc['questions'][0]['split'] = 'invalid'
            if mutation == 'source': doc['source_path'] = 'unapproved'
            if mutation == 'exclusions': doc['excluded_prior'] = []
            with self.subTest(mutation=mutation), patch.object(support, 'read_json', side_effect=lambda p:doc if p == support.SELECTION else reader(p)):
                with self.assertRaises(ValueError): support.questions()

    def test_manifest_pins_inputs_and_prior_contracts(self):
        hashes = support.input_hashes()
        for p in (support.PROMPT, support.DECODER, support.PROFILE, support.SELECTION):
            self.assertEqual(hashes[str(p.relative_to(ROOT))], support.sha(p))

    def test_actual_pipeline_collects_all_errors(self):
        f = next(f for f in support.new_fixtures() if f['name'] == 'multiple_errors')
        r = dry.evaluate_answer(support.dumps(f['compact']), f['source'], 'stop', Tokenizer())
        self.assertTrue(r['compact_schema_valid']); self.assertFalse(r['canonical_pass'])
        self.assertTrue({'evidence_not_found', 'number_not_supported', 'reference', 'missing_not_empty', 'missing_pointer'} <= {e['code'] for e in r['validation']['errors']})

    def test_unresolved_valid_record_does_not_count_as_canonical_pass(self):
        f = next(f for f in support.new_fixtures() if f['name'] == 'unresolved_number')
        r = dry.evaluate_answer(support.dumps(f['compact']), f['source'], 'stop', Tokenizer())
        self.assertTrue(r['mechanically_valid']); self.assertFalse(r['canonical_pass']); self.assertFalse(r['technical_pass'])
        self.assertIsNone(r['full']['readings'][0]['study']['counts'][0]['amount']['value'])
        self.assertFalse(r['validation']['training_eligible'])

    def test_truncated_answer_cannot_count_even_if_json_and_canonical_valid(self):
        f = support.teaching_examples()[2]
        r = dry.evaluate_answer(support.dumps(f['compact']), f['source'], 'length', Tokenizer())
        self.assertTrue(r['validation']['canonical_pass']); self.assertFalse(r['canonical_pass'])

    def test_duplicate_alternatives_rejected_by_actual_pipeline(self):
        checks = dry.post_generation_checks(Tokenizer())
        self.assertEqual(len(checks), 2)
        self.assertTrue(all(c['post_generation_rejected'] for c in checks))

    def test_no_json_repair_duplicate_keys_or_nonfinite(self):
        for text in ('```json\n{}\n```', '{"v":"0.1.4","v":"0.1.4","r":[]}', '{"v":NaN}'):
            r = dry.evaluate_answer(text, {'id':'q','text':'study'}, 'stop', Tokenizer())
            self.assertFalse(r['raw_json_valid']); self.assertFalse(r['technical_pass'])

    def test_minified_size_not_raw_indentation_controls_gate(self):
        f = support.teaching_examples()[2]; text = json.dumps(f['compact'], indent=4)
        with patch.object(dry, 'count', side_effect=lambda tok,s:1200 if s == text else 500):
            r = dry.evaluate_answer(text, f['source'], 'stop', None)
        self.assertEqual(r['r3_raw_output_tokens'],1200); self.assertEqual(r['r3_minified_output_tokens'],500)
        self.assertTrue(r['compact_size_pass']); self.assertTrue(r['technical_pass'])

    def scores(self, valid=4):
        return [{'id':i,'canonical_pass':n<valid,'finish_reason':'stop','r3_minified_output_tokens':500,
                 'technical_pass':n<valid} for n,i in enumerate(support.EXPECTED['main'])]

    def test_four_of_six_bar_size_gate_and_fixed_partial_denominator(self):
        rows = self.scores()
        r=dry.summarize_groups(rows)['main'];self.assertTrue(r['canonical_bar_met']);self.assertTrue(r['technical_pass'])
        r=dry.summarize_groups(self.scores(3))['main'];self.assertFalse(r['canonical_bar_met'])
        r=dry.summarize_groups(rows[:4])['main'];self.assertEqual(r['expected'],6);self.assertFalse(r['canonical_bar_met'])
        rows[0]['r3_minified_output_tokens']=701
        r=dry.summarize_groups(rows)['main'];self.assertTrue(r['canonical_bar_met']);self.assertFalse(r['technical_pass'])
        for bad in (rows+[rows[0]],rows+[{'id':'unknown'}]):
            with self.assertRaises(ValueError):dry.summarize_groups(bad)

    def test_six_calls_and_no_semantic_approval_generated(self):
        llm=LLM();report={}; inputs=[{'id':q['id'],'messages':support.messages(q['prompt'],True)} for q in support.questions()]
        with tempfile.TemporaryDirectory() as d:
            dry.generate_answers(llm,Tokenizer(),None,inputs,Path(d),'testjob',Tokenizer(),report)
            self.assertEqual(len(list(Path(d).glob('*_raw_v0.1.4_prep4_testjob.txt'))),6)
            with self.assertRaises(FileExistsError):support.write_json(support.artifact(d,support.EXPECTED['main'][0]+'_result','testjob'),{})
        self.assertEqual(len(llm.calls),6);self.assertEqual(report['human_review']['status'],'pending')
        self.assertIsNone(report['semantic_bar_met'])

    def test_generation_error_stops_without_retry_or_replacement(self):
        llm=LLM(fail_at=3);report={};inputs=[{'id':q['id'],'messages':[]} for q in support.questions()]
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(RuntimeError,'no retry'):
                dry.generate_answers(llm,Tokenizer(),None,inputs,Path(d),'failedjob',Tokenizer(),report)
            self.assertEqual(len(list(Path(d).glob('*_result_*.json'))),3)
        self.assertEqual(len(llm.calls),3);self.assertEqual(report['groups']['main']['expected'],6)
        self.assertEqual(report['groups']['main']['attempted'],3)

    def human(self, accepted):
        return {'schema_version':'0.1.4','preparation_version':'prep4','run_id':'job','reviewer':'Nirwan Tandukar',
                'answers':[{'id':i,'decision':'accepted' if n in accepted else 'rejected','reason':'Human decision recorded for test'}
                           for n,i in enumerate(support.EXPECTED['main'])]}

    def report(self, valid=4):
        return {'schema_version':'0.1.4','preparation_version':'prep4','run_id':'job','answers':self.scores(valid)}

    def test_two_bars_separate_from_intersection_and_never_authorize_pilot(self):
        r=review.summarize(self.report(),self.human({2,3,4,5}))
        self.assertTrue(r['both_bars_met']);self.assertEqual(r['intersection_count'],2)
        self.assertFalse(r['pilot_authorized']);self.assertFalse(r['training_eligible']);self.assertFalse(r['stop_prompt_tuning'])

    def test_either_threshold_miss_stops_prompt_tuning(self):
        for valid,accepted in ((3,set(range(6))),(6,{0,1,2})):
            r=review.summarize(self.report(valid),self.human(accepted))
            self.assertTrue(r['stop_prompt_tuning']);self.assertFalse(r['both_bars_met'])
            self.assertEqual(r['first_fallback'],'reduced_first_stage_reading')

    def test_pending_review_never_passes_and_missing_answer_cannot_be_accepted(self):
        h=self.human(set(range(6)));h['answers'][0]['decision']='pending'
        self.assertFalse(review.summarize(self.report(),h)['both_bars_met'])
        r=self.report();r['answers']=r['answers'][:-1]
        with self.assertRaises(ValueError):review.summarize(r,self.human(set(range(6))))
        h=self.human(set());h['answers'][0]['reason']=''
        with self.assertRaises(ValueError):review.summarize(self.report(),h)
        h=self.human(set());h['run_id']='other'
        with self.assertRaises(ValueError):review.summarize(self.report(),h)


if __name__ == '__main__': unittest.main()
