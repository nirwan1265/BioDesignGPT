#!/usr/bin/env python3
"""Build the human review sheet from the teacher's labels (and the rules' reading, when given).

Every question gets a priority; review from the top:
  1 neither pass passes the check (bad schema, evidence not in the question, goal without its terms, convention broken)
  2 the teacher's two passes both pass the check but disagree
  (a question where only one pass passes the check keeps that pass, and is treated as agreed)
  3 the teacher and the rules disagree on the goal
  4 a rare goal (fewer than 2% of labels)
  5 a random 10% of the rest (to measure the teacher's accuracy on the easy cases)
  9 not sampled

    python intent/review_queue.py --labels intent/labels/dev.jsonl --rules intent/labels/rules_dev.tsv --out intent/review/dev.csv

Fill the columns ok (y / n) and, when n, fix_goal / fix_terms (factor:role;factor:role) / fix_note. Then
intent/apply_review.py turns the sheet into gold labels.
"""
import argparse, csv, json, os, random, sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def terms_str(label):
    if not isinstance(label, dict):
        return ""
    return "; ".join(f"{t.get('factor')}:{t.get('role')}" for t in label.get("goal_terms") or [] if isinstance(t, dict))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", required=True)
    ap.add_argument("--rules", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sample", type=float, default=0.10)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.labels, encoding="utf-8") if l.strip()]
    rules = {}
    if a.rules:
        with open(a.rules, encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                rules[r["id"]] = r
    for r in rows:
        r["label"], r["status"], r["problems"] = common.resolve(r, r["prompt"])
    goals = Counter((r["label"] or {}).get("analysis_goal") for r in rows)
    rare = {g for g, n in goals.items() if n < 0.02 * len(rows)}
    rng = random.Random(a.seed)
    out = []
    for r in rows:
        la = r["label"] or {}
        ru = rules.get(r["id"], {})
        g = la.get("analysis_goal")
        reasons = []
        if r["status"] == "invalid":
            pr = 1; reasons.append("check: " + " | ".join(r["problems"]))
        elif r["status"] == "disagree":
            other = r["b"] if r["label"] is r["a"] else r["a"]
            pr = 2; reasons.append(f"passes disagree: other = {(other or {}).get('analysis_goal')} [{terms_str(other)}]")
        elif ru and (ru.get("rules_goal_final") or ru.get("rules_goal")) != g:
            pr = 3; reasons.append(f"rules say {ru.get('rules_goal_final') or ru.get('rules_goal')} ({ru.get('rules_goal_source', 'text')}) [{ru.get('rules_terms')}]")
        elif g in rare:
            pr = 4; reasons.append("rare goal")
        elif rng.random() < a.sample:
            pr = 5; reasons.append("random sample")
        else:
            pr = 9
        out.append({"priority": pr, "id": r["id"], "prompt": r["prompt"], "teacher_goal": g,
                    "teacher_secondary": ",".join(la.get("secondary_goals") or []), "teacher_terms": terms_str(la),
                    "teacher_status": la.get("evidence_status"), "teacher_comparison": la.get("requested_comparison"),
                    "rules_goal": ru.get("rules_goal_final") or ru.get("rules_goal", ""), "rules_goal_source": ru.get("rules_goal_source", ""),
                    "rules_terms": ru.get("rules_terms", ""), "why": "; ".join(reasons),
                    "ok": "", "fix_goal": "", "fix_terms": "", "fix_note": ""})
    out.sort(key=lambda x: (x["priority"], x["id"] or ""))
    st = Counter(r["status"] for r in rows)
    print("teacher passes:", dict(st))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    pc = Counter(x["priority"] for x in out)
    print(f"{len(out)} questions -> {a.out}")
    print("to review:", {k: pc[k] for k in sorted(pc) if k < 9}, " not sampled:", pc[9])
    print("teacher goals:", dict(goals.most_common()))
    if rules:
        agree = sum(1 for x in out if x["rules_goal"] == x["teacher_goal"])
        print(f"teacher = rules on goal: {agree}/{len(out)}")


if __name__ == "__main__":
    main()
