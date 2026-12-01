#!/usr/bin/env python3
"""Count the frozen prompt, real chat framing and seventeen diagnostic fixtures and three teaching examples, offline."""
import argparse
import csv
from pathlib import Path
import traceback

from support_prep4 import (VERSION, PREP, PROMPT, artifact, chat_counts, count, dumps,
    fixtures, teaching_examples, input_hashes, load_tokenizer, messages, offline, p95, questions,
    run_directory, tokenizer_candidates, versions, write_json)


def measure(tok):
    rows = []
    prompt_tokens = count(tok, PROMPT.read_text(encoding="utf-8"))
    for f in fixtures() + teaching_examples():
        question, answer = f["source"]["text"], dumps(f["compact"])
        row = {"example": f["name"], "question_tokens": count(tok, question),
               "compact_tokens": count(tok, answer), "full_tokens": count(tok, dumps(f["full"])),
               **chat_counts(tok, messages(question), answer)}
        row["training_budget_pass"] = (prompt_tokens <= 512 and row["question_tokens"] <= 384
            and row["compact_tokens"] <= 1024 and row["training_framing_tokens"] <= 64 and row["training_tokens"] <= 2048)
        rows.append(row)
    dev = [{"id": q["id"], "question_tokens": count(tok, q["prompt"]),
            "student": chat_counts(tok, messages(q["prompt"])),
            "teacher_messages_with_r3_tokenizer": chat_counts(tok, messages(q["prompt"], shots=True))} for q in questions()]
    outputs = [r["compact_tokens"] for r in rows]
    gates = {"prompt_le_512": prompt_tokens <= 512,
             "all_fixture_training_budgets": all(r["training_budget_pass"] for r in rows),
             "fixture_p95_output_le_640": p95(outputs) <= 640,
             "all_fixture_outputs_le_700": max(outputs) <= 700,
             "dev_questions_le_384": all(r["question_tokens"] <= 384 for r in dev)}
    return {"prompt_tokens": prompt_tokens, "rows": rows, "dev_questions": dev, "teaching_examples_included": True,
            "fixture_output_p95": p95(outputs), "gates": gates, "passed": all(gates.values()),
            "method": "Exact encode(add_special_tokens=False), minified JSON; actual apply_chat_template. Framing is total minus separately counted content, including assistant stop framing for training. Teacher messages counted here with r3 only; teacher-native counts are checked separately in the dry run."}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-root", type=Path, required=True)
    p.add_argument("--run-id", required=True)
    p.add_argument("--r3-tokenizer-dir", type=Path)
    p.add_argument("--pack-root", type=Path, default=Path("/gpfs_common/share01/maize/ntanduk/intent_pack"))
    a = p.parse_args(argv)
    directory = run_directory(a.out_root, a.run_id)
    # A fresh directory is the reservation; a repeat is refused; any future run needs explicit authorization and a new ID.
    directory.mkdir(parents=True, exist_ok=False)
    report = {"schema_version": VERSION, "preparation_version": PREP, "run_id": a.run_id,
              "passed": False, "versions": versions(), "pilot_authorized": False}
    try:
        offline()
        report["input_sha256"] = input_hashes()
        report["tokenizer_candidates"] = tokenizer_candidates(a.r3_tokenizer_dir, a.pack_root)
        matching = [c for c in report["tokenizer_candidates"] if c["matches"]]
        if len(matching) != 1:
            raise ValueError(f"Expected exactly one matching tokenizer package; found {len(matching)}. Inspect candidate hashes and use --r3-tokenizer-dir to select one explicitly.")
        report["tokenizer"] = matching[0]
        tok, template = load_tokenizer(matching[0]["path"])
        if template["chat_template_sha256"] != matching[0]["files"]["chat_template.jinja"]["expected_sha256"]:
            raise ValueError("Loaded chat template differs from the pinned r3 template")
        report["tokenizer"].update(template)
        report.update(measure(tok))
        with artifact(directory, "tokens", a.run_id, "csv").open("x", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(report["rows"][0]))
            writer.writeheader()
            writer.writerows(report["rows"])
    except Exception as exc:
        report.update({"passed": False, "error": str(exc), "traceback": traceback.format_exc()})
    target = artifact(directory, "tokens", a.run_id)
    write_json(target, report)
    print(dumps({"token_measurement_passed": report["passed"], "report": str(target)}), flush=True)
    return 0 if report["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
