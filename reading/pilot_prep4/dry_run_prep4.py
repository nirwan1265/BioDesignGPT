#!/usr/bin/env python3
"""Gate the frozen schema, then generate exactly six dev answers. No pilot loop."""
import argparse
import importlib.metadata
from pathlib import Path
import time
import traceback
import warnings
import copy

from jsonschema import Draft202012Validator
from support_prep4 import (VERSION, PREP, SCHEMA, SELECTION, SHOTS, TEACHER, EXPECTED, artifact,
    chat_counts, count, dumps, fingerprint_tokenizer, input_hashes, load_tokenizer,
    messages, offline, p95, questions, run_directory, sha, versions, write_json, fixtures)
from decoder_profile_v014 import DECODER, PROFILE
from schema_probes_prep4 import build_probes, check_probes, walk
from validate import read_json, _unique_object
from codec_v014 import preflight
import json


def evaluate_answer(text, source, finish_reason, r3_tok):
    """Score raw output; never extract fences, repair JSON, or waive review flags."""
    result = {"raw_json_valid": False, "compact_schema_valid": False,
              "full_valid": False, "canonical_pass": False, "review_required": True, "technical_pass": False,
              "finish_reason": finish_reason, "r3_raw_output_tokens": count(r3_tok, text),
              "length_check_basis": "r3_minified_output_tokens", "compact_size_pass": False,
              "human_review": {"status": "pending", "reviewer": None, "decision": None}}
    try:
        def bad_constant(value):
            raise ValueError("nonfinite JSON: " + value)
        c = json.loads(text, object_pairs_hook=_unique_object, parse_constant=bad_constant)
        result["raw_json_valid"] = True
        errors = list(Draft202012Validator(read_json(SCHEMA)).iter_errors(c))
        result["canonical_errors"] = [{"path": list(e.absolute_path), "validator": e.validator,
                                        "message": e.message} for e in errors]
        if errors:
            raise ValueError("Canonical compact validation failed: " + errors[0].message)
        result["compact_schema_valid"] = True
        result["r3_minified_output_tokens"] = count(r3_tok, dumps(c))
        result["compact_size_pass"] = result["r3_minified_output_tokens"] <= 700
        checked = preflight(c, source)
        result.update({"full": checked.pop("reading"), "validation": checked,
                       "mechanically_valid": checked["valid"],
                       "full_valid": checked["canonical_pass"],
                       "canonical_pass": checked["canonical_pass"] and finish_reason == "stop",
                       "review_required": checked["review_required"]})
        result["technical_pass"] = result["canonical_pass"] and result["compact_size_pass"]
    except Exception as exc:
        result["error"] = str(exc)
    # Technical pass does not mean correct extraction, human acceptance or permission.
    return result


def post_generation_checks(r3_tok, decoder_accepts=None):
    """Counterexamples must fail the actual raw-answer validation path.

    Decoder acceptance is recorded as a limitation, never as enforcement success.
    These hand-authored mutations are diagnostics, not generated or accepted labels.
    """
    f = next(f for f in fixtures() if f["name"] == "ambiguous_nitrogen")
    rows = []
    for identifier in ("r1", "r2"):
        document = copy.deepcopy(f["compact"])
        document["a"][0]["alternatives"] = [identifier, identifier]
        text = dumps(document)
        result = evaluate_answer(text, f["source"], "stop", r3_tok)
        rejected = (not result["compact_schema_valid"] and not result["technical_pass"]
                    and any(e["validator"] == "uniqueItems" and e["path"] == ["a", 0, "alternatives"]
                            for e in result.get("canonical_errors", [])))
        rows.append({"name": "duplicate_alternatives_" + identifier, "raw": text,
                     "classification": "mandatory_post_generation", "decoder_enforced": False,
                     "decoder_accepted": decoder_accepts(text) if decoder_accepts else None,
                     "post_generation_rejected": rejected, "canonical_errors": result.get("canonical_errors", [])})
    return rows


