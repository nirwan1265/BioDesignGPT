"""Round 5: give earlier mapping questions a population block.

Labels from rounds 1-4 have no population. A mapping or prediction question (qtl_mapping, association,
genomic_prediction) that states a number may state its population size, so build_sets leaves those labels out
under v5. This relabels exactly those questions blind with the v5 instructions and keeps a new label only when
it passes common.check and keeps the old goal. Rows are written in the generated-row format (kept, label,
pair_id, source_id), so build_sets reads them like generated questions and the train/held-out split is unchanged.
    python intent/relabel_population.py --role train --out intent/generated [--backend fake]
Output: intent/generated/repop5_<role>_relabel_<tag>.jsonl, never overwritten.
"""
import argparse, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import build_sets  # noqa: E402
from generate_variants import Fake, Teacher  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
MAPPING = ("qtl_mapping", "association", "genomic_prediction")


def old_rows(role):
    """The earlier-round rows build_sets drops under v5 for this role (same inputs and the same test)."""
    labels = os.path.join(HERE, "labels", f"{role}.jsonl")
    rows = build_sets.paper(labels, role)
    pats = (["generated/variants_train_train_*.jsonl", "generated/seeded_train_train_*.jsonl", "generated/confusable_train_train_*.jsonl",
             "generated/confusable4_train_train_*.jsonl"] if role == "train" else
            ["generated/variants_dev_dev_*.jsonl", "generated/seeded_dev_dev_*.jsonl", "generated/confusable_dev_dev_*.jsonl",
             "generated/confusable4_dev_dev_*.jsonl"])
    g, _ = build_sets.generated([build_sets.newest(p) for p in pats], role)
    return [r for r in rows + g if r["gold"].get("analysis_goal") in MAPPING and build_sets._NUMBER.search(r["question"])]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", required=True, choices=["train", "dev"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--backend", default="vllm", choices=["vllm", "fake"])
    ap.add_argument("--model", default=os.environ.get("TEACHER", "Qwen/Qwen2.5-32B-Instruct"))
    ap.add_argument("--tp", type=int, default=1)
    ap.add_argument("--tag", default=None)
    a = ap.parse_args()
    assert common.INSTRUCTIONS_VERSION == "v5", common.INSTRUCTIONS_VERSION
    rows = old_rows(a.role)
    be = Fake() if a.backend == "fake" else Teacher(a.model, a.tp)
    labels = [common.parse(x) for x in be.label([r["question"] for r in rows])]
    out = os.path.join(a.out, f"repop5_{a.role}_relabel_{a.tag or common.run_tag()}.jsonl")
    kept = 0
    with common.new_file(out) as fh:
        for r, lb in zip(rows, labels):
            probs = common.check(lb, r["question"]) if isinstance(lb, dict) else ["no label"]
            ok = not probs and lb.get("analysis_goal") == r["gold"]["analysis_goal"] and not common.trait_as_factor(lb)
            why = "; ".join(probs) if probs else ("" if ok else f"goal {lb.get('analysis_goal')} != {r['gold']['analysis_goal']}")
            kept += ok
            fh.write(json.dumps({"id": f"repop5_{r['id']}", "source_id": r.get("source_id") or r["id"], "role": a.role,
                                 "pair_id": r.get("group") or r["id"], "target_goal": r["gold"]["analysis_goal"],
                                 "intent_key": "repop5", "question": r["question"], "label": lb, "kept": ok, "why": why},
                                ensure_ascii=False) + "\n")
    print(f"{a.role}: {len(rows)} earlier mapping questions relabelled with v5, kept {kept} -> {out}")


if __name__ == "__main__":
    main()
