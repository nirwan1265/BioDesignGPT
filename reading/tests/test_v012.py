"""0.1.2 regressions: evidence grounding, grouped numbers and saved fixtures."""
import copy
import hashlib
import json
import subprocess
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from codec import VERSIONS, compact, expand
from normalization_v2 import candidates
from validate import read_json, validate
from test_compact import count_input, proportion_input
from test_reading import EXAMPLES, fixture
from jsonschema import Draft202012Validator

NEW = ROOT / "examples/v0.1.2"
NAMES = ("power_percentages", "dozen_plots", "thousands_lines_cells", "implied_pair")


def count(text, quote=None, value=None, implied=False):
    doc, source = count_input(text, text if quote is None else quote, value)
    doc["v"] = "0.1.2"
    if implied:
        doc["r"][0]["study"]["counts"][0]["amount"]["s"] = "implied"
    return doc, source


def saved(name, form):
    return read_json(NEW / f"{name}.{form}.json")


class NumericEvidenceTests(unittest.TestCase):
    def test_explicit_count_requires_numeric_evidence(self):
        with self.assertRaisesRegex(ValueError, "number_without_evidence"):
            expand(*count("randomized plots", value=7))

    def test_full_validator_also_rejects_ungrounded_count(self):
        full = expand(*count("randomized plots", value=7, implied=True))
        full["readings"][0]["study"]["counts"][0]["amount"]["status"] = "explicit"
        report = validate(full)
        self.assertFalse(report["valid"])
        self.assertIn("number_without_evidence", {e["code"] for e in report["errors"]})

    def test_numeric_evidence_elsewhere_is_not_used(self):
        with self.assertRaisesRegex(ValueError, "number_without_evidence"):
            expand(*count("7 blocks and randomized plots", "randomized plots", 7))

    def test_rule_applies_to_population_and_power_numbers(self):
        for study in ({"population": {"generations": {"v": 7, "e": "inbreeding"}}},
                      {"power_inputs": [{"id": "p", "amount": {"v": 0.9, "e": "power"}}]}):
            with self.subTest(study=study):
                doc = {"v": "0.1.2", "r": [{"id": "r1", "study": study}]}
                with self.assertRaisesRegex(ValueError, "number_without_evidence"):
                    expand(doc, {"id": "q", "text": "inbreeding power"})

    def test_implied_number_is_reviewable_and_not_normalized(self):
        full = expand(*count("a pair of plots", value=2, implied=True))
        report = validate(full)
        self.assertTrue(report["valid"])
        self.assertTrue(report["review_required"])
        self.assertEqual(full["normalizations"], [])
        self.assertTrue({"interpretation", "number_not_verified"} <= {r["code"] for r in report["review"]})

    def test_implied_does_not_excuse_numeric_contradiction(self):
        with self.assertRaisesRegex(ValueError, "number_not_supported"):
            expand(*count("three plots", value=7, implied=True))

    def test_missing_value_is_not_inferred_from_pair(self):
        with self.assertRaisesRegex(ValueError, "one supported value"):
            expand(*count("a pair of plots", implied=True))

    def test_unsupported_numeric_notation_remains_reviewable(self):
        for text, value in (("F5", 5), ("one hundred", 100), ("5-10", 5), ("half a dozen", 6)):
            with self.subTest(text=text):
                full = expand(*count(text, value=value))
                report = validate(full)
                self.assertTrue(report["valid"])
                self.assertIn("number_not_verified", {r["code"] for r in report["review"]})
                self.assertEqual(full["normalizations"], [])

    def test_legacy_version_keeps_review_only_behavior(self):
        full = expand(*count_input("randomized plots", "randomized plots", 7))
        self.assertTrue(validate(full)["valid"])
        self.assertTrue(validate(full)["review_required"])
        with self.assertRaisesRegex(ValueError, "number_without_evidence"):
            compact(full, version="0.1.2")


