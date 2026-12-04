#!/usr/bin/env python3
"""Score an intent reader on a held-out set (intent/build_sets.py: eval_dev.jsonl, eval_test.jsonl).

Readers:
  --model M --adapter A     the student (LoRA) with vLLM, instructions only (as trained)
  --model M --shots         a model with the worked examples (e.g. the teacher as a reference)
  --rules TSV               today's rules (intent/rules_baseline.R on the same file): goals only
  --gold                    the gold labels themselves (sanity check: every score must be 1)

Scores (overall, and separately for paper and generated questions):
  goal accuracy, goal macro-F1, per-goal precision/recall, interaction precision/recall,
  full match (goal + factors and roles, common.same), labels passing common.check,
  minimal pairs: share of experiments whose every version got the right goal.

    python intent/eval_intent.py --set SETS/eval_test.jsonl --model Qwen/Qwen2.5-1.5B-Instruct --adapter WORK/adapter --out intent/results
    python intent/eval_intent.py --set SETS/eval_test.jsonl --rules intent/labels/rules_eval_test.tsv --out intent/results
"""
import argparse, csv, json, os, sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def scores(rows, preds):
    n = len(rows)
    gold_g = [r["gold"]["analysis_goal"] for r in rows]
    pred_g = [(p or {}).get("analysis_goal") for p in preds]
    acc = sum(a == b for a, b in zip(gold_g, pred_g)) / max(1, n)
    per = {}
    for g in sorted(set(gold_g)):
        tp = sum(a == g and b == g for a, b in zip(gold_g, pred_g))
        fp = sum(a != g and b == g for a, b in zip(gold_g, pred_g))
        fn = sum(a == g and b != g for a, b in zip(gold_g, pred_g))
        pr = tp / (tp + fp) if tp + fp else 0.0
        rc = tp / (tp + fn) if tp + fn else 0.0
        per[g] = {"n": gold_g.count(g), "precision": round(pr, 3), "recall": round(rc, 3), "f1": round(2 * pr * rc / (pr + rc), 3) if pr + rc else 0.0}
    macro = sum(v["f1"] for v in per.values()) / max(1, len(per))
    full = sum(common.same(p, r["gold"]) for r, p in zip(rows, preds)) / max(1, n)
    valid = sum(not common.check(p, r["question"]) for r, p in zip(rows, preds)) / max(1, n)
    groups = defaultdict(list)
    for r, a, b in zip(rows, gold_g, pred_g):
        groups[r["group"]].append(a == b)
    pairs = [all(v) for v in groups.values() if len(v) >= 2]
    # population (v5): over questions whose gold states a population, the share where founders n, individuals n,
    # generations n and mating type all equal the gold (each null when the gold's is null)
    def pop_key(x):
        x = (x or {}).get("population") or {}
        n = lambda k: (x.get(k) or {}).get("n") if isinstance(x.get(k), dict) else None
        m = x.get("mating") if isinstance(x.get("mating"), dict) else {}
        return (n("founders"), m.get("type"), n("generations"), n("individuals"))
    with_pop = [(r, p) for r, p in zip(rows, preds) if r["gold"].get("population")]
    pop = round(sum(pop_key(p) == pop_key(r["gold"]) for r, p in with_pop) / len(with_pop), 3) if with_pop else None
    return {"n": n, "goal_accuracy": round(acc, 3), "goal_macro_f1": round(macro, 3), "full_match": round(full, 3),
            "population_match": pop, "population_n": len(with_pop),
            "valid_labels": round(valid, 3), "minimal_pairs": len(pairs), "minimal_pairs_all_right": round(sum(pairs) / len(pairs), 3) if pairs else None,
            "interaction": per.get("interaction"), "per_goal": per}


def rules_preds(rows, tsv):
    by = {}
    with open(tsv, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            by[r["id"]] = r
    out = []
    for r in rows:
        x = by.get(r["id"], {})
        out.append({"analysis_goal": x.get("rules_goal_final") or x.get("rules_goal") or "none_stated", "goal_terms": []})
    return out


def model_preds(rows, model, adapter, shots, tp, version=None):
    from label_teacher import VLLM
    v = VLLM(model, adapter, tp, constrain=True)
    texts = v.generate([common.messages(r["question"], shots=shots, version=version) for r in rows])
    return [common.parse(t) for t in texts], texts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default=None)
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--shots", action="store_true")
    ap.add_argument("--rules", default=None)
    ap.add_argument("--gold", action="store_true")
    ap.add_argument("--tp", type=int, default=1)
    ap.add_argument("--instructions", default=None, help="instructions version the model was trained with (r1, r2: v2; r3: v3; default: current)")
    ap.add_argument("--name", default=None, help="reader name in the output files")
    ap.add_argument("--tag", default=None)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.set, encoding="utf-8") if l.strip()]
    texts = None
    if a.gold:
        preds, name = [r["gold"] for r in rows], "gold"
    elif a.rules:
        # only the questions the rules were run on (a set rebuilt with new questions is scored on the old ones)
        import csv as _csv
        have = {r["id"] for r in _csv.DictReader(open(a.rules, encoding="utf-8"), delimiter="\t")}
        miss = sum(r["id"] not in have for r in rows)
        if miss:
            print(f"rules: {miss} of {len(rows)} questions not in {a.rules}; scoring the other {len(rows) - miss}")
            rows = [r for r in rows if r["id"] in have]
        preds, name = rules_preds(rows, a.rules), "rules"
    else:
        preds, texts = model_preds(rows, a.model, a.adapter, a.shots, a.tp, a.instructions)
        name = a.name or (os.path.basename(os.path.normpath(a.model)) + ("+lora" if a.adapter else "") + ("+shots" if a.shots else ""))
    res = {"reader": name, "set": a.set, "overall": scores(rows, preds)}
    for src in ("paper", "generated"):
        sub = [(r, p) for r, p in zip(rows, preds) if r["source"] == src]
        if sub:
            res[src] = scores([r for r, _ in sub], [p for _, p in sub])
    if a.rules:
        for k in list(res):
            if isinstance(res[k], dict) and "full_match" in res[k]:
                res[k]["full_match"] = res[k]["valid_labels"] = None   # the rules give goals only
    tag = a.tag or common.run_tag()
    base = os.path.join(a.out, f"{name}_{os.path.splitext(os.path.basename(a.set))[0]}_{tag}")
    with common.new_file(base + ".json") as f:
        json.dump(res, f, indent=1)
    with common.new_file(base + "_preds.jsonl") as f:
        for i, (r, p) in enumerate(zip(rows, preds)):
            f.write(json.dumps({"id": r["id"], "source": r["source"], "question": r["question"], "gold": r["gold"], "pred": p,
                                "raw": texts[i] if texts and p is None else None}, ensure_ascii=False) + "\n")
    o = res["overall"]
    print(f"{name} on {os.path.basename(a.set)}: n={o['n']} goal acc {o['goal_accuracy']} macro-F1 {o['goal_macro_f1']} "
          f"full match {o['full_match']} valid {o['valid_labels']} minimal pairs all right {o['minimal_pairs_all_right']} -> {base}.json")
    for src in ("paper", "generated"):
        if src in res:
            s = res[src]
            print(f"   {src:9s} n={s['n']} goal acc {s['goal_accuracy']} macro-F1 {s['goal_macro_f1']} interaction {s['interaction']}")


if __name__ == "__main__":
    main()
