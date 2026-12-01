"""Hand-authored contract fixtures and negative cases. No model or dataset access."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from validate import SCHEMA_PATH, evidence_span, read_json, validate  # noqa: E402

EXAMPLES = (
    "sorghum_inbreeding", "sorghum_explicit_selfing", "mouse_knockout_mating",
    "nitrogen_efficiency", "nitrogen_rate", "ambiguous_nitrogen",
    "unnamed_levels", "nested_repeated_units",
)


def fixture(name="nitrogen_rate"):
    # Explicit allowlist: no scans of training, intent, or owner test directories.
    assert name in EXAMPLES
    return read_json(ROOT / "examples" / (name + ".json"))


def study(doc):
    return doc["readings"][0]["study"]


def fact(value, quote, status="explicit"):
    return {"value": value, "status": status, "evidence": [{"quote": quote, "occurrence": 1}]}


class ReadingContractTests(unittest.TestCase):
    def assert_error(self, doc, code):
        result = validate(doc)
        self.assertFalse(result["valid"], result)
        self.assertIn(code, {e["code"] for e in result["errors"]}, result)
        return result

    def assert_review(self, doc, code):
        result = validate(doc)
        self.assertTrue(result["valid"], result["errors"])
        self.assertTrue(result["review_required"])
        self.assertIn(code, {e["code"] for e in result["review"]})

    def test_all_worked_examples_are_structurally_valid(self):
        for name in EXAMPLES:
            with self.subTest(name=name):
                result = validate(fixture(name))
                self.assertTrue(result["valid"], result["errors"])

    def test_every_resolved_span_is_exact(self):
        for name in EXAMPLES:
            doc = fixture(name)
            for span in validate(doc)["evidence_spans"]:
                self.assertEqual(doc["source"]["text"][span["start"]:span["end"]], span["quote"])

    def test_sorghum_does_not_invent_factors_or_cross(self):
        doc = fixture("sorghum_inbreeding")
        s = study(doc)
        self.assertEqual(s["factors"], [])
        self.assertEqual(s["population"]["mating"]["value"], "inbreeding_unspecified")
        self.assertEqual(s["population"]["generations"]["value"], 5)
        self.assertIsNone(s["population"]["starting_material"]["value"])
        self.assertEqual(s["responses"][0]["stage"]["value"], "phenotype")
        self.assertEqual(s["stages"][1]["after"][0]["value"], "inbreed")
        self.assert_review(doc, "starting_material")
        self.assert_review(doc, "mating_unresolved")

    def test_explicit_selfing_preserves_cycles_and_line_count(self):
        doc = fixture("sorghum_explicit_selfing")
        p = study(doc)["population"]
        self.assertEqual(p["starting_material"]["value"], "sorghum F1 lines")
        self.assertEqual(p["self_generations"]["value"], 5)
        self.assertEqual(p["n_lines"]["value"], 20)
        self.assertIsNone(p["filial_generation"]["value"])
        self.assertNotIn("starting_material", {x["code"] for x in validate(doc)["review"]})

    def test_mouse_male_is_a_mating_partner_not_sex_factor(self):
        s = study(fixture("mouse_knockout_mating"))
        self.assertEqual([x["id"] for x in s["factors"]], ["genotype"])
        self.assertEqual([x["value"] for x in s["factors"][0]["levels"]], ["knockout", "wild-type"])
        self.assertEqual(s["units"][1]["role"]["value"], "parent")
        self.assertIsNone(s["units"][0]["parent"]["value"])
        self.assertEqual({x["value"] for x in s["stages"][0]["participants"]}, {"females", "males"})
        self.assertEqual(s["counts"][0]["amount"]["value"], 8)
        self.assertEqual(s["counts"][0]["scope"]["value"], "per_group")

    def test_nitrogen_minimal_contrast(self):
        measured = study(fixture("nitrogen_efficiency"))
        applied = study(fixture("nitrogen_rate"))
        self.assertEqual(measured["factors"], [])
        self.assertEqual(applied["factors"][0]["role"]["value"], "applied")
        self.assertEqual(applied["factors"][0]["applied_to"]["value"], "plots")
        self.assertEqual(measured["responses"][0]["name"]["value"], applied["responses"][0]["name"]["value"])

    def test_two_readings_have_no_automatic_selection(self):
        doc = fixture("ambiguous_nitrogen")
        self.assertEqual(len(doc["readings"]), 2)
        self.assertNotIn("selected_reading", doc)
        self.assertEqual(len(doc["readings"][0]["study"]["factors"]), 1)
        self.assertEqual(doc["readings"][1]["study"]["factors"][1]["levels"], [])
        self.assert_review(doc, "ambiguity")

    def test_nested_repetition_does_not_create_independent_reps(self):
        s = study(fixture("nested_repeated_units"))
        self.assertEqual(s["units"][1]["parent"]["value"], "pots")
        self.assertTrue(s["factors"][0]["within_unit"]["value"])
        self.assertEqual(s["counts"][0]["scope"]["value"], "per_unit")
        self.assertNotIn("replicates", [c["kind"]["value"] for c in s["counts"]])

    def test_unknown_levels_and_worded_number_need_review(self):
        doc = fixture("unnamed_levels")
        self.assertEqual(study(doc)["factors"][0]["levels"], [])
        self.assert_review(doc, "number_not_verified")

    def test_schema_version_is_pinned(self):
        doc = fixture()
        doc["schema_version"] = "9.0.0"
        self.assert_error(doc, "schema")

    def test_unknown_keys_are_rejected(self):
        doc = fixture()
        study(doc)["invented_default"] = 5
        self.assert_error(doc, "schema")

    def test_boolean_is_not_an_integer_count(self):
        doc = fixture()
        study(doc)["counts"][0]["amount"]["value"] = True
        self.assert_error(doc, "schema")

    def test_negative_counts_are_rejected(self):
        doc = fixture()
        study(doc)["counts"][0]["amount"]["value"] = -4
        self.assert_error(doc, "schema")

    def test_explicit_fact_cannot_have_empty_evidence(self):
        doc = fixture()
        study(doc)["counts"][0]["amount"]["evidence"] = []
        self.assert_error(doc, "schema")

    def test_unknown_cannot_carry_a_default(self):
        doc = fixture()
        study(doc)["setting"]["value"] = "field"
        self.assert_error(doc, "schema")

    def test_fabricated_evidence_is_rejected(self):
        doc = fixture()
        study(doc)["counts"][0]["amount"]["evidence"][0]["quote"] = "8 plots"
        self.assert_error(doc, "evidence_not_found")

    def test_evidence_is_case_sensitive(self):
        doc = fixture()
        study(doc)["factors"][0]["role"]["evidence"][0]["quote"] = "apply nitrogen"
        self.assert_error(doc, "evidence_not_found")

    def test_wrong_occurrence_is_rejected(self):
        doc = fixture()
        study(doc)["counts"][0]["amount"]["evidence"][0]["occurrence"] = 3
        self.assert_error(doc, "evidence_not_found")

    def test_unicode_and_repeated_fragments_have_exact_positions(self):
        text = "🌱 café café"
        self.assertEqual(evidence_span(text, {"quote": "café", "occurrence": 2}), {"start": 7, "end": 11, "quote": "café"})
        self.assertEqual(evidence_span("aaa", {"quote": "aa", "occurrence": 2})["start"], 1)

    def test_number_elsewhere_cannot_support_wrong_count(self):
        doc = fixture()
        doc["source"]["text"] += " There are 8 storage boxes."
        study(doc)["counts"][0]["amount"]["value"] = 8
        self.assert_error(doc, "number_not_supported")

    def test_number_inside_identifier_is_not_verified(self):
        doc = fixture()
        doc["source"]["text"] += " Marker Z9."
        study(doc)["counts"][0]["amount"] = fact(9, "9")
        self.assert_review(doc, "number_not_verified")

    def test_fabricated_level_is_rejected_even_with_real_factor_evidence(self):
        doc = fixture()
        study(doc)["factors"][0]["levels"][0] = fact("control", "nitrogen")
        self.assert_error(doc, "level_not_copied")

    def test_discontiguous_level_can_be_copied_without_paraphrasing(self):
        doc = fixture()
        doc["source"]["text"] += " low and high phosphorus"
        level = fact("low phosphorus", "low")
        level["evidence"].append({"quote": "phosphorus", "occurrence": 1})
        study(doc)["factors"][0]["levels"] = [level]
        self.assertTrue(validate(doc)["valid"])

    def test_level_count_mismatch(self):
        doc = fixture()
        doc["source"]["text"] += " 3 levels."
        study(doc)["factors"][0]["n_levels"] = fact(3, "3 levels")
        self.assert_error(doc, "level_count")

    def test_duplicate_level(self):
        doc = fixture()
        study(doc)["factors"][0]["levels"] *= 2
        self.assert_error(doc, "duplicate_level")

    def test_wrong_kind_reference(self):
        doc = fixture()
        study(doc)["factors"][0]["applied_to"]["value"] = "efficiency"
        self.assert_error(doc, "reference")

    def test_duplicate_entity_ids_across_kinds(self):
        doc = fixture()
        study(doc)["responses"][0]["id"] = "plots"
        self.assert_error(doc, "duplicate_entity_id")

    def test_measured_factor_cannot_be_allocated_as_treatment(self):
        doc = fixture()
        study(doc)["factors"][0]["role"]["value"] = "measured"
        self.assert_error(doc, "factor_application")

    def test_unit_hierarchy_cycle(self):
        doc = fixture("nested_repeated_units")
        study(doc)["units"][0]["parent"] = fact("plants", "plants")
        self.assert_error(doc, "cycle")

    def test_stage_cycle(self):
        doc = fixture("sorghum_inbreeding")
        study(doc)["stages"][0]["after"] = [fact("phenotype", "then")]
        self.assert_error(doc, "cycle")

    def test_per_count_requires_denominator(self):
        doc = fixture()
        study(doc)["counts"][0]["per"] = []
        self.assert_error(doc, "count_scope")

    def test_total_cannot_have_denominator(self):
        doc = fixture()
        study(doc)["counts"][0]["scope"]["value"] = "total"
        self.assert_error(doc, "count_scope")

    def test_denominator_kind_matches_scope(self):
        doc = fixture()
        study(doc)["counts"][0]["scope"]["value"] = "per_unit"
        self.assert_error(doc, "reference")

    def test_group_specific_counts_preserve_unequal_sizes(self):
        doc = fixture("mouse_knockout_mating")
        doc["source"]["text"] += " Correction: 8 knockout females and 6 wild-type females in total."
        counts = study(doc)["counts"]
        counts.append(copy.deepcopy(counts[0]))
        for c, n, level in zip(counts, [8, 6], ["knockout", "wild-type"]):
            c["id"] = "count_" + str(n)
            c["amount"] = fact(n, f"{n} {level} females")
            c["scope"] = fact("total", "in total")
            c["per"] = []
            c["at_levels"] = [{"factor": fact("genotype", "genotype"), "level": fact(level, level)}]
        self.assertTrue(validate(doc)["valid"], validate(doc)["errors"])
        counts[1]["at_levels"][0]["level"] = fact("male", "male")
        self.assert_error(doc, "count_level")

    def test_interaction_requires_two_distinct_factors(self):
        doc = fixture()
        study(doc)["analysis"]["goals"][0]["goal"]["value"] = "interaction"
        self.assert_error(doc, "goal_terms")

    def test_time_course_requires_time_term(self):
        doc = fixture()
        study(doc)["analysis"]["goals"][0]["goal"]["value"] = "time_course"
        self.assert_error(doc, "goal_terms")

    def test_trend_requires_numeric_factor(self):
        doc = fixture()
        study(doc)["analysis"]["goals"][0]["goal"]["value"] = "trend"
        study(doc)["factors"][0]["scale"]["value"] = "categorical"
        self.assert_error(doc, "goal_terms")

    def test_missing_pointer_must_resolve_to_unknown(self):
        doc = fixture()
        study(doc)["missing"] = [{"path": "/factors/0/name", "question": "What factor?"}]
        self.assert_error(doc, "missing_not_empty")
        study(doc)["missing"][0]["path"] = "/made_up"
        self.assert_error(doc, "missing_pointer")

    def test_ambiguity_must_link_real_readings(self):
        doc = fixture("ambiguous_nitrogen")
        doc["ambiguities"][0]["alternatives"][1] = "missing_reading"
        self.assert_error(doc, "ambiguity_references")

    def test_two_readings_require_clarification(self):
        doc = fixture("ambiguous_nitrogen")
        doc["ambiguities"] = []
        self.assert_error(doc, "missing_ambiguity")

    def test_identical_readings_are_not_alternatives(self):
        doc = fixture("ambiguous_nitrogen")
        doc["readings"][1]["study"] = copy.deepcopy(study(doc))
        self.assert_error(doc, "duplicate_reading")

    def test_population_and_same_stage_line_count_agree(self):
        doc = fixture("sorghum_explicit_selfing")
        doc["source"]["text"] += " 21 lines."
        study(doc)["population"]["n_lines"] = fact(21, "21 lines")
        self.assert_error(doc, "line_count")

    def test_generation_meaning_is_not_silently_assumed(self):
        doc = fixture("sorghum_inbreeding")
        study(doc)["population"]["generation_basis"] = {"value": None, "status": "not_stated", "evidence": []}
        self.assert_review(doc, "generation_basis")

    def test_unknown_stages_do_not_prove_counts_describe_same_population(self):
        doc = fixture("sorghum_explicit_selfing")
        doc["source"]["text"] += " Another population has 21 lines."
        s = study(doc)
        unknown = {"value": None, "status": "not_stated", "evidence": []}
        s["population"]["stage"] = copy.deepcopy(unknown)
        s["counts"][0]["stage"] = copy.deepcopy(unknown)
        s["counts"][0]["amount"] = fact(21, "21 lines")
        self.assertTrue(validate(doc)["valid"], validate(doc)["errors"])

    def test_probability_range(self):
        doc = fixture()
        doc["source"]["text"] += " Target power is 80%."
        empty = {"value": None, "status": "not_stated", "evidence": []}
        study(doc)["power_inputs"] = [{"id": "power", "name": fact("target_power", "Target power"), "amount": fact(80, "80%"), "unit": copy.deepcopy(empty), "scope": copy.deepcopy(empty)}]
        self.assert_error(doc, "probability_range")
        study(doc)["power_inputs"][0]["amount"]["value"] = 0.8
        self.assert_error(doc, "number_not_supported")

    def test_checker_does_not_claim_semantic_entailment(self):
        doc = fixture("mouse_knockout_mating")
        # Wrong interpretation with real evidence can be structurally legal.
        # A human/model-evaluation oracle must catch this; quote checking cannot.
        study(doc)["factors"][0]["role"]["value"] = "measured"
        self.assertTrue(validate(doc)["valid"])

    def test_validation_does_not_mutate_input(self):
        doc = fixture()
        before = copy.deepcopy(doc)
        validate(doc)
        self.assertEqual(doc, before)

    def test_schema_has_no_external_references(self):
        def walk(x):
            if isinstance(x, dict):
                if "$ref" in x:
                    self.assertTrue(x["$ref"].startswith("#/$defs/"))
                for child in x.values():
                    walk(child)
            elif isinstance(x, list):
                for child in x:
                    walk(child)
        walk(read_json(SCHEMA_PATH))

    def test_cli_exit_codes_and_read_only_behavior(self):
        with tempfile.TemporaryDirectory(prefix="reading_v0.1.0_local_") as directory:
            p = Path(directory) / "input.json"
            p.write_text(json.dumps(fixture("sorghum_inbreeding")), encoding="utf-8")
            before = p.read_bytes()
            for strict, expected in ((False, 0), (True, 2)):
                command = [sys.executable, str(ROOT / "validate.py"), str(p)]
                if strict:
                    command.append("--strict")
                result = subprocess.run(command, capture_output=True, text=True)
                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertTrue(json.loads(result.stdout)["valid"])
            self.assertEqual(p.read_bytes(), before)
            self.assertEqual([x.name for x in Path(directory).iterdir()], ["input.json"])

    def test_cli_rejects_malformed_duplicate_and_nonfinite_json(self):
        with tempfile.TemporaryDirectory(prefix="reading_v0.1.0_local_") as directory:
            for i, text in enumerate(('{', '{"a": 1, "a": 2}', '{"x": NaN}')):
                with self.subTest(text=text):
                    p = Path(directory) / f"invalid_{i}.json"
                    p.write_text(text)
                    result = subprocess.run([sys.executable, str(ROOT / "validate.py"), str(p)], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(json.loads(result.stdout)["errors"][0]["code"], "input")


if __name__ == "__main__":
    unittest.main()