class ThousandsTests(unittest.TestCase):
    def test_grouped_counts_and_provenance(self):
        for text, value in (("1,000 lines", 1000), ("10,000 cells", 10000), ("1,000,000 cells", 1000000)):
            with self.subTest(text=text):
                full = expand(*count(text))
                fact = full["readings"][0]["study"]["counts"][0]["amount"]
                self.assertEqual(fact["value"], value)
                n = full["normalizations"][0]
                self.assertEqual(n["rule_version"], "2")
                self.assertEqual(n["input"], text.split()[0])
                self.assertEqual(n["value"], value)
                self.assertEqual(n["operations"], ["thousands_separator"])
                self.assertEqual(n["span"], {"start": 0, "end": len(text.split()[0])})

    def test_grouped_decimal_and_exponent_arithmetic(self):
        for text, value in (("1,000.5", Decimal("1000.5")), ("1,000e2", Decimal("100000")), ("-1,000.25", Decimal("-1000.25"))):
            result = candidates(text, [{"quote": text, "occurrence": 1}])
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["value"], value)

    def test_fractional_or_negative_count_is_rejected(self):
        for text in ("1,000.5 plots", "-1,000 plots"):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "schema"):
                expand(*count(text))

    def test_malformed_groups_are_not_read_as_valid_fragments(self):
        for text in ("12,34", "1,000,00", "1000,000", "01,000", "1,00,000", "1,,000"):
            with self.subTest(text=text):
                self.assertEqual(candidates(text, [{"quote": text, "occurrence": 1}]), [])
                with self.assertRaisesRegex(ValueError, "one supported value"):
                    expand(*count(text))

    def test_quote_cannot_cut_out_number_fragments(self):
        for text, quote in (("1,000", "1"), ("1,000", "000"), ("1,000,000", "1,000"),
                            ("1,000.5", "1,000"), ("F1,000", "1,000"), ("5-10", "5"), ("5-10", "10")):
            with self.subTest(text=text, quote=quote):
                self.assertEqual(candidates(text, [{"quote": quote, "occurrence": 1}]), [])

    def test_grouped_dozen_records_both_operations(self):
        full = expand(*count("1,000 dozen plots"))
        n = full["normalizations"][0]
        self.assertEqual(n["value"], 12000)
        self.assertEqual(n["operations"], ["thousands_separator", "dozen"])

    def test_wrong_explicit_grouped_count_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "number_not_supported"):
            expand(*count("1,000 lines", value=100))

    def test_selected_occurrence_keeps_exact_span(self):
        full = expand(*count("1,000 lines then 1,000 lines", {"q": "1,000 lines", "n": 2}))
        self.assertEqual(full["normalizations"][0]["span"], {"start": 17, "end": 22})

    def test_grouped_normalization_ledger_cannot_be_forged(self):
        for mutation in ("remove", "duplicate", "value", "span", "input", "operation", "version"):
            with self.subTest(mutation=mutation):
                full = expand(*count("1,000 lines"))
                n = full["normalizations"][0]
                if mutation == "remove": full["normalizations"] = []
                elif mutation == "duplicate": full["normalizations"].append(copy.deepcopy(n))
                elif mutation == "value": n["value"] = 100
                elif mutation == "span": n["span"]["end"] = 1
                elif mutation == "input": n["input"] = "1000"
                elif mutation == "operation": n["operations"] = ["number_words"]
                else: n["rule_version"] = "1"
                report = validate(full)
                self.assertFalse(report["valid"])
                self.assertTrue({"normalization_provenance", "schema"} & {e["code"] for e in report["errors"]})

    def test_proportion_arithmetic_retains_type_and_range_checks(self):
        doc, source = proportion_input()
        doc["v"] = "0.1.2"
        full = expand(doc, source)
        self.assertEqual([p["amount"]["value"] for p in full["readings"][0]["study"]["power_inputs"]], [0.9, 0.6])
        for value in (90, 0.6):
            doc["r"][0]["study"]["power_inputs"][0]["amount"]["v"] = value
            with self.assertRaisesRegex(ValueError, "number_not_supported"):
                expand(doc, source)
        with self.assertRaisesRegex(ValueError, "one supported value"):
            expand(*count("90% plots"))
        doc["r"][0]["study"]["power_inputs"][0]["amount"] = {"e": "1,000%"}
        source["text"] = source["text"].replace("90%", "1,000%")
        with self.assertRaisesRegex(ValueError, "probability_range"):
            expand(doc, source)


