"""Decoder narrowing is explicit; canonical acceptance remains unchanged."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pilot_v013'))
from jsonschema import Draft202012Validator
from decoder_profile import DECODER as R1
from decoder_profile_r2 import DECODER, PROFILE, derive, CANONICAL_PATH_PATTERN, DECODER_PATH_PATTERN
import pilot_support_v013 as support
import dry_run_v013 as dry
from schema_probes_v013 import build_probes, check_probes, walk


class DecoderR2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.canonical = support.read_json(support.SCHEMA)
        cls.decoder = support.read_json(DECODER)

    def test_projection_changes_only_documented_path_and_metadata(self):
        before = copy.deepcopy(self.canonical)
        decoder, policy = derive(self.canonical)
        self.assertEqual(self.canonical, before)
        self.assertEqual(decoder, self.decoder)
        self.assertEqual(policy, support.read_json(PROFILE)['policy'])
        r1 = support.read_json(R1)
        decoder['$defs']['missing']['properties']['path']['pattern'] = CANONICAL_PATH_PATTERN
        for key in ('$id', 'title'): decoder[key] = r1[key]
        self.assertEqual(decoder, r1)
        self.assertEqual(len(policy['decoder_narrowings']), 1)
        self.assertEqual(policy['decoder_narrowings'][0]['classification'], 'documented_decoder_narrowing')

    def test_changed_canonical_pattern_requires_new_review(self):
        changed = copy.deepcopy(self.canonical)
        changed['$defs']['missing']['properties']['path']['pattern'] = '^/'
        with self.assertRaisesRegex(ValueError, 'Canonical path pattern changed'):
            derive(changed)

    def test_excluded_paths_remain_canonically_allowed(self):
        canonical = Draft202012Validator(self.canonical['$defs']['missing']['properties']['path'])
        decoder = Draft202012Validator(self.decoder['$defs']['missing']['properties']['path'])
        for value in ('/é', '/a\nb', '/a\r\nb', '/a\\b', '/a"b', '/a b'):
            with self.subTest(value=value):
                self.assertTrue(canonical.is_valid(value))
                self.assertFalse(decoder.is_valid(value))

    def test_narrowing_covers_schema_field_names_and_array_indices(self):
        validator = Draft202012Validator({'type': 'string', 'pattern': DECODER_PATH_PATTERN})
        full = support.read_json(ROOT / 'schemas/study_reading.v0.1.3.schema.json')
        count = 0
        for _, node in walk(full):
            for key in node.get('properties', {}):
                pointer = '/' + key.replace('~', '~0').replace('/', '~1') + '/123'
                self.assertTrue(validator.is_valid(pointer), pointer)
                count += 1
        self.assertGreater(count, 100)
        for value in ('/', '/factors/1/levels', '/a~0b/a~1b', '/some_field/0/name', '/a-b/c.d'):
            self.assertTrue(validator.is_valid(value), value)

    def test_probe_expectations_and_separate_narrowing_category(self):
        probes = build_probes(self.decoder)
        rows = check_probes(probes, lambda s, t: Draft202012Validator(s).is_valid(json.loads(t)))
        self.assertTrue(all(r['passed'] for r in rows))
        self.assertEqual(len(rows), 617)
        narrowed = [r for r in rows if r['classification'] == 'documented_decoder_narrowing']
        self.assertEqual(len(narrowed), 7)
        self.assertTrue(all(r['canonical_expected'] for r in narrowed))
        self.assertEqual(sum(not r['expected'] for r in narrowed), 5)
        for i in range(3, 7):
            row = next(r for r in narrowed if r['name'].endswith('/edge_' + str(i)))
            self.assertFalse(row['expected'])

    def test_accepting_excluded_paths_fails_narrowing_checks(self):
        rows = check_probes(build_probes(self.decoder), lambda s, t: True)
        narrowed = [r for r in rows if r['classification'] == 'documented_decoder_narrowing']
        self.assertEqual(sum(not r['passed'] for r in narrowed), 5)

    def test_twelve_fixtures_and_post_generation_rejection_remain_valid(self):
        validator = Draft202012Validator(self.decoder)
        fixtures = support.fixtures()
        self.assertEqual(len(fixtures), 12)
        for fixture in fixtures:
            self.assertTrue(validator.is_valid(fixture['compact']), fixture['name'])
        with patch.object(dry, 'count', return_value=100):
            rows = dry.post_generation_checks(None, lambda t: validator.is_valid(json.loads(t)))
        self.assertTrue(all(r['decoder_accepted'] and r['post_generation_rejected'] for r in rows))

    def test_active_profile_and_hashes_select_r2(self):
        hashes = support.input_hashes()
        self.assertEqual(support.DECODER, DECODER)
        self.assertEqual(dry.DECODER, DECODER)
        for path in (DECODER, PROFILE, ROOT / 'pilot_v013/decoder_profile_r2.py'):
            self.assertEqual(hashes[str(path.relative_to(ROOT))], support.sha(path))
        self.assertEqual(support.run_tag('2174509'), 'v0.1.3_prep2_2174509')


if __name__ == '__main__':
    unittest.main()
