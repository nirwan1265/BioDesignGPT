"""0.1.3 compatibility and explicit decoder/post-generation boundary checks."""
import copy
import hashlib
import itertools
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pilot_v013"))
import pilot_support_v013 as support
import dry_run_v013 as dry
from decoder_profile import derive, ordered, DECODER, PROFILE
from schema_probes_v013 import build_probes, check_probes, witness, walk
from codec import compact, expand
from validate import validate, read_json
from jsonschema import Draft202012Validator


class Version013Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.canonical = read_json(support.SCHEMA)
        cls.decoder = read_json(DECODER)
        cls.fixtures = support.fixtures()

    def test_frozen_old_and_new_contract_hashes(self):
        for version in ("0.1.1", "0.1.2", "0.1.3"):
            for name, digest in read_json(ROOT / f"CONTRACT.v{version}.json")["sha256"].items():
                self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest, name)

    def test_projection_is_reproducible_and_does_not_mutate(self):
        before = copy.deepcopy(self.canonical)
        result, policy = derive(self.canonical)
        self.assertEqual(result, self.decoder)
        self.assertEqual(policy, read_json(PROFILE)["policy"])
        self.assertEqual(self.canonical, before)
        self.assertEqual(len(policy["equivalent_unions"]), 23)
        self.assertEqual(len(policy["deferred_constraints"]), 1)

    def test_projection_has_no_undeclared_relaxation(self):
        reverted = copy.deepcopy(self.decoder)
        def restore(node):
            if isinstance(node, dict):
                if "anyOf" in node: node["oneOf"] = node.pop("anyOf")
                for child in node.values(): restore(child)
            elif isinstance(node, list):
                for child in node: restore(child)
        restore(reverted)
        reverted["$defs"]["ambiguity"]["properties"]["alternatives"]["uniqueItems"] = True
        for k in ("$id", "title"): reverted[k] = self.canonical[k]
        self.assertEqual(reverted, self.canonical)

    def test_overlapping_unions_block_derivation(self):
        for branches in ([{"type": "string"}, {"type": "string", "pattern": "^a"}],
                         [{"type": "integer"}, {"type": "number"}]):
            changed = copy.deepcopy(self.canonical)
            changed["$defs"]["quote"]["oneOf"] = branches
            with self.assertRaisesRegex(ValueError, "Overlapping"):
                derive(changed)

    def test_unproven_union_type_and_cyclic_reference_block(self):
        for branch in ({}, {"$ref": "#/$defs/quote"}, {"$ref": "https://example.invalid/schema"}):
            changed = copy.deepcopy(self.canonical)
            changed["$defs"]["quote"]["oneOf"][0] = branch
            with self.assertRaises(ValueError): derive(changed)

    def test_new_deferred_constraint_cannot_be_silently_added(self):
        changed = copy.deepcopy(self.canonical)
        changed["properties"]["r"]["uniqueItems"] = True
        with self.assertRaisesRegex(ValueError, "Unapproved deferred"):
            derive(changed)

    def test_slash_pattern_preserves_newlines_unicode_and_escapes(self):
        old = read_json(ROOT / "schemas/study_reading.compact.v0.1.2.schema.json")["$defs"]["missing"]["properties"]["path"]
        new = self.canonical["$defs"]["missing"]["properties"]["path"]
        for text in ("", "/", "/a/b", "/é", "/😀", "/a\nb", "/a\r\nb", "/a\u2028b", "/a\\b", '/a"b', "abc", "a/b", "\n/a"):
            with self.subTest(text=text):
                expected = text.startswith("/")
                self.assertEqual(Draft202012Validator(old).is_valid(text), expected)
                self.assertEqual(Draft202012Validator(new).is_valid(text), expected)
                self.assertEqual(bool(re.fullmatch(new["pattern"], text)), expected)

    def test_ambiguity_required_and_witness_follow_properties_order(self):
        node = self.canonical["$defs"]["ambiguity"]
        self.assertEqual(node["required"], list(node["properties"]))
        changed = copy.deepcopy(node)
        changed["required"] = list(reversed(changed["required"]))
        self.assertEqual(list(witness(changed, self.canonical)), list(node["properties"]))

    def test_canonical_accepts_all_ambiguity_key_permutations(self):
        f = next(f for f in self.fixtures if f["name"] == "ambiguous_nitrogen")
        for keys in itertools.permutations(f["compact"]["a"][0]):
            c = copy.deepcopy(f["compact"])
            c["a"][0] = {k: c["a"][0][k] for k in keys}
            self.assertTrue(Draft202012Validator(self.canonical).is_valid(c))
            self.assertEqual(expand(c, f["source"]), f["full"])
            self.assertEqual(list(ordered(c, self.canonical)["a"][0]), ["evidence", "alternatives", "question"])

    def test_twelve_fixtures_keep_exact_012_facts(self):
        for f in self.fixtures:
            with self.subTest(name=f["name"]):
                if f["name"] in support.ORIGINAL:
                    original = read_json(ROOT / "examples" / (f["name"] + ".json"))
                    old = expand(compact(original, version="0.1.2"), original["source"])
                else:
                    old = read_json(ROOT / "examples/v0.1.2" / (f["name"] + ".full.json"))
                new = copy.deepcopy(f["full"])
                new["schema_version"] = "0.1.2"
                self.assertEqual(new, old)
                self.assertEqual(expand(compact(f["full"]), f["source"]), f["full"])

    def test_all_decoder_probes_have_valid_expectations(self):
        probes = build_probes(self.decoder)
        result = check_probes(probes, lambda s, t: Draft202012Validator(s).is_valid(json.loads(t)))
        self.assertTrue(all(r["passed"] for r in result))
        self.assertEqual(sum(p["feature"] == "full_fixture" for p in probes), 12)
        self.assertEqual(sum(p["feature"] == "anyOf" and p["expected"] for p in probes), 46)
        self.assertEqual(sum(p["feature"] == "path_edge" for p in probes), 7)
        self.assertFalse(any(p["feature"] == "uniqueItems" for p in probes))

    def test_decoder_probes_still_catch_unexpected_weakening(self):
        results = check_probes(build_probes(self.decoder), lambda s, t: True)
        self.assertTrue(any(not r["passed"] and r["feature"] == "pattern" for r in results))
        self.assertTrue(any(not r["passed"] and r["feature"] == "additionalProperties" for r in results))

    def test_duplicates_are_caught_in_actual_answer_pipeline(self):
        with patch.object(dry, "count", return_value=100):
            rows = dry.post_generation_checks(None, lambda text: Draft202012Validator(self.decoder).is_valid(json.loads(text)))
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertTrue(row["decoder_accepted"])
            self.assertFalse(row["decoder_enforced"])
            self.assertTrue(row["post_generation_rejected"])
            self.assertEqual({e["validator"] for e in row["canonical_errors"]}, {"uniqueItems"})

    def test_broken_post_validator_cannot_pass_mandatory_checks(self):
        with patch.object(dry, "evaluate_answer", return_value={"compact_schema_valid": True, "technical_pass": True}):
            rows = dry.post_generation_checks(None)
        self.assertTrue(all(not r["post_generation_rejected"] for r in rows))

    def test_full_validator_also_rejects_duplicate_alternatives(self):
        f = copy.deepcopy(next(f["full"] for f in self.fixtures if f["name"] == "ambiguous_nitrogen"))
        f["ambiguities"][0]["alternatives"] = ["r1", "r1"]
        self.assertFalse(validate(f)["valid"])

    def test_review_flags_remain_pending_and_raw_answers_are_not_repaired(self):
        f = next(f for f in self.fixtures if f["name"] == "implied_pair")
        raw = support.dumps(f["compact"])
        with patch.object(dry, "count", return_value=100):
            result = dry.evaluate_answer(raw, f["source"], "stop", None)
            invalid = dry.evaluate_answer("```json\n" + raw + "\n```", f["source"], "stop", None)
        self.assertTrue(result["technical_pass"])
        self.assertTrue(result["review_required"])
        self.assertEqual(result["human_review"]["status"], "pending")
        self.assertFalse(invalid["raw_json_valid"])

    def test_explicit_upgrade_keeps_numeric_evidence_checks(self):
        original = expand({"v": "0.1.1", "r": [{"id": "r1", "study": {"counts": [{"id": "n", "amount": {"v": 7, "e": "plots"}}]}}]}, {"id": "q", "text": "plots"})
        with self.assertRaisesRegex(ValueError, "number_without_evidence"):
            compact(original, version="0.1.3")

    def test_input_hashes_cover_both_schemas_and_policy(self):
        hashes = support.input_hashes()
        for p in (support.SCHEMA, DECODER, PROFILE):
            self.assertEqual(hashes[str(p.relative_to(ROOT))], support.sha(p))
        self.assertEqual(support.run_tag("2174509"), "v0.1.3_prep1_2174509")


if __name__ == "__main__":
    unittest.main()