class VersionAndFixtureTests(unittest.TestCase):
    def test_schemas_and_frozen_hashes(self):
        full, compact_schema, _ = VERSIONS["0.1.2"]
        Draft202012Validator.check_schema(full)
        Draft202012Validator.check_schema(compact_schema)
        manifest = read_json(ROOT / "CONTRACT.v0.1.2.json")
        for name, sha in manifest["sha256"].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), sha, name)

    def test_saved_examples_expand_exactly_and_roundtrip(self):
        for name in NAMES:
            with self.subTest(name=name):
                c, source, full = saved(name, "compact"), saved(name, "source"), saved(name, "full")
                self.assertEqual(expand(c, source), full)
                self.assertEqual(compact(full), c)
                self.assertTrue(validate(full)["valid"])

    def test_fixture_paths_cover_all_new_conversions(self):
        power = saved("power_percentages", "full")
        self.assertEqual([n["value"] for n in power["normalizations"]], [0.9, 0.6])
        self.assertTrue(all("/power_inputs/" in n["path"] for n in power["normalizations"]))
        self.assertEqual(saved("dozen_plots", "full")["normalizations"][0]["value"], 24)
        self.assertEqual([n["value"] for n in saved("thousands_lines_cells", "full")["normalizations"]], [1000, 10000])
        implied = saved("implied_pair", "full")
        self.assertEqual(implied["normalizations"], [])
        self.assertTrue(validate(implied)["review_required"])

    def test_original_eight_studies_and_alternatives_survive_upgrade(self):
        for name in EXAMPLES:
            with self.subTest(name=name):
                original = fixture(name)
                full = expand(compact(original, version="0.1.2"), original["source"])
                self.assertEqual(full["schema_version"], "0.1.2")
                full.pop("normalizations")
                full["schema_version"] = "0.1.0"
                self.assertEqual(full, original)

    def test_codec_does_not_mutate_new_inputs(self):
        for name in NAMES:
            c, source = saved(name, "compact"), saved(name, "source")
            before = copy.deepcopy((c, source))
            full = expand(c, source)
            before_full = copy.deepcopy(full)
            compact(full)
            self.assertEqual((c, source), before)
            self.assertEqual(full, before_full)

    def test_cli_validates_saved_fixtures_and_requires_review_for_implied(self):
        for name in NAMES:
            for strict in (False, True):
                with self.subTest(name=name, strict=strict):
                    result = subprocess.run([sys.executable, str(ROOT / "validate.py"), str(NEW / f"{name}.full.json"), *(["--strict"] if strict else [])], capture_output=True, text=True)
                    report = json.loads(result.stdout)
                    self.assertTrue(report["valid"])
                    self.assertEqual(result.returncode, 2 if strict and report["review_required"] else 0)

    def test_cli_explicit_upgrade_and_expand_version_selection(self):
        result = subprocess.run([sys.executable, str(ROOT / "codec.py"), "compact", str(ROOT / "examples/nitrogen_rate.json"), "--version", "0.1.2"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["v"], "0.1.2")
        result = subprocess.run([sys.executable, str(ROOT / "codec.py"), "expand", str(NEW / "dozen_plots.compact.json"), "--source", str(NEW / "dozen_plots.source.json"), "--version", "0.1.1"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("expand uses the version", result.stdout)

    def test_unknown_versions_are_rejected(self):
        doc, source = count("1,000 lines")
        for version in ("0.1.3", None, [], {}, 12):
            doc["v"] = version
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, "Unsupported compact version"):
                expand(doc, source)
        full = saved("dozen_plots", "full")
        full["schema_version"] = "0.1.3"
        self.assertFalse(validate(full)["valid"])


if __name__ == "__main__":
    unittest.main()
