"""Prep3 isolation, fixed dev denominators, strict scoring and one-pass generation."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pilot_prep3'))
import support_prep3 as support
import dry_run_prep3 as dry
import measure_tokens_prep3 as measurement
from codec import compact, expand
from validate import validate


class TinyTokenizer:
    """Test double; its byte counts are never reported as real tokenizer measurements."""
    def apply_chat_template(self, messages, **kwargs):
        return json.dumps(messages)


class FakeLLM:
    def __init__(self, fail_at=None):
        self.calls = []
        self.fail_at = fail_at
    def generate(self, prompts, params, use_tqdm):
        self.calls.append(prompts)
        if len(self.calls) == self.fail_at:
            raise RuntimeError('GPU failure, no retry')
        completion = SimpleNamespace(text='{"v":"0.1.3","r":[{"id":"r1","study":{}}]}',
                                     token_ids=[1], stop_reason=None, finish_reason='stop')
        return [SimpleNamespace(outputs=[completion], prompt_token_ids=[1])]


class Prep3Tests(unittest.TestCase):
    def test_six_pinned_dev_cases_are_partitioned_and_hashed(self):
        rows = support.questions()
        self.assertEqual(len(rows), 6)
        self.assertEqual([r['evaluation_group'] for r in rows], ['main'] * 4 + ['regression'] * 2)
        self.assertEqual(len({r['paper'] for r in rows}), 6)
        self.assertTrue(all(r['split'] == 'dev' and support.digest(r['prompt']) == r['prompt_sha256'] for r in rows))

    def test_selection_changes_do_not_silently_expand_scope(self):
        original = support.read_json(support.SELECTION)
        for mutation in ('extra', 'role', 'text', 'source', 'split', 'duplicate'):
            doc = copy.deepcopy(original)
            if mutation == 'extra': doc['questions'].append(doc['questions'][0])
            if mutation == 'role': doc['questions'][0]['evaluation_group'] = 'regression'
            if mutation == 'text': doc['questions'][0]['prompt'] += ' changed'
            if mutation == 'source': doc['source_path'] = 'unapproved.jsonl'
            if mutation == 'split': doc['questions'][0]['split'] = 'unapproved'
            if mutation == 'duplicate': doc['questions'][1] = doc['questions'][0]
            with self.subTest(mutation=mutation), patch.object(support, 'read_json', return_value=doc):
                with self.assertRaises(ValueError): support.questions()

    def test_examples_expand_exactly_and_do_not_use_evaluation_questions(self):
        texts = {q['prompt'] for q in support.questions()}
        for f in support.teaching_examples():
            self.assertNotIn(f['source']['text'], texts)
            self.assertEqual(expand(f['compact'], f['source']), f['full'])
            self.assertEqual(compact(f['full']), f['compact'])
            self.assertTrue(validate(f['full'])['valid'])
        tank, material = support.teaching_examples()
        t = tank['full']['readings'][0]['study']
        self.assertEqual(t['request']['value'], 'sample_size')
        self.assertEqual(t['factors'][0]['applied_to']['value'], 'tanks')
        self.assertTrue(t['missing'])
        m = material['full']['readings'][0]['study']
        self.assertEqual(m['factors'][0]['role']['value'], 'grouping')
        self.assertFalse(m['factors'][0]['levels_complete']['value'])
        self.assertTrue(all(c['scope']['status'] == 'not_stated' and not c['per'] for c in m['counts']))

    def test_teacher_context_contains_only_examples_and_current_question(self):
        q = support.questions()[0]
        msgs = support.messages(q['prompt'], shots=True)
        self.assertEqual([m['role'] for m in msgs], ['system', 'user', 'assistant', 'user', 'assistant', 'user'])
        self.assertEqual(msgs[-1]['content'], q['prompt'])
        self.assertEqual([msgs[1]['content'], msgs[3]['content']], [f['source']['text'] for f in support.teaching_examples()])
        for other in support.questions()[1:]:
            self.assertNotIn(other['prompt'], '\n'.join(m['content'] for m in msgs))

    def test_frozen_contracts_and_new_manifest_match(self):
        hashes = support.input_hashes()
        self.assertEqual(hashes[str(support.PROMPT.relative_to(ROOT))], support.sha(support.PROMPT))
        self.assertEqual(hashes[str(support.SELECTION.relative_to(ROOT))], support.sha(support.SELECTION))
        manifest = support.read_json(support.MANIFEST)
        for name, expected in manifest['sha256'].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), expected)

    def test_raw_whitespace_is_preserved_and_only_compact_size_is_gated(self):
        f = support.teaching_examples()[0]
        raw = json.dumps(f['compact'], indent=4)
        fake_count = lambda tok, text: 1200 if text == raw else 500
        with patch.object(dry, 'count', side_effect=fake_count):
            result = dry.evaluate_answer(raw, f['source'], 'stop', None)
        self.assertTrue(result['technical_pass'])
        self.assertEqual(result['r3_raw_output_tokens'], 1200)
        self.assertEqual(result['r3_minified_output_tokens'], 500)
        self.assertEqual(result['human_review']['status'], 'pending')
        self.assertIn('\n', raw)

    def test_compact_oversize_and_truncation_still_fail(self):
        f = support.teaching_examples()[0]
        for size, finish in ((701, 'stop'), (500, 'length')):
            with patch.object(dry, 'count', return_value=size):
                result = dry.evaluate_answer(support.dumps(f['compact']), f['source'], finish, None)
            self.assertFalse(result['technical_pass'])
            self.assertTrue(result['full_valid'])

    def test_false_evidence_and_repeated_quotes_fail_without_repair(self):
        f = support.teaching_examples()[0]
        for evidence in ('not in the source', 'treatment'):
            c = copy.deepcopy(f['compact'])
            c['r'][0]['study']['factors'][0]['name']['e'] = evidence
            with patch.object(dry, 'count', return_value=100):
                result = dry.evaluate_answer(support.dumps(c), f['source'], 'stop', None)
            self.assertTrue(result['compact_schema_valid'])
            self.assertFalse(result['full_valid'])
            self.assertFalse(result['technical_pass'])

    def test_json_fences_duplicate_keys_and_nonfinite_values_still_fail(self):
        for raw in ('```json\n{}\n```', '{"v":"0.1.3","v":"0.1.3"}', '{"v":NaN}'):
            with patch.object(dry, 'count', return_value=10):
                result = dry.evaluate_answer(raw, {'id': 'x', 'text': 'x'}, 'stop', None)
            self.assertFalse(result['raw_json_valid'])
            self.assertFalse(result['technical_pass'])

    def test_post_generation_duplicates_remain_hard_errors(self):
        with patch.object(dry, 'count', return_value=100):
            rows = dry.post_generation_checks(None)
        self.assertTrue(all(r['post_generation_rejected'] and not r['decoder_enforced'] for r in rows))

    def test_groups_keep_failures_and_missing_answers_in_fixed_denominators(self):
        answers = [{'id': q['id'], 'technical_pass': q['evaluation_group'] == 'regression',
                    'full_valid': q['evaluation_group'] == 'regression', 'r3_minified_output_tokens': 400}
                   for q in support.questions()]
        groups = dry.summarize_groups(answers)
        self.assertEqual(groups['main']['expected'], 4)
        self.assertEqual(groups['main']['technical_pass_count'], 0)
        self.assertEqual(groups['regression']['technical_pass_count'], 2)
        self.assertFalse(groups['main']['technical_pass'])
        self.assertTrue(groups['regression']['technical_pass'])
        partial = dry.summarize_groups(answers[4:])
        self.assertEqual(partial['main']['expected'], 4)
        self.assertEqual(len(partial['main']['missing_ids']), 4)
        self.assertFalse(partial['main']['technical_pass'])
        self.assertIsNone(groups['main']['semantic_pass_count'])
        with self.assertRaises(ValueError): dry.summarize_groups(answers + [answers[0]])

    def test_group_p95_uses_minified_sizes_and_is_separate(self):
        answers = [{'id': q['id'], 'technical_pass': True, 'r3_minified_output_tokens': 500,
                    'r3_raw_output_tokens': 1200} for q in support.questions()]
        answers[-1]['r3_minified_output_tokens'] = 650
        groups = dry.summarize_groups(answers)
        self.assertTrue(groups['main']['technical_pass'])
        self.assertFalse(groups['regression']['technical_pass'])

    def test_generation_is_six_single_calls_even_when_validation_fails(self):
        model = FakeLLM()
        inputs = [{'id': q['id'], 'messages': [{'role': 'user', 'content': q['prompt']}]} for q in support.questions()]
        with tempfile.TemporaryDirectory() as tmp, patch.object(dry, 'evaluate_answer', return_value={'technical_pass': False, 'review_required': True}):
            report = {'pilot_authorized': False}
            dry.generate_answers(model, TinyTokenizer(), None, inputs, Path(tmp), 'test_1', None, report)
            self.assertEqual(len(model.calls), 6)
            self.assertEqual(len(list(Path(tmp).glob('*_raw_*'))), 6)
            self.assertEqual(len(list(Path(tmp).glob('*_result_*'))), 6)
            self.assertFalse(report['technical_pass'])
            self.assertFalse(report['pilot_authorized'])
            self.assertTrue(all(len(call) == 1 for call in model.calls))

    def test_generation_error_records_partial_result_and_does_not_retry(self):
        model = FakeLLM(fail_at=2)
        inputs = [{'id': q['id'], 'messages': []} for q in support.questions()]
        with tempfile.TemporaryDirectory() as tmp, patch.object(dry, 'evaluate_answer', return_value={'technical_pass': False}):
            report = {}
            with self.assertRaisesRegex(RuntimeError, 'no retry'):
                dry.generate_answers(model, TinyTokenizer(), None, inputs, Path(tmp), 'test_2', None, report)
            self.assertEqual(len(model.calls), 2)
            self.assertEqual(len(report['answers']), 2)
            self.assertEqual(report['groups']['main']['expected'], 4)
            self.assertEqual(report['groups']['main']['attempted'], 2)
            self.assertFalse(report['groups']['regression']['technical_pass'])

    def test_input_count_mismatch_blocks_before_generation(self):
        model = FakeLLM()
        with self.assertRaises(ValueError):
            dry.generate_answers(model, TinyTokenizer(), None, [], Path('/unused'), 'test_3', None, {})
        self.assertEqual(model.calls, [])

    def test_no_output_overwrite_and_distinct_prep3_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = support.artifact(tmp, 'result', '123')
            self.assertIn('v0.1.3_prep3_123', path.name)
            support.write_json(path, {'x': 1})
            with self.assertRaises(FileExistsError): support.write_json(path, {'x': 2})
            self.assertEqual(support.read_json(path), {'x': 1})


if __name__ == '__main__':
    unittest.main()
