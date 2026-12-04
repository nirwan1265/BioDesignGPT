#!/usr/bin/env python3
"""Training and evaluation sets for the student intent model.

train = paper train questions with a usable teacher label (common.resolve: agreed or one pass valid)
        + generated train questions kept by the blind check (minimal pairs: variants_*; rare goals: seeded_*; round 3 cue words: confusable_*)
val   = the same from dev (used for the training loss curve and model selection)
eval  = held out, never trained on:
        eval_dev.jsonl   dev paper questions + dev generated questions
        eval_test.jsonl  test_draw5 generated minimal pairs (+ test_draw5 paper questions with agreed teacher labels)

Generated questions that copy wording from the writing instructions ("compared with the reference", "one factor
changes the other's effect" ...) are left out of every set, so the student cannot learn those words as a shortcut.

The student sees the instructions and the question only (no worked examples): common.messages(q, shots=False).

    python intent/build_sets.py --out /path/to/work/sets          # writes train.jsonl val.jsonl eval_dev.jsonl eval_test.jsonl
"""
import argparse, glob, json, os, re, sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
LEAK = re.compile(r"compared (?:with|to) the reference|level compared|with the (?:mock |control )?reference|the reference level|"
                  r"one factor changes|the other's effect|time trajectory|a slope across|across its numeric levels|"
                  r"may not be the same for every", re.I)


def newest(pattern):
    xs = sorted(glob.glob(os.path.join(HERE, pattern)), key=os.path.getmtime)
    return xs[-1] if xs else None


def paper(path, split):
    out = []
    if not path or not os.path.exists(path):
        return out
    for l in open(path, encoding="utf-8"):
        r = json.loads(l)
        lab, status, _ = common.resolve(r, r["prompt"])
        if status in ("agreed", "one_valid") and common.trait_as_factor(lab):
            TRAIT_DROPPED[split] = TRAIT_DROPPED.get(split, 0) + 1
            continue
        if status in ("agreed", "one_valid"):
            out.append({"id": r["id"], "group": r["id"], "source": "paper", "split": split, "question": r["prompt"], "prompt": r["prompt"],
                        "gold": lab, "status": status})
    return out


TRAIT_DROPPED = {}


def generated(paths, split):
    """Kept questions from one or more generated files (variants and seeded goals)."""
    out, leaks = [], 0
    for path in [p for p in (paths if isinstance(paths, list) else [paths]) if p and os.path.exists(p)]:
        o, k = _generated(path, split)
        out += o
        leaks += k
    return out, leaks


def _generated(path, split):
    out, leaks = [], 0
    for l in open(path, encoding="utf-8"):
        r = json.loads(l)
        if not r.get("kept"):
            continue
        if LEAK.search(r["question"]):
            leaks += 1
            continue
        if common.trait_as_factor(r["label"]):   # v4 convention: a mapping question's trait is the response, never a factor
            TRAIT_DROPPED[split] = TRAIT_DROPPED.get(split, 0) + 1
            continue
        out.append({"id": r["id"], "group": r["pair_id"], "source": "generated", "split": split, "question": r["question"], "prompt": r["question"],
                    "gold": r["label"], "intent_key": r.get("intent_key"), "source_id": r.get("source_id")})
    return out, leaks


POP_DROPPED = {}
_NUMBER = re.compile(r"(?<![a-z])\d|\b(?:two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty|hundred|thousand)\b", re.I)


def with_population(rows, split):
    """v5 labels always carry population. Labels from earlier rounds have none: they get population null, except a
    mapping or prediction question that states a number, which may state its population size and is left out
    (an old label would teach the model to drop it)."""
    out = []
    for r in rows:
        g = r["gold"]
        if "population" not in g:
            if g.get("analysis_goal") in ("qtl_mapping", "association", "genomic_prediction") and _NUMBER.search(r["question"]):
                POP_DROPPED[split] = POP_DROPPED.get(split, 0) + 1
                continue
            r = dict(r, gold=dict(g, population=None))
        out.append(r)
    return out