def accept_complete(backend, schema, text, eos):
    from vllm.v1.structured_output.backend_types import StructuredOutputOptions
    grammar = backend.compile_grammar(StructuredOutputOptions.JSON, dumps(schema), stop_token_ids={eos})
    matcher = grammar.matcher
    return matcher.accept_string(text) and matcher.accept_token(eos) and matcher.is_terminated()


def mask_probe(backend, schema, text, tok):
    """Verify real next-token masks agree with acceptance, including final EOS."""
    from vllm.v1.structured_output.backend_types import StructuredOutputOptions
    eos = tok.eos_token_id
    grammar = backend.compile_grammar(StructuredOutputOptions.JSON, dumps(schema), stop_token_ids={eos})
    mask = backend.allocate_token_bitmask(1)
    tokens = tok.encode(text, add_special_tokens=False) + [eos]
    for i, token in enumerate(tokens):
        grammar.fill_bitmask(mask, 0)
        allowed = bool((int(mask[0, token // 32].item()) & 0xffffffff) & (1 << (token % 32)))
        accepted = bool(grammar.matcher.accept_token(token))
        if allowed != accepted:
            return {"consistent": False, "position": i, "allowed": allowed, "accepted": accepted}
        if not accepted:
            return {"consistent": True, "accepted": False, "rejected_at": i, "checked_tokens": i + 1}
    return {"consistent": True, "accepted": bool(grammar.matcher.is_terminated()), "checked_tokens": len(tokens)}


def teacher_input_checks(tok):
    rows = []
    for q in questions():
        msgs = messages(q["prompt"], shots=True)
        counts = chat_counts(tok, msgs)
        instruction_tokens = sum(count(tok, m["content"]) for m in msgs[:-1])
        row = {"id": q["id"], "messages": msgs, **counts,
               "instructions_and_shots_tokens": instruction_tokens,
               "question_tokens": count(tok, q["prompt"])}
        row["passed"] = (instruction_tokens <= 5000 and row["question_tokens"] <= 512
                         and row["input_tokens"] + 1536 <= 8192)
        rows.append(row)
    return rows


def run(directory, run_id, report):
    offline()
    token_report = read_json(artifact(directory, "tokens", run_id))
    if not token_report.get("passed") or token_report.get("run_id") != run_id:
        raise ValueError("Token gate has not passed for this run")
    report["input_sha256"] = input_hashes()
    if token_report["input_sha256"] != report["input_sha256"]:
        raise ValueError("Inputs changed since token measurement; use a fresh run")
    report["token_report_sha256"] = sha(artifact(directory, "tokens", run_id))
    r3_path = token_report["tokenizer"]["path"]
    if not fingerprint_tokenizer(r3_path)["matches"]:
        raise ValueError("r3 tokenizer changed after measurement")
    r3_tok, template = load_tokenizer(r3_path)
    if template["chat_template_sha256"] != token_report["tokenizer"]["chat_template_sha256"]:
        raise ValueError("r3 chat template changed after measurement")
    version = importlib.metadata.version("vllm")
    if version.split(".")[:2] != ["0", "33"]:
        raise ValueError(f"Expected vLLM 0.33.x, found {version}; review API compatibility first")

    from huggingface_hub import snapshot_download
    from transformers import AutoConfig
    from vllm import LLM, SamplingParams
    from vllm.config import StructuredOutputsConfig
    from vllm.engine.arg_utils import EngineArgs
    from vllm.sampling_params import StructuredOutputsParams
    from vllm.v1.structured_output.backend_xgrammar import (
        XgrammarBackend, has_xgrammar_unsupported_json_features)
    from vllm.v1.structured_output.backend_types import StructuredOutputOptions

    snapshot = Path(snapshot_download(TEACHER, local_files_only=True)).resolve()
    tok, teacher_template = load_tokenizer(snapshot)
    if tok.eos_token_id is None:
        raise ValueError("Teacher tokenizer lacks EOS")
    config = AutoConfig.from_pretrained(snapshot, local_files_only=True, trust_remote_code=False)
    report["teacher"] = {"repo": TEACHER, "snapshot": str(snapshot), "revision": snapshot.name,
                         "config_sha256": sha(snapshot / "config.json"), **teacher_template,
                         "tokenizer_sha256": sha(snapshot / "tokenizer.json"),
                         "tokenizer_config_sha256": sha(snapshot / "tokenizer_config.json")}
    inputs = teacher_input_checks(tok)
    write_json(artifact(directory, "teacher_inputs", run_id), inputs)
    if not all(row["passed"] for row in inputs):
        raise ValueError("Teacher-native token budgets failed")

    engine_kwargs = {"model": str(snapshot), "tokenizer": str(snapshot), "dtype": "bfloat16",
        "max_model_len": 8192, "max_num_seqs": 2, "tensor_parallel_size": 1,
        "gpu_memory_utilization": 0.90, "enforce_eager": True, "seed": 1265,
        "trust_remote_code": False, "generation_config": "vllm",
        "structured_outputs_config": {"backend": "xgrammar", "disable_any_whitespace": False}}
    report["engine_settings"] = engine_kwargs
    report["sampling_settings"] = {"temperature": 0.0, "max_tokens": 1536, "seed": 1265,
                                    "structured_outputs": "versioned 0.1.4 xgrammar-r1 decoder schema; canonical validation mandatory", "shots": list(SHOTS), "passes_per_question": 1}
    schema = read_json(DECODER)
    feature_counts = {k: sum(k in node for _, node in walk(schema)) for k in ("oneOf", "anyOf", "$ref", "pattern", "uniqueItems")}
    probes = build_probes(schema)
    # Instantiate the real backend before weights. The explicit projection has
    # already been hash-checked and reproduced from the canonical contract.
    vconfig = EngineArgs(**{**engine_kwargs, "structured_outputs_config":
        StructuredOutputsConfig(**engine_kwargs["structured_outputs_config"])}).create_engine_config()
    backend = XgrammarBackend(vconfig, tokenizer=tok, vocab_size=config.vocab_size)
    enforcement = {"canonical_schema_sha256": sha(SCHEMA), "decoder_schema_sha256": sha(DECODER),
                   "profile_sha256": sha(PROFILE), "policy": read_json(PROFILE)["policy"],
                   "backend": "xgrammar", "features": feature_counts,
                   "canonical_backend_declares_unsupported_features": has_xgrammar_unsupported_json_features(read_json(SCHEMA)),
                   "backend_declares_unsupported_features": has_xgrammar_unsupported_json_features(schema),
                   "compile_passed": False, "passed": False, "probes": [], "mask_probes": []}
    started = time.perf_counter()
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            backend.compile_grammar(StructuredOutputOptions.JSON, dumps(schema), stop_token_ids={tok.eos_token_id})
            enforcement["compile_passed"] = True
            enforcement["probes"] = check_probes(probes, lambda s, text: accept_complete(backend, s, text, tok.eos_token_id))
            enforcement["probe_categories"] = {
                category: {"total": sum(p["classification"] == category for p in enforcement["probes"]),
                           "passed": sum(p["classification"] == category and p["passed"] for p in enforcement["probes"])}
                for category in ("decoder_enforcement", "documented_decoder_narrowing")}
            enforcement["post_generation_checks"] = post_generation_checks(
                r3_tok, lambda text: accept_complete(backend, schema, text, tok.eos_token_id))
            for probe in probes:
                if probe["name"] in ("full/minimal", "full/unknown_key", "full/wrong_version"):
                    row = {"name": probe["name"], "expected": probe["expected"],
                           **mask_probe(backend, schema, probe["text"], tok)}
                    row["passed"] = row["consistent"] and row.get("accepted") == probe["expected"]
                    enforcement["mask_probes"].append(row)
            enforcement["passed"] = (not enforcement["backend_declares_unsupported_features"]
                and all(p["passed"] for p in enforcement["probes"])
                and len(enforcement["post_generation_checks"]) == 2
                and all(p["post_generation_rejected"] for p in enforcement["post_generation_checks"])
                and len(enforcement["mask_probes"]) == 3 and all(p["passed"] for p in enforcement["mask_probes"]))
        except Exception as exc:
            enforcement.update({"error": str(exc), "traceback": traceback.format_exc()})
        enforcement["python_warnings"] = [str(w.message) for w in seen]
    enforcement["seconds"] = time.perf_counter() - started
    write_json(artifact(directory, "enforcement", run_id), enforcement)
    report["enforcement_passed"] = enforcement["passed"]
    if not enforcement["passed"]:
        raise ValueError("Decoder or mandatory post-generation gate failed; no generation. Review enforcement JSON and SLURM logs. No undeclared constraint weakening is permitted.")

    llm = LLM(**engine_kwargs)
    # Verify the engine actually retained the requested backend.
    if llm.llm_engine.vllm_config.structured_outputs_config.backend != "xgrammar":
        raise ValueError("Engine did not retain the explicit xgrammar backend")
    params = SamplingParams(temperature=0.0, max_tokens=1536, seed=1265,
                           structured_outputs=StructuredOutputsParams(json=schema))
    report["generation_started"] = True
    generate_answers(llm, tok, params, inputs, directory, run_id, r3_tok, report)


def summarize_groups(answers):
    """Six fixed main cases: four canonical passes required, semantic bar separate."""
    groups = {}
    for group, ids in EXPECTED.items():
        rows = [a for a in answers if a["id"] in ids]
        if len({a["id"] for a in rows}) != len(rows):
            raise ValueError("Duplicate generated result; retries are forbidden")
        sizes = [a["r3_minified_output_tokens"] for a in rows if "r3_minified_output_tokens" in a]
        complete = len(rows) == len(ids)
        groups[group] = {
            "expected": len(ids), "attempted": len(rows), "missing_ids": [i for i in ids if not any(a["id"] == i for a in rows)],
            "raw_json_valid": sum(bool(a.get("raw_json_valid")) for a in rows),
            "schema_valid": sum(bool(a.get("compact_schema_valid")) for a in rows),
            "canonical_valid": sum(bool(a.get("canonical_pass")) for a in rows),
            "technical_pass_count": sum(bool(a.get("technical_pass")) for a in rows),
            "review_required_count": sum(bool(a.get("review_required", True)) for a in rows),
            "minified_token_p95": p95(sizes) if sizes else None,
            "size_distribution_complete": complete and len(sizes) == len(ids),
            "compact_size_gate": complete and len(sizes) == len(ids) and p95(sizes) <= 640 and max(sizes) <= 700,
            "human_review": "pending", "semantic_pass_count": None,
            "purpose": "six fresh development cases; not an independent test"}
        groups[group]["canonical_bar_met"] = complete and groups[group]["canonical_valid"] >= 4
        groups[group]["technical_pass"] = groups[group]["canonical_bar_met"] and groups[group]["compact_size_gate"]
    if any(a["id"] not in {i for ids in EXPECTED.values() for i in ids} for a in answers):
        raise ValueError("Unexpected question result")
    return groups


def generate_answers(llm, tok, params, inputs, directory, run_id, r3_tok, report):
    """One call per pinned question; failures are recorded, not retried or repaired."""
    selected = questions()
    if len(inputs) != len(selected) or [row['id'] for row in inputs] != [q['id'] for q in selected]:
        raise ValueError("Teacher inputs do not match the six pinned dev questions")
    answers = []
    report["answers"] = answers
    report["length_policy"] = {
        "teacher_generation_cap": 1536, "target_representation": "minified JSON, original key order and string contents",
        "r3_minified_per_answer_limit": 700, "r3_minified_group_p95_limit": 640,
        "raw_output_preserved": True, "student_serving_limit_proven": False,
        "disable_any_whitespace": False, "retries": 0}
    report["groups"] = summarize_groups(answers)
    for q, row in zip(selected, inputs):
        start = time.perf_counter()
        base = {"id": q["id"], "split": "dev", "evaluation_group": q["evaluation_group"],
                "source": {"id": q["id"], "text": q["prompt"]}}
        try:
            prompt = tok.apply_chat_template(row["messages"], tokenize=False, add_generation_prompt=True)
            outputs = llm.generate([prompt], params, use_tqdm=False)
            if len(outputs) != 1 or len(outputs[0].outputs) != 1:
                raise ValueError("Expected exactly one completion; no candidate selection permitted")
            output = outputs[0]
            completion = output.outputs[0]
        except Exception as exc:
            result = {**base, "elapsed_seconds": time.perf_counter() - start, "generation_error": str(exc),
                      "technical_pass": False, "review_required": True, "human_review": {"status": "pending"}}
            write_json(artifact(directory, q["id"] + "_result", run_id), result)
            answers.append(result)
            report["groups"] = summarize_groups(answers)
            raise  # Preserve partial results; no retry and no recovery loop after a generation error.
        elapsed = time.perf_counter() - start
        raw_path = artifact(directory, q["id"] + "_raw", run_id, "txt")
        with raw_path.open("x", encoding="utf-8") as f:
            f.write(completion.text)
        result = {**base, "elapsed_seconds": elapsed, "teacher_prompt_tokens": len(output.prompt_token_ids),
                  "teacher_output_tokens": len(completion.token_ids), "output_token_ids": list(completion.token_ids),
                  "stop_reason": completion.stop_reason,
                  **evaluate_answer(completion.text, base["source"], completion.finish_reason, r3_tok)}
        write_json(artifact(directory, q["id"] + "_result", run_id), result)
        answers.append({k: v for k, v in result.items() if k not in ("full", "validation", "output_token_ids")})
        report["groups"] = summarize_groups(answers)
    report["technical_pass"] = all(group["technical_pass"] for group in report["groups"].values())
    report["human_review"] = {"status": "pending", "primary_reviewer": "Nirwan Tandukar",
        "requirement": "Review all six original answers and every flag. At least 4/6 canonical passes AND 4/6 semantic acceptances; report intersection. No repairs count as acceptance."}
    report["canonical_bar_met"] = report["groups"]["main"]["canonical_bar_met"]
    report["stop_prompt_tuning"] = not report["canonical_bar_met"]
    report["first_fallback"] = "reduced_first_stage_reading"
    report["semantic_bar_met"] = None
    report["status"] = "technical_pass_human_review_pending" if report["technical_pass"] else "failed"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-root", type=Path, required=True)
    p.add_argument("--run-id", required=True)
    a = p.parse_args(argv)
    directory = run_directory(a.out_root, a.run_id)
    if not directory.is_dir():
        p.error("Run token measurement first")
    # Never resume a partial/failed dry run into old outputs.
    write_json(artifact(directory, "dryrun_started", a.run_id), {"run_id": a.run_id})
    report = {"schema_version": VERSION, "preparation_version": PREP, "run_id": a.run_id,
              "versions": versions(), "status": "failed", "technical_pass": False,
              "pilot_authorized": False, "generation_started": False, "selection_sha256": sha(SELECTION)}
    try:
        run(directory, a.run_id, report)
    except Exception as exc:
        report.update({"status": "failed", "technical_pass": False, "error": str(exc), "traceback": traceback.format_exc()})
    review = {"schema_version": VERSION, "preparation_version": PREP, "run_id": a.run_id,
              "reviewer": "Nirwan Tandukar", "answers": [
                  {"id": q["id"], "decision": "pending", "reason": ""} for q in questions()]}
    write_json(artifact(directory, "human_review_template", a.run_id), review)
    target = artifact(directory, "dryrun", a.run_id)
    write_json(target, report)
    print(dumps({"status": report["status"], "report": str(target), "pilot_authorized": False}), flush=True)
    return 0 if report["technical_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
