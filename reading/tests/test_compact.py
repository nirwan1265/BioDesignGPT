"""Compact/canonical equivalence and arithmetic boundary checks; no model calls."""
import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from codec import COMPACT, FULL, compact, expand
from normalization import candidates
from validate import read_json, validate
from test_reading import EXAMPLES, fixture
from jsonschema import Draft202012Validator


def count_input(text, quote, value=None):
    amount = {"e": quote}
    if value is not None:
        amount["v"] = value
    return {"v": "0.1.1", "r": [{"id": "r1", "study": {"counts": [{"id": "n", "amount": amount}]}}]}, {"id": "numeric_fixture", "text": text}


def proportion_input(text="90% vs 60%", amount=None):
    source = {"id": "proportion_fixture", "text": "Expected probabilities: " + text}
    amount = {"e": "90%"} if amount is None else amount
    doc = {"v": "0.1.1", "r": [{"id": "r1", "study": {"power_inputs": [
        {"id": "p1", "name": {"v": "p_reference", "e": "Expected probabilities"}, "amount": amount},
        {"id": "p2", "name": {"v": "p_treatment", "e": "Expected probabilities"}, "amount": {"e": "60%"}}
    ]}}]}
    return doc, source


class CompactTests(unittest.TestCase):
    def test_schemas_are_valid(self):
        Draft202012Validator.check_schema(COMPACT)
        Draft202012Validator.check_schema(FULL)

    def test_roundtrip_preserves_all_eight_original_records(self):
        for name in EXAMPLES:
            with self.subTest(name=name):
                original = fixture(name)
                result = expand(compact(original), original["source"])
                self.assertTrue(validate(result)["valid"])
                result.pop("normalizations")
                result["schema_version"] = "0.1.0"
                self.assertEqual(result, original)

    def test_stored_compact_examples_match_codec(self):
        for name in EXAMPLES:
            self.assertEqual(read_json(ROOT / "examples" / "compact" / (name + ".json")), compact(fixture(name)))

    def test_unknowns_restored_without_defaults(self):
        doc = {"v": "0.1.1", "r": [{"id": "r1", "study": {}}]}
        result = expand(doc, {"id": "unknown", "text": "Please help."})
        s = result["readings"][0]["study"]
        self.assertEqual(s["factors"], [])
        self.assertIsNone(s["population"])
        self.assertEqual(s["setting"], {"value": None, "status": "not_stated", "evidence": []})
        self.assertEqual(result["normalizations"], [])

    def test_only_implied_status_is_written(self):
        d = compact(fixture("sorghum_inbreeding"))
        self.assertEqual(d["r"][0]["study"]["organisms"][0]["role"]["s"], "implied")
        self.assertNotIn("s", d["r"][0]["study"]["population"]["generations"])
        d["r"][0]["study"]["population"]["generations"]["s"] = "explicit"
        with self.assertRaisesRegex(ValueError, "Compact schema"):
            expand(d, fixture("sorghum_inbreeding")["source"])

    def test_missing_repeated_occurrence_is_rejected(self):
        doc, src = count_input("3 plants, then 3 plants", "3 plants")
        with self.assertRaisesRegex(ValueError, "Repeated quote"):
            expand(doc, src)
        doc["r"][0]["study"]["counts"][0]["amount"]["e"] = {"q": "3 plants", "n": 2}
        out = expand(doc, src)
        self.assertEqual(out["readings"][0]["study"]["counts"][0]["amount"]["evidence"][0]["occurrence"], 2)

    def test_unnecessary_occurrence_is_rejected(self):
        doc, src = count_input("3 plants", {"q": "3 plants", "n": 1})
        with self.assertRaisesRegex(ValueError, "only allowed for a repeated"):
            expand(doc, src)

    def test_missing_quote_rejected(self):
        doc, src = count_input("3 plants", "4 plants")
        with self.assertRaisesRegex(ValueError, "absent"):
            expand(doc, src)

    def test_numeric_ambiguity_requires_value_or_narrow_quote(self):
        doc, src = count_input("3 plants and 4 pots", "3 plants and 4 pots")
        with self.assertRaisesRegex(ValueError, "one supported value"):
            expand(doc, src)
        doc["r"][0]["study"]["counts"][0]["amount"]["v"] = 3
        self.assertTrue(validate(expand(doc, src))["valid"])

    def test_bool_cannot_be_derived_from_evidence(self):
        doc = {"v": "0.1.1", "r": [{"id": "r1", "study": {"responses": [{"id": "y", "primary": {"e": "primary"}}]}}]}
        with self.assertRaisesRegex(ValueError, "boolean requires v"):
            expand(doc, {"id": "q", "text": "primary"})

    def test_no_biological_defaults_from_sorghum(self):
        original = fixture("sorghum_inbreeding")
        result = expand(compact(original), original["source"])
        s = result["readings"][0]["study"]
        self.assertEqual(s["population"]["mating"]["value"], "inbreeding_unspecified")
        self.assertIsNone(s["population"]["starting_material"]["value"])
        self.assertEqual(s["factors"], [])

    def test_canonical_reference_validation_still_runs(self):
        d = compact(fixture("nitrogen_rate"))
        d["r"][0]["study"]["factors"][0]["applied_to"]["v"] = "invented_unit"
        with self.assertRaisesRegex(ValueError, "reference"):
            expand(d, fixture("nitrogen_rate")["source"])

    def test_source_cannot_be_supplied_by_model(self):
        d = compact(fixture("nitrogen_rate"))
        d["source"] = fixture("nitrogen_rate")["source"]
        with self.assertRaisesRegex(ValueError, "Compact schema"):
            expand(d, fixture("nitrogen_rate")["source"])

    def test_codec_does_not_mutate_inputs(self):
        source = fixture("nitrogen_rate")
        old = copy.deepcopy(source)
        c = compact(source)
        old_c = copy.deepcopy(c)
        expand(c, source["source"])
        self.assertEqual(source, old)
        self.assertEqual(c, old_c)

    def test_cli_requires_source_and_reports_bad_source(self):
        with tempfile.TemporaryDirectory(prefix="reading_v0.1.1_local_") as directory:
            p, s = Path(directory)/"compact.json", Path(directory)/"source.json"
            p.write_text(json.dumps(compact(fixture("nitrogen_rate"))))
            s.write_text("[]")
            for extra in ([], ["--source", str(s)]):
                result = subprocess.run([sys.executable, str(ROOT/"codec.py"), "expand", str(p), *extra], capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertIn("error", json.loads(result.stdout))

    def test_frozen_contract_hashes(self):
        manifest = read_json(ROOT / "CONTRACT.v0.1.1.json")
        for name, sha in manifest["sha256"].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), sha, name)