def write(path, rows):
    with common.new_file(path) as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="new folder for the sets")
    ap.add_argument("--train-labels", default=os.path.join(HERE, "labels", "train.jsonl"))
    ap.add_argument("--dev-labels", default=os.path.join(HERE, "labels", "dev.jsonl"))
    ap.add_argument("--test-labels", default=None, help="teacher labels for test_draw5 (default: newest teacher_*_test_draw5_*.jsonl)")
    ap.add_argument("--gen-train", default=None)
    ap.add_argument("--gen-dev", default=None)
    ap.add_argument("--gen-eval", default=None)
    a = ap.parse_args()
    gt = [a.gen_train or newest("generated/variants_train_train_*.jsonl"), newest("generated/seeded_train_train_*.jsonl"),
          newest("generated/confusable_train_train_*.jsonl"), newest("generated/confusable4_train_train_*.jsonl"),
          newest("generated/corpus5_train_corpus_*.jsonl"), newest("generated/confusable5_train_corpus_*.jsonl"),
          newest("generated/repop5_train_relabel_*.jsonl")]
    gd = [a.gen_dev or newest("generated/variants_dev_dev_*.jsonl"), newest("generated/seeded_dev_dev_*.jsonl"),
          newest("generated/confusable_dev_dev_*.jsonl"), newest("generated/confusable4_dev_dev_*.jsonl"),
          newest("generated/corpus5_dev_corpus_*.jsonl"), newest("generated/confusable5_dev_corpus_*.jsonl"),
          newest("generated/repop5_dev_relabel_*.jsonl")]
    ge = a.gen_eval or newest("generated/variants_eval_*.jsonl")
    tl = a.test_labels or newest("labels/teacher_*_test_draw5_*.jsonl")
    print("inputs:", json.dumps({"train_labels": a.train_labels, "dev_labels": a.dev_labels, "test_labels": tl,
                                 "gen_train": gt, "gen_dev": gd, "gen_eval": ge}, indent=1))
    p_train, p_dev, p_test = paper(a.train_labels, "train"), paper(a.dev_labels, "dev"), paper(tl, "test_draw5")
    g_train, l1 = generated(gt, "train")
    g_dev, l2 = generated(gd, "dev")
    g_test, l3 = generated(ge, "test_draw5")
    # no source question may sit on both sides
    train_ids = {r["id"] for r in p_train} | {r["source_id"] for r in g_train}
    held = {r["id"] for r in p_dev + p_test} | {r["source_id"] for r in g_dev + g_test}
    assert not (train_ids & held), f"{len(train_ids & held)} source questions in both train and held-out sets"
    os.makedirs(a.out, exist_ok=True)
    if common.INSTRUCTIONS_VERSION >= "v5":
        p_train, p_dev, g_train, g_dev = (with_population(p_train, "train"), with_population(p_dev, "dev"),
                                          with_population(g_train, "train"), with_population(g_dev, "dev"))
    msg = lambda r: {"messages": common.messages(r["question"], shots=False, answer=r["gold"]), "id": r["id"], "source": r["source"]}
    write(os.path.join(a.out, "train.jsonl"), [msg(r) for r in p_train + g_train])
    write(os.path.join(a.out, "val.jsonl"), [msg(r) for r in p_dev + g_dev])
    write(os.path.join(a.out, "eval_dev.jsonl"), p_dev + g_dev)
    write(os.path.join(a.out, "eval_test.jsonl"), g_test + p_test)
    goals = lambda rows: dict(Counter(r["gold"]["analysis_goal"] for r in rows).most_common())
    info = {"train": {"paper": len(p_train), "generated": len(g_train), "goals": goals(p_train + g_train)},
            "val/eval_dev": {"paper": len(p_dev), "generated": len(g_dev), "goals": goals(p_dev + g_dev)},
            "eval_test": {"paper": len(p_test), "generated": len(g_test), "goals": goals(g_test + p_test)},
            "left out for copying instruction wording": {"train": l1, "dev": l2, "test": l3},
            "left out: mapping label with its trait as a factor": TRAIT_DROPPED,
            "left out: earlier-round mapping label whose question states numbers (no population read)": POP_DROPPED,
            "inputs": {"train_labels": a.train_labels, "dev_labels": a.dev_labels, "test_labels": tl, "gen_train": gt, "gen_dev": gd, "gen_eval": ge}}
    with common.new_file(os.path.join(a.out, "sets.json")) as f:
        json.dump(info, f, indent=1)
    print(json.dumps({k: v for k, v in info.items() if k != "inputs"}, indent=1))


if __name__ == "__main__":
    main()
