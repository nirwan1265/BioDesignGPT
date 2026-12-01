"""0.1.4 evidence provenance, pending values, typed graphs and all-error preflight."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'v014'))
from evidence_v014 import candidate_spans, resolve_piece, raw_evidence
from codec_v014 import preflight, expand, compact, ReadingError
from validate_v014 import validate
from contract_v014 import FULL, COMPACT, read_json
from jsonschema import Draft202012Validator


def reading(study):
    return {'v': '0.1.4', 'r': [{'id': 'r1', 'study': study}]}


def numeric(text, quote, value=None, status=None):
    fact = {'e': quote}
    if value is not None: fact['v'] = value
    if status: fact['s'] = status
    return preflight(reading({'counts': [{'id': 'n', 'amount': fact}]}), {'id': 'q', 'text': text})


class LexicalEvidenceTests(unittest.TestCase):
    def test_digits_are_not_matches_inside_larger_numbers_or_identifiers(self):
        for text, quote in [('113 items, 13 items', '13'), ('G13; 13', '13'),
                            ('0, 50 or 100', '0'), ('6.25, 12.5, 25', '25')]:
            with self.subTest(text=text):
                self.assertEqual(len(candidate_spans(text, quote)), 1)

    def test_numeric_fragments_are_rejected_across_expression_forms(self):
        for text, quote in [('6.25', '25'), ('-12', '12'), ('1,000', '000'),
                            ('12,34', '34'), ('5-10', '10'), ('5–10', '5'),
                            ('1/2', '2'), ('1:2', '1'), ('3e-2', '2'),
                            ('90%', '90'), ('90 percent', '90'),
                            ('6.25 samples', '25 samples'), ('at 6.25', 'at 6')]:
            with self.subTest(text=text, quote=quote):
                self.assertEqual(candidate_spans(text, quote), [])

    def test_whole_expressions_and_punctuation_remain_exact(self):
        for quote in ('-12', '.25', '1,000', '12,34', '5-10', '1/2', '1:2', '3e-2', '90%', '90 percent'):
            with self.subTest(quote=quote):
                self.assertEqual(candidate_spans('(' + quote + ').', quote), [{'start': 1, 'end': len(quote) + 1}])

    def test_matching_is_case_sensitive_and_lexical_for_text(self):
        self.assertEqual(candidate_spans('Cultures', 'cultures'), [])
        self.assertEqual(candidate_spans('someone', 'one'), [])
        self.assertEqual(candidate_spans('cultures', 'culture'), [])
        self.assertEqual(len(candidate_spans('culture A and culture B', 'culture')), 2)

    def test_unicode_offsets_use_original_codepoints_without_normalizing(self):
        text = '🧫 café, café'
        spans = candidate_spans(text, 'café')
        self.assertEqual(spans, [{'start': 2, 'end': 6}, {'start': 8, 'end': 12}])
        self.assertEqual(candidate_spans('cafe\u0301', 'cafe'), [])
        self.assertEqual(candidate_spans('cafe\u0301', 'café'), [])

    def test_occurrences_count_eligible_matches_and_arithmetic_retains_raw_offsets(self):
        text = 'G13, 13 and 13'
        piece = resolve_piece({'q': '13', 'n': 2}, text)
        self.assertEqual(piece['span']['start'], text.rfind('13'))
        self.assertEqual(raw_evidence(text, [piece]), [{'quote': '13', 'occurrence': 3}])
        self.assertEqual(resolve_piece({'q': '13', 'n': 3}, text)['resolution'], 'invalid_occurrence')

    def test_genuine_repetition_never_selects_a_first_match(self):
        piece = resolve_piece('culture', 'culture A and culture B')
        self.assertEqual(piece['resolution'], 'ambiguous')
        self.assertIsNone(piece['span'])
        self.assertEqual(len(piece['candidates']), 2)
        self.assertIsNone(raw_evidence('culture A and culture B', [piece]))


class Version014Tests(unittest.TestCase):
    def test_pending_numeric_value_is_preserved_and_excluded_from_gate(self):
        result = numeric('three chambers, three chambers', 'three', status='implied')
        self.assertTrue(result['valid'])
        self.assertFalse(result['canonical_pass'])
        self.assertFalse(result['training_eligible'])
        fact = result['reading']['readings'][0]['study']['counts'][0]['amount']
        self.assertIsNone(fact['value'])
        self.assertEqual(fact['status'], 'implied')
        self.assertEqual(result['reading']['normalizations'], [])
        self.assertEqual(expand(compact(result['reading']), result['reading']['source']), result['reading'])

    def test_provided_value_does_not_resolve_ambiguous_evidence(self):
        result = numeric('three chambers, three chambers', 'three', value=3)
        self.assertTrue(result['valid'])
        self.assertFalse(result['canonical_pass'])
        self.assertEqual(result['reading']['normalizations'], [])

    def test_contradiction_is_hard_even_with_ambiguous_evidence(self):
        result = numeric('three chambers, three chambers', 'three', value=7)
        self.assertFalse(result['valid'])
        self.assertIn('number_not_supported', {e['code'] for e in result['errors']})

    def test_explicit_occurrence_enables_derived_number_word_with_provenance(self):
        text = 'three chambers, three chambers'
        result = numeric(text, {'q': 'three', 'n': 2})
        self.assertTrue(result['canonical_pass'])
        record = result['reading']['normalizations'][0]
        self.assertEqual(record['value'], 3)
        self.assertEqual(record['operations'], ['number_words'])
        self.assertEqual(record['span']['start'], text.rfind('three'))
        self.assertTrue(result['human_review_required'])
        self.assertFalse(result['training_eligible'])

    def test_absent_quote_and_invalid_occurrence_are_hard_errors(self):
        for q, code in [('absent', 'evidence_not_found'), ({'q': 'three', 'n': 2}, 'evidence_occurrence')]:
            result = numeric('three chambers', q)
            self.assertFalse(result['valid'])
            self.assertIn(code, {e['code'] for e in result['errors']})

    def test_metadata_tampering_is_rejected(self):
        original = numeric('three chambers, three chambers', {'q': 'three', 'n': 2})['reading']
        for change in ('candidates', 'span', 'resolution', 'requested_occurrence', 'policy'):
            doc = copy.deepcopy(original)
            e = doc['readings'][0]['study']['counts'][0]['amount']['evidence'][0]
            if change == 'candidates': e['candidates'].pop(0)
            if change == 'span': e['span'] = e['candidates'][0]
            if change == 'resolution': e['resolution'] = 'ambiguous'
            if change == 'requested_occurrence': e['requested_occurrence'] = 1
            if change == 'policy': doc['evidence_policy'] = 'another_policy'
            with self.subTest(change=change): self.assertFalse(validate(doc)['valid'])

    def test_normalization_tampering_or_deletion_is_rejected(self):
        original = numeric('Use a dozen chambers.', 'a dozen')['reading']
        for mode in ('delete', 'duplicate', 'value', 'span', 'rule'):
            doc = copy.deepcopy(original)
            if mode == 'delete': doc['normalizations'] = []
            elif mode == 'duplicate': doc['normalizations'] *= 2
            elif mode == 'value': doc['normalizations'][0]['value'] = 7
            elif mode == 'span': doc['normalizations'][0]['span']['start'] += 1
            else: doc['normalizations'][0]['rule_version'] = 'changed'
            with self.subTest(mode=mode): self.assertFalse(validate(doc)['valid'])

    def test_missing_number_cannot_be_falsely_made_pending(self):
        doc = numeric('three chambers', 'three')['reading']
        doc['readings'][0]['study']['counts'][0]['amount']['value'] = None
        doc['normalizations'] = []
        self.assertIn('number_unnecessarily_unresolved', {e['code'] for e in validate(doc)['errors']})

    def test_percentages_and_thousands_keep_arithmetic_v2(self):
        count = numeric('1,000 cells', '1,000')
        self.assertTrue(count['canonical_pass'])
        self.assertEqual(count['reading']['normalizations'][0]['operations'], ['thousands_separator'])
        c = reading({'power_inputs': [{'id': 'p', 'name': {'v': 'p_reference', 'e': '90%'}, 'amount': {'e': '90%'}}]})
        result = preflight(c, {'id': 'q', 'text': 'Reference response is 90%.'})
        self.assertTrue(result['canonical_pass'])
        self.assertEqual(result['reading']['readings'][0]['study']['power_inputs'][0]['amount']['value'], .9)
        self.assertEqual(result['reading']['normalizations'][0]['operations'], ['percent_to_proportion'])
        self.assertFalse(numeric('90% cells', '90%', value=90)['canonical_pass'])

    def test_unsupported_arithmetic_is_retained_without_inventing_a_value(self):
        result = numeric('twenty-one chambers', 'twenty-one')
        self.assertTrue(result['valid'])
        self.assertFalse(result['canonical_pass'])
        self.assertIsNone(result['reading']['readings'][0]['study']['counts'][0]['amount']['value'])

    def test_ambiguous_text_remains_reviewable_with_candidate_spans(self):
        c = reading({'factors': [{'id': 'c', 'name': {'e': 'culture'}}]})
        result = preflight(c, {'id': 'q', 'text': 'culture A and culture B'})
        self.assertTrue(result['valid'])
        self.assertFalse(result['canonical_pass'])
        self.assertEqual(result['reading']['readings'][0]['study']['factors'][0]['name']['value'], 'culture')

    def test_all_independent_errors_are_reported_without_repair(self):
        base = ROOT / 'examples/v0.1.4'
        c = read_json(base / 'multiple_errors.compact.json')
        before = copy.deepcopy(c)
        source = read_json(base / 'multiple_errors.source.json')
        result = preflight(c, source)
        self.assertEqual(c, before)
        self.assertEqual({e['code'] for e in result['errors']}, {'evidence_not_found', 'number_not_supported', 'reference', 'missing_not_empty', 'missing_pointer'})
        self.assertTrue(result['structural_checks_complete'])
        with self.assertRaises(ReadingError) as caught: expand(c, source)
        self.assertEqual(len(caught.exception.report['errors']), 5)

    def test_relationship_directions_are_strict_and_cycles_remain_errors(self):
        base = ROOT / 'examples/v0.1.4'
        c = read_json(base / 'typed_relationships.compact.json')
        source = read_json(base / 'typed_relationships.source.json')
        self.assertTrue(preflight(c, source)['canonical_pass'])
        bad = copy.deepcopy(c)
        bad['r'][0]['study']['units'][1]['parent']['v'] = 'batch'
        self.assertIn('reference', {e['code'] for e in preflight(bad, source)['errors']})
        cycle = copy.deepcopy(c)
        cycle['r'][0]['study']['units'][0]['parent'] = {'v': 'cells', 'e': 'cells'}
        self.assertIn('cycle', {e['code'] for e in preflight(cycle, source)['errors']})
        wrong = copy.deepcopy(c)
        wrong['r'][0]['study']['factors'][1]['applied_to'] = {'v': 'wells', 'e': 'block wells by batch'}
        self.assertIn('factor_application', {e['code'] for e in preflight(wrong, source)['errors']})

    def test_missing_filled_false_value_is_not_treated_as_absent(self):
        c = reading({'factors': [{'id': 'x', 'levels_complete': {'v': False, 'e': 'incomplete'}}],
                     'missing': [{'path': '/factors/0/levels_complete', 'question': 'Complete?'}]})
        result = preflight(c, {'id': 'q', 'text': 'The list is incomplete.'})
        self.assertIn('missing_not_empty', {e['code'] for e in result['errors']})

    def test_boolean_requires_a_value_and_implied_numbers_need_review(self):
        c = reading({'factors': [{'id': 'x', 'levels_complete': {'e': 'complete'}}]})
        result = preflight(c, {'id': 'q', 'text': 'complete'})
        self.assertIn('value_required', {e['code'] for e in result['errors']})
        implied = numeric('pair of units', 'pair', value=2, status='implied')
        self.assertTrue(implied['canonical_pass'])
        self.assertTrue(implied['review_required'])
        self.assertFalse(implied['training_eligible'])

    def test_two_readings_keep_ambiguity_evidence_checks(self):
        c = {'v': '0.1.4', 'r': [
            {'id': 'r1', 'study': {'request': {'v': 'design', 'e': 'Design'}}},
            {'id': 'r2', 'study': {'request': {'v': 'analysis', 'e': 'analysis'}}}],
            'a': [{'evidence': 'Design or analysis', 'alternatives': ['r1', 'r2'], 'question': 'Which request?'}]}
        result = preflight(c, {'id': 'q', 'text': 'Design or analysis?'})
        self.assertTrue(result['canonical_pass'])
        self.assertTrue(result['review_required'])
        c['a'][0]['evidence'] = 'invented'
        self.assertIn('evidence_not_found', {e['code'] for e in preflight(c, {'id': 'q', 'text': 'Design or analysis?'})['errors']})

    def test_every_shape_error_is_listed_without_assuming_a_valid_study(self):
        c = {'v': 'wrong', 'r': [{'study': {'unexpected': 7}}]}
        result = preflight(c, {'text': 'q'})
        self.assertGreaterEqual(len(result['errors']), 4)
        self.assertFalse(result['structural_checks_complete'])
        self.assertIsNone(result['reading'])

    def test_saved_examples_roundtrip_and_invalid_example_matches_report(self):
        base = ROOT / 'examples/v0.1.4'
        for path in base.glob('*.compact.json'):
            name = path.name.removesuffix('.compact.json')
            c = read_json(path)
            source = read_json(base / (name + '.source.json'))
            result = preflight(c, source)
            if name == 'multiple_errors':
                self.assertEqual(result, read_json(base / (name + '.preflight.json')))
            else:
                self.assertEqual(result['reading'], read_json(base / (name + '.full.json')))
                self.assertEqual(compact(result['reading']), c)
                self.assertEqual(expand(compact(result['reading']), source), result['reading'])

    def test_compact_contract_changes_only_version_and_metadata(self):
        old = read_json(ROOT / 'schemas/study_reading.compact.v0.1.3.schema.json')
        new = copy.deepcopy(COMPACT)
        for key in ('$id', 'title'): new[key] = old[key]
        new['properties']['v']['const'] = '0.1.3'
        self.assertEqual(new, old)

    def test_new_contract_hashes_cover_code_and_shared_dependencies(self):
        manifest = read_json(ROOT / 'CONTRACT.v0.1.4.json')
        self.assertEqual(manifest['state'], 'pinned_for_prep4_preparation')
        for name, digest in manifest['sha256'].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest, name)
        for name in ('codec.py', 'validate.py', 'normalization_v2.py', 'v014/evidence_v014.py', 'v014/validate_v014.py'):
            self.assertIn(name, manifest['sha256'])

    def test_old_versions_are_never_silently_upgraded(self):
        c = reading({})
        c['v'] = '0.1.3'
        self.assertFalse(preflight(c, {'id': 'q', 'text': 'q'})['valid'])
        old = read_json(ROOT / 'examples/nitrogen_rate.json')
        self.assertFalse(validate(old)['valid'])

    def test_cli_distinguishes_pass_pending_and_error(self):
        base = ROOT / 'examples/v0.1.4'
        for name, code in [('numeric_boundary', 0), ('unresolved_number', 3), ('multiple_errors', 2)]:
            proc = subprocess.run([sys.executable, str(ROOT / 'v014/codec_v014.py'), 'preflight',
                                   str(base / (name + '.compact.json')), '--source', str(base / (name + '.source.json'))],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, code, proc.stderr + proc.stdout)
            result = json.loads(proc.stdout)
            self.assertFalse(result['training_eligible'])

    def test_frozen_old_contracts_and_audit_original_scores_are_unchanged(self):
        for version in ('0.1.1', '0.1.2', '0.1.3'):
            for name, digest in read_json(ROOT / f'CONTRACT.v{version}.json')['sha256'].items():
                self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest, name)
        audit = read_json(ROOT / 'audits/audit_v0.1.3_jobs2182158_2188328.json')
        self.assertEqual([len(run['records']) for run in audit['runs']], [2, 6])
        for run in audit['runs']:
            self.assertFalse(run['input_hash_mismatches'])
            for record in run['records']:
                self.assertTrue(record['original_evaluation_reproduced'])
                self.assertFalse(record['original_validation']['full_valid'])


if __name__ == '__main__':
    unittest.main()
