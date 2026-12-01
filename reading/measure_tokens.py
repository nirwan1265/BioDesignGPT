#!/usr/bin/env python3
"""Measure the eight public fixtures with an explicit local tokenizer, offline."""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

from tokenizers import Tokenizer
from codec import compact, expand
from validate import read_json

ROOT = Path(__file__).parent
EXAMPLES = ("ambiguous_nitrogen", "mouse_knockout_mating", "nested_repeated_units",
            "nitrogen_efficiency", "nitrogen_rate", "sorghum_explicit_selfing",
            "sorghum_inbreeding", "unnamed_levels")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tokenizer", type=Path, required=True)
    p.add_argument("--tokenizer-manifest", type=Path, required=True)
    p.add_argument("--outdir", type=Path, required=True)
    p.add_argument("--run-id", required=True, help="SLURM job ID or unique local run ID")
    args = p.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.run_id):
        p.error("run-id must contain letters, digits, underscores or hyphens")
    meta = read_json(args.tokenizer_manifest)
    checksum = hashlib.sha256(args.tokenizer.read_bytes()).hexdigest()
    if checksum != meta["files"]["hf/tokenizer.json"]["sha256"]:
        p.error("tokenizer does not match the supplied manifest checksum")
    tokenizer = Tokenizer.from_file(str(args.tokenizer))
    def count(text):
        return len(tokenizer.encode(text, add_special_tokens=False).ids)
    def serialized(obj):
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    rows = []
    hashes = {}
    for name in EXAMPLES:
        path = ROOT / "examples" / (name + ".json")
        original = read_json(path)
        small = compact(original)
        full = expand(small, original["source"])
        rows.append({"example": name, "question_chars": len(original["source"]["text"]),
                     "question_tokens": count(original["source"]["text"]),
                     "full_0_1_0_tokens": count(serialized(original)),
                     "full_0_1_1_tokens": count(serialized(full)),
                     "compact_tokens": count(serialized(small))})
        hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    prompt = (ROOT / "PROMPT_PROPOSAL.txt").read_text()
    report = {"schema_version": "0.1.1", "run_id": args.run_id,
              "tokenizer": {"repo": meta["repo"], "revision": meta["revision"], "sha256": checksum},
              "method": "Minified UTF-8 JSON, ensure_ascii=False, add_special_tokens=False; outputs only. Source is supplied by the caller for compact expansion.",
              "prompt_proposal_tokens": count(prompt), "prompt_proposal_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
              "fixture_sha256": hashes, "rows": rows}
    args.outdir.mkdir(parents=True, exist_ok=True)
    base = "tokens_v0.1.1_" + args.run_id
    jp, cp = args.outdir / (base + ".json"), args.outdir / (base + ".csv")
    if jp.exists() or cp.exists():
        raise SystemExit("Output exists; use a new version/run ID. Files are never overwritten.")
    with jp.open("x") as f:
        json.dump(report, f, indent=2); f.write("\n")
    with cp.open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
