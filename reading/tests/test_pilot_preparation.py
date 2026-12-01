"""Preparation plumbing and failure gates; no GPU, model or split discovery."""
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pilot"))
import pilot_support as support
import measure_pilot_tokens as tokens
import dry_run
from schema_probes import build_probes, check_probes, walk
from jsonschema import Draft202012Validator


class CharTokenizer:
    """Test double only: deterministic framing, never a claimed model count."""
    def encode(self, text, add_special_tokens=False):
        return list(text.encode())

    def apply_chat_template(self, msgs, tokenize=False, add_generation_prompt=False):
        text = "".join("[" + m["role"] + "]" + m["content"] + "!" for m in msgs)
        if add_generation_prompt:
            text += "[assistant]"
        return self.encode(text) if tokenize else text


class PreparationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = support.read_json(support.SCHEMA)
        cls.probes = build_probes(cls.schema)
        cls.fixtures = support.fixtures()

    def test_selection_is_exactly_two_dev_questions_with_hashes(self):
        rows = support.questions()
        self.assertEqual({r["id"] for r in rows}, {"pq_0066", "pq_1486"})
        self.assertTrue(all(r["split"] == "dev" and support.digest(r["prompt"]) == r["prompt_sha256"] for r in rows))
        self.assertTrue(all("expected_spec" not in r and "paper_design" not in r for r in rows))

    def test_changed_or_expanded_selection_is_rejected(self):
        data = support.read_json(support.SELECTION)
        for alteration in ("extra", "split", "text"):
            modified = copy.deepcopy(data)
            if alteration == "extra": modified["questions"].append(modified["questions"][0])
            elif alteration == "split": modified["questions"][0]["split"] = "train"
            else: modified["questions"][0]["prompt"] += " altered"
            with self.subTest(alteration=alteration), patch.object(support, "read_json", return_value=modified):
                with self.assertRaises(ValueError): support.questions()

    def test_twelve_fixtures_are_012_with_exact_expansion(self):
        self.assertEqual(len(self.fixtures), 12)
        for f in self.fixtures:
            self.assertEqual(f["compact"]["v"], "0.1.2")
            self.assertEqual(support.expand(f["compact"], f["source"]), f["full"])

    def test_teacher_messages_use_only_two_public_shots_and_question(self):
        q = support.questions()[0]
        msgs = support.messages(q["prompt"], shots=True)
        self.assertEqual([m["role"] for m in msgs], ["system", "user", "assistant", "user", "assistant", "user"])
        self.assertEqual(msgs[-1]["content"], q["prompt"])
        self.assertEqual(msgs[0]["content"], support.PROMPT.read_text())

    def test_chat_counts_include_generation_and_training_end_framing(self):
        tok = CharTokenizer()
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}]
        row = support.chat_counts(tok, msgs, "a")
        self.assertEqual(row["input_tokens"], len("[system]s![user]q![assistant]"))
        self.assertEqual(row["training_tokens"], len("[system]s![user]q![assistant]a!"))
        self.assertEqual(row["training_framing_tokens"], row["training_tokens"] - 3)

    def test_different_tokenization_paths_fail(self):
        class Inconsistent(CharTokenizer):
            def apply_chat_template(self, msgs, tokenize=False, **kwargs):
                return [999] if tokenize else super().apply_chat_template(msgs, **kwargs)
        with self.assertRaisesRegex(ValueError, "differs"):
            support.chat_counts(Inconsistent(), [{"role": "user", "content": "q"}])

    def test_chat_template_accepts_transformers_mapping_return(self):
        class MappingTokenizer(CharTokenizer):
            def apply_chat_template(self, msgs, tokenize=False, **kwargs):
                value = super().apply_chat_template(msgs, tokenize=tokenize, **kwargs)
                return {"input_ids": value} if tokenize else value
        msgs = [{"role": "user", "content": "q"}]
        self.assertEqual(support.chat_counts(MappingTokenizer(), msgs), support.chat_counts(CharTokenizer(), msgs))

    def test_budget_overrun_is_reported_not_truncated(self):
        result = tokens.measure(CharTokenizer())
        self.assertFalse(result["passed"])
        self.assertGreater(result["prompt_tokens"], 512)
        self.assertEqual(len(result["rows"]), 12)
        self.assertTrue(any(r["training_tokens"] > 2048 for r in result["rows"]))

    def test_schema_counts_and_each_union_branch(self):
        counts = {k: sum(k in s for _, s in walk(self.schema)) for k in ("oneOf", "$ref", "pattern")}
        self.assertEqual(counts, {"oneOf": 23, "$ref": 125, "pattern": 14})
        self.assertEqual(sum(p["feature"] == "oneOf" and p["expected"] for p in self.probes), 46)
        self.assertEqual(sum(p["feature"] == "$ref" for p in self.probes), 125)
        self.assertEqual(sum(p["feature"] == "pattern" for p in self.probes), 28)

    def test_every_probe_has_independently_valid_expectation(self):
        results = check_probes(self.probes, lambda s, text: Draft202012Validator(s).is_valid(json.loads(text)))
        self.assertTrue(all(r["passed"] for r in results))
        self.assertEqual(len(results), len(self.probes))

    def test_weakened_decoder_and_exceptions_cannot_pass(self):
        results = check_probes(self.probes, lambda s, text: True)
        self.assertTrue(any(not r["passed"] for r in results))
        self.assertTrue(any(r["feature"] == "uniqueItems" and not r["passed"] for r in results))
        def broken(s, text): raise RuntimeError("compile failed")
        results = check_probes(self.probes[:2], broken)
        self.assertTrue(all(not r["passed"] and "error" in r for r in results))

    def test_no_schema_mutation_during_probe_construction(self):
        original = copy.deepcopy(self.schema)
        build_probes(self.schema)
        self.assertEqual(self.schema, original)

    def test_all_artifact_names_carry_version_and_run_id(self):
        self.assertEqual(support.artifact(Path("/tmp"), "tokens", "1234").name, "tokens_v0.1.2_prep1_1234.json")
        for value in ("../x", "a/b", "", "a b"):
            with self.assertRaises(ValueError): support.run_tag(value)

    def test_exclusive_writes_do_not_overwrite(self):
        with tempfile.TemporaryDirectory(prefix="reading_prep_test_") as tmp:
            p = support.artifact(tmp, "report", "test01")
            support.write_json(p, {"old": True})
            before = p.read_bytes()
            with self.assertRaises(FileExistsError): support.write_json(p, {"new": True})
            self.assertEqual(p.read_bytes(), before)

    def test_mismatch_report_and_duplicate_run_refusal(self):
        with tempfile.TemporaryDirectory(prefix="reading_prep_test_") as tmp:
            argv = ["--out-root", tmp, "--run-id", "test01", "--pack-root", tmp]
            with redirect_stdout(io.StringIO()): self.assertEqual(tokens.main(argv), 2)
            directory = support.run_directory(tmp, "test01")
            p = support.artifact(directory, "tokens", "test01")
            report = support.read_json(p)
            self.assertFalse(report["passed"])
            self.assertIn("exactly one", report["error"])
            before = p.read_bytes()
            with self.assertRaises(FileExistsError): tokens.main(argv)
            self.assertEqual(p.read_bytes(), before)

    def test_tokenizer_manifest_retains_original_hashes_and_pins_template(self):
        old = support.read_json(ROOT / "reports/tokenizer_v0.1.1_local_dOHwCWlC.json")
        new = support.read_json(support.TOKENIZER_MANIFEST)
        for name in ("hf/tokenizer.json", "hf/tokenizer_config.json"):
            self.assertEqual(new["files"][name]["sha256"], old["files"][name]["sha256"])
        self.assertEqual(len(new["files"]["hf/chat_template.jinja"]["sha256"]), 64)

    def test_wrong_tokenizer_hashes_are_not_accepted(self):
        with tempfile.TemporaryDirectory(prefix="reading_prep_test_") as tmp:
            for name in ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja"):
                Path(tmp, name).write_text("tampered")
            report = support.fingerprint_tokenizer(tmp)
            self.assertFalse(report["matches"])
            self.assertTrue(all(not f["matches"] for f in report["files"].values()))

    def test_failed_token_gate_cannot_start_dry_run(self):
        with tempfile.TemporaryDirectory(prefix="reading_prep_test_") as tmp:
            directory = support.run_directory(tmp, "test02")
            directory.mkdir()
            support.write_json(support.artifact(directory, "tokens", "test02"), {"passed": False, "run_id": "test02"})
            with redirect_stdout(io.StringIO()):
                self.assertEqual(dry_run.main(["--out-root", tmp, "--run-id", "test02"]), 2)
            report = support.read_json(support.artifact(directory, "dryrun", "test02"))
            self.assertFalse(report["generation_started"])
            self.assertFalse(report["technical_pass"])
            self.assertFalse(report["pilot_authorized"])
            self.assertIn("Token gate", report["error"])

    def test_changed_inputs_block_before_importing_model(self):
        with tempfile.TemporaryDirectory(prefix="reading_prep_test_") as tmp:
            support.write_json(support.artifact(tmp, "tokens", "test03"), {"passed": True, "run_id": "test03", "input_sha256": {}})
            with self.assertRaisesRegex(ValueError, "Inputs changed"):
                dry_run.run(Path(tmp), "test03", {})

    def test_valid_flagged_answer_is_never_human_approved(self):
        f = next(f for f in self.fixtures if f["name"] == "implied_pair")
        # Use a constant count so this test checks approval rather than token budgets.
        with patch.object(dry_run, "count", return_value=100):
            result = dry_run.evaluate_answer(support.dumps(f["compact"]), f["source"], "stop", CharTokenizer())
        self.assertTrue(result["technical_pass"])
        self.assertTrue(result["review_required"])
        self.assertEqual(result["human_review"]["status"], "pending")
        self.assertIsNone(result["human_review"]["decision"])

    def test_truncated_or_oversize_valid_answer_fails(self):
        f = self.fixtures[0]
        for reason, size in (("length", 100), ("stop", 701)):
            with patch.object(dry_run, "count", return_value=size):
                result = dry_run.evaluate_answer(support.dumps(f["compact"]), f["source"], reason, CharTokenizer())
            self.assertTrue(result["full_valid"])
            self.assertFalse(result["technical_pass"])

    def test_raw_json_is_not_repaired_or_extracted(self):
        f = self.fixtures[0]
        for raw in ("```json\n" + support.dumps(f["compact"]) + "\n```", '{"v":"0.1.2","v":"0.1.2"}', '{"v":NaN}'):
            result = dry_run.evaluate_answer(raw, f["source"], "stop", CharTokenizer())
            self.assertFalse(result["raw_json_valid"])
            self.assertFalse(result["technical_pass"])

    def test_bad_numeric_evidence_fails_generated_output_validation(self):
        doc = {"v": "0.1.2", "r": [{"id": "r1", "study": {"counts": [{"id": "n", "amount": {"v": 7, "e": "plots"}}]}}]}
        result = dry_run.evaluate_answer(support.dumps(doc), {"id": "q", "text": "plots"}, "stop", CharTokenizer())
        self.assertTrue(result["compact_schema_valid"])
        self.assertFalse(result["full_valid"])
        self.assertIn("number_without_evidence", result["error"])


if __name__ == "__main__":
    unittest.main()