class NormalizationTests(unittest.TestCase):
    def test_one_through_twenty(self):
        words = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
        for number, word in enumerate(words, 1):
            with self.subTest(word=word):
                result = expand(*count_input(word + " plants", word + " plants"))
                self.assertEqual(result["readings"][0]["study"]["counts"][0]["amount"]["value"], number)
                self.assertEqual(result["normalizations"][0]["input"], word)
                self.assertEqual(result["normalizations"][0]["operations"], ["number_words"])

    def test_dozen_arithmetic(self):
        for word, number in [("dozen",12),("a dozen",12),("two dozen",24),("3 dozen",36),("twenty dozen",240)]:
            with self.subTest(word=word):
                result = expand(*count_input(word + " plants", word + " plants"))
                self.assertEqual(result["normalizations"][0]["value"], number)
                self.assertEqual(result["normalizations"][0]["operations"], ["dozen"])

    def test_wrong_number_word_value_rejected(self):
        with self.assertRaisesRegex(ValueError, "number_not_supported"):
            expand(*count_input("three plants", "three plants", 4))

    def test_percentages_are_proportions_only_in_typed_fields(self):
        result = expand(*proportion_input())
        values = [x["amount"]["value"] for x in result["readings"][0]["study"]["power_inputs"]]
        self.assertEqual(values, [0.9, 0.6])
        self.assertEqual([n["operations"] for n in result["normalizations"]], [["percent_to_proportion"]]*2)
        self.assertEqual(expand(compact(result), result["source"]), result)
        with self.assertRaisesRegex(ValueError, "one supported value"):
            expand(*count_input("90% plants", "90% plants"))

    def test_percentage_normalized_value_may_be_explicit(self):
        d,s = proportion_input(amount={"v":0.9,"e":"90%"})
        self.assertTrue(validate(expand(d,s))["valid"])
        d["r"][0]["study"]["power_inputs"][0]["amount"]["v"] = 90
        with self.assertRaisesRegex(ValueError, "number_not_supported"):
            expand(d,s)

    def test_plain_decimal_not_divided_twice(self):
        d,s = proportion_input()
        s["text"] = "Expected probabilities: 0.90 vs 60%"
        d["r"][0]["study"]["power_inputs"][0]["amount"] = {"e":"0.90"}
        result = expand(d,s)
        self.assertEqual(result["readings"][0]["study"]["power_inputs"][0]["amount"]["value"],0.9)
        self.assertEqual(len(result["normalizations"]),1)

    def test_word_percentage(self):
        d,s = proportion_input()
        s["text"] = "Expected probabilities: twenty percent vs 60%"
        d["r"][0]["study"]["power_inputs"][0]["amount"] = {"e":"twenty percent"}
        r = expand(d,s)
        self.assertEqual(r["normalizations"][0]["value"],0.2)
        self.assertEqual(r["normalizations"][0]["operations"],["number_words","percent_to_proportion"])

    def test_percentage_range_rejected(self):
        d,s = proportion_input()
        s["text"] = "Expected probabilities: 190% vs 60%"
        d["r"][0]["study"]["power_inputs"][0]["amount"] = {"e":"190%"}
        with self.assertRaisesRegex(ValueError,"probability_range"):
            expand(d,s)

    def test_arithmetic_does_not_parse_identifiers_or_partial_compounds(self):
        for source, quote in [("F5", "5"), ("G3", "3"), ("twenty-one", "twenty-one"), ("twenty-one", "one"), ("twenty three", "twenty"), ("one hundred", "one"), ("half a dozen", "a dozen"), ("one point five", "five"), ("90%", "90")]:
            with self.subTest(source=source,quote=quote):
                self.assertEqual(candidates(source,[{"quote":quote,"occurrence":1}],proportion=True),[])

    def test_normalization_ledger_is_verified_not_trusted(self):
        for mutation in ("remove", "value", "span", "input", "path", "duplicate"):
            with self.subTest(mutation=mutation):
                r = expand(*count_input("three plants", "three plants"))
                n=r["normalizations"][0]
                if mutation=="remove": r["normalizations"]=[]
                elif mutation=="value": n["value"]=4
                elif mutation=="span": n["span"]["start"]=1
                elif mutation=="input": n["input"]="four"
                elif mutation=="path": n["path"]="/readings/0/study/population/n_lines"
                else: r["normalizations"].append(copy.deepcopy(n))
                report=validate(r)
                self.assertFalse(report["valid"])
                self.assertIn("normalization_provenance",{e["code"] for e in report["errors"]})

    def test_occurrence_provenance_records_selected_number(self):
        d,s=count_input("three plants then three plants",{"q":"three plants","n":2})
        r=expand(d,s)
        self.assertEqual(r["normalizations"][0]["span"],{"start":18,"end":23})


if __name__ == "__main__":
    unittest.main()
