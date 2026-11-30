#!/usr/bin/env python3
"""Explicit-intent questions written from the paper questions, as minimal pairs, checked blind.

Most paper questions only describe the experiment, so the student would see few explicit questions ("does the
salt effect differ in the mutant?"). This writes them, from the same experiments:

  1. For each source question with a usable teacher label (intent/labels/<split>.jsonl, common.resolve), pick the
     intents its factors allow: treatment_effect always; interaction with two compared factors (or a factor and
     sampling times); time_course with sampling times; trend with a dose.
  2. The teacher writes a treatment_effect question in a random style, then edits that same sentence, changing as
     few words as possible, into each other allowed intent (minimal pairs).
  3. The teacher labels every new question blind (same instructions as the student, no target shown). A question
     is kept only if the blind label passes common.check and agrees with the target goal and factors. The kept
     label is the blind one: it describes what the text says.

    python intent/generate_variants.py --source train --role train --out intent/generated     (cluster, GPU)
    python intent/generate_variants.py --source dev   --role dev   --out intent/generated
    python intent/generate_variants.py --source test_draw5 --role eval --out intent/generated  # minimal-pair test: never trained on
    python intent/generate_variants.py --backend fake --source dev --role dev --limit 20 --out /tmp/g   # no GPU: pipeline test

Output intent/generated/variants_<role>_<source>_<run>.jsonl (run = SLURM job id or local time; never overwritten):
{id, source_id, role, pair_id, target_goal, style, question, target, label, kept, why}.
Teacher labels are read from --labels, else the newest intent/labels/teacher_*_<source>_*.jsonl, else the first
run's intent/labels/<source>.jsonl.
"""
import argparse, json, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPLITS = os.path.join(ROOT, "training", "paper_questions", "splits")
LABELS = os.path.join(ROOT, "intent", "labels")

STYLES = [
    "a short casual message, lowercase, little punctuation, as typed in a chat box",
    "one formal sentence, as in a grant proposal",
    "two sentences: one of context about the experiment, then the question",
    "a question that also asks how many replicates or plants are needed",
    "a direct question from a researcher whose first language is not English (simple words, small grammar slips)",
    "a question that starts with what will be measured",
    "a question with the organism and assay named only briefly",
]

GOAL_TEXT = {
    "treatment_effect": "whether {T} changes the outcome. Ask only about {T}; mention any other factor or sampling time only as "
                        "background, never as something to compare",
    "interaction": "whether the effect of {T} on the outcome is not the same for every {M}",
    "interaction_time": "whether the change over time in the outcome is not the same for every level of {T}",
    "time_course": "how the outcome changes over time ({TIME}). Ask only about change over time; do not ask whether "
                   "treatments or groups differ",
    "trend": "how the outcome changes along the {D} gradient, not whether two particular levels differ",
}

# Ways of asking, one picked at random per question, so the student learns the meaning rather than one phrasing.
PHRASING = {
    "treatment_effect": ["a plain 'does {T} change ...' question", "whether the outcome is higher or lower with {T}",
                         "what {T} does to the outcome", "whether there is any difference between the {T} levels",
                         "whether {T} has an effect worth detecting"],
    "interaction": ["whether the {T} effect is the same at every level of {M}", "whether the {T} effect shows up only in one {M}",
                    "whether the {T} effect is stronger or weaker in one {M} than another", "whether the {T} effect depends on {M}",
                    "whether the best {T} level (or ranking) changes with {M}", "whether {M} changes how the outcome responds to {T}",
                    "whether the response to {T} is specific to one {M}", "whether the {T} effect reverses between levels of {M}",
                    "whether the gap between {T} levels varies across {M}", "whether {M} protects against (or worsens) the {T} effect"],
    "interaction_time": ["whether the change over time is faster or slower for one {T} level", "whether the time course differs between {T} levels",
                         "whether one {T} level peaks earlier or later", "whether the {T} effect grows or fades over time",
                         "whether the trajectories of the {T} levels diverge"],
    "time_course": ["which features change across the sampling times", "when the outcome peaks", "how quickly the outcome rises or falls",
                    "whether the outcome changes over time at all", "how the outcome develops through the sampling times"],
    "trend": ["how steeply the outcome changes per unit of {D}", "whether the outcome rises or falls steadily with {D}",
              "the dose-response along {D}", "how the outcome scales with {D}"],
}

WRITE_SYS = """You write the question a researcher would type into an experimental-design assistant.
Keep the experiment exactly as described: organism, tissue, assay, factors, levels, numbers. Do not add factors,
levels or numbers that are not in the description. Write only the question text, nothing else."""


def term_by_role(label, roles):
    return [t for t in label.get("goal_terms") or [] if isinstance(t, dict) and t.get("role") in roles]


def feasible(label):
    """(intent key, target label skeleton) pairs this source allows."""
    comp = term_by_role(label, ("treatment", "group"))
    time = term_by_role(label, ("time",))
    dose = term_by_role(label, ("dose",))
    out = []
    if comp or dose:
        t = (comp or dose)[0]
        out.append(("treatment_effect", {"goal": "treatment_effect", "terms": [(t, "treatment")]}))
    if len(comp) >= 2:
        tr = next((x for x in comp if x.get("role") == "treatment"), comp[0])
        md = next(x for x in comp if x is not tr)
        out.append(("interaction", {"goal": "interaction", "terms": [(tr, "treatment"), (md, "modifier")]}))
    if comp and time:
        out.append(("interaction_time", {"goal": "interaction", "terms": [(comp[0], "modifier"), (time[0], "time")]}))
    if time:
        out.append(("time_course", {"goal": "time_course", "terms": [(time[0], "time")]}))
    if dose:
        out.append(("trend", {"goal": "trend", "terms": [(dose[0], "dose")]}))
    return out


def describe(key, target):
    f = {r: t.get("factor") for t, r in target["terms"]}
    return GOAL_TEXT[key].format(T=f.get("treatment") or f.get("modifier") or "", M=f.get("modifier", ""),
                                 TIME=f.get("time", "time"), D=f.get("dose", ""))


def phrasing(key, target, rng):
    f = {r: t.get("factor") for t, r in target["terms"]}
    return rng.choice(PHRASING[key]).format(T=f.get("treatment") or f.get("modifier") or "the treatment", M=f.get("modifier", "group"),
                                            D=f.get("dose", "the dose"))


def write_msgs(description, key, target, style, how):
    return [{"role": "system", "content": WRITE_SYS},
            {"role": "user", "content": f"Experiment: {description}\n\nWrite the question so that it asks {describe(key, target)}.\n"
                                        f"Ask it this way: {how}.\nStyle: {style}.\nDo not use the words 'interaction' or 'treatment effect', and do not "
                                        f"copy wording from these instructions (such as 'compared with the reference' or 'one factor changes the other'); "
                                        f"write it the way a researcher would."}]


def edit_msgs(base_q, key, target, how):
    return [{"role": "system", "content": WRITE_SYS},
            {"role": "user", "content": f"Question: {base_q}\n\nChange as few words as possible so that the question instead asks "
                                        f"{describe(key, target)}. Ask it this way: {how}. Keep everything else the same. Do not use the words "
                                        f"'interaction' or 'treatment effect', and do not copy wording from these instructions. Write only the new question."}]


def _toks(s):
    return common._toks(s)


def _cls(role, goal):
    """Role class for comparing a blind label with a target. In an interaction which factor is the 'modifier' is a
    matter of wording (statistically symmetric), so treatment, group and modifier are one class there."""
    if goal == "interaction" and role in ("treatment", "group", "modifier"):
        return "factor"
    return common.ROLE_CLASS.get(role)


def consistent(blind, target):
    """The blind label has the target goal, and every target factor appears among its terms with the same role class."""
    if not isinstance(blind, dict) or blind.get("analysis_goal") != target["goal"]:
        return False, f"blind goal {None if not isinstance(blind, dict) else blind.get('analysis_goal')} != {target['goal']}"
    terms = [t for t in blind.get("goal_terms") or [] if isinstance(t, dict)]
    g = target["goal"]
    for t, role in target["terms"]:
        want = _toks(t.get("factor")) | _toks(t.get("evidence"))
        ok = any(_cls(u.get("role"), g) == _cls(role, g) and
                 (want & (_toks(u.get("factor")) | _toks(u.get("evidence")))) for u in terms)
        if not ok:
            return False, f"target factor {t.get('factor')} ({role}) not found in the blind label"
    return True, ""


def clean(text):
    t = (text or "").strip().strip('"').strip()
    t = re.sub(r"^(question|new question)\s*:\s*", "", t, flags=re.I)
    return t.split("\n")[0].strip()


class Fake:
    """No model, for testing the pipeline: writes template questions and labels them with the worked-example labeller."""
    def write(self, msgs):
        out = []
        for m in msgs:
            u = m[-1]["content"]
            asks = re.search(r"asks (.*?)\.\n|instead asks (.*?)\. Keep", u)
            out.append("Does " + ((asks.group(1) or asks.group(2)) if asks else "it work") + "?")
        return out

    def label(self, qs):
        return [json.dumps({"request": ["design"], "analysis_goal": "none_stated", "evidence_status": "not_stated", "goal_terms": [],
                            "response": None, "requested_comparison": None, "missing": []}) for _ in qs]


class Teacher:
    def __init__(self, model, tp):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from label_teacher import VLLM
        from vllm import SamplingParams
        self.v = VLLM(model, None, tp, constrain=True)
        self.write_params = SamplingParams(temperature=0.9, top_p=0.95, max_tokens=160, seed=0)

    def write(self, msgs):
        prompts = [self.v.tok.apply_chat_template(m, tokenize=False, add_generation_prompt=True) for m in msgs]
        return [o.outputs[0].text for o in self.v.llm.generate(prompts, self.write_params)]

    def label(self, qs):
        return self.v.generate([common.messages(q) for q in qs])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="split whose questions are rewritten (train, dev, dev2, test_draw5, ...)")
    ap.add_argument("--role", required=True, choices=["train", "dev", "eval"], help="what the output is for")
    ap.add_argument("--out", required=True)
    ap.add_argument("--backend", default="vllm", choices=["vllm", "fake"])
    ap.add_argument("--model", default=os.environ.get("TEACHER", "Qwen/Qwen2.5-32B-Instruct"))
    ap.add_argument("--tp", type=int, default=1)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--labels", default=None, help="teacher label file for the source split")
    ap.add_argument("--tag", default=None, help="run tag in the output name (default: SLURM job id or local time)")
    a = ap.parse_args()
    tag = a.tag or common.run_tag()
    if a.role == "train" and a.source.startswith("test"):
        sys.exit("training variants are never written from test splits")
    rng = random.Random(a.seed)
    src = [json.loads(l) for l in open(os.path.join(SPLITS, f"{a.source}.jsonl"), encoding="utf-8") if l.strip()]
    import glob
    newest = sorted(glob.glob(os.path.join(LABELS, f"teacher_*_{a.source}_*.jsonl")), key=os.path.getmtime)
    lab_path = a.labels or (newest[-1] if newest else os.path.join(LABELS, f"{a.source}.jsonl"))
    print(f"teacher labels: {lab_path}", flush=True)
    labels = {}
    if os.path.exists(lab_path):
        for l in open(lab_path, encoding="utf-8"):
            r = json.loads(l)
            lab, status, _ = common.resolve(r, r["prompt"])
            if status in ("agreed", "one_valid"):
                labels[r["id"]] = lab
    if not labels:
        sys.exit(f"no usable teacher labels for {a.source}: run intent/label_teacher.py --files {os.path.join(SPLITS, a.source + '.jsonl')} first")
    src = [r for r in src if r["id"] in labels]
    if a.limit:
        src = src[:a.limit]
    be = Fake() if a.backend == "fake" else Teacher(a.model, a.tp)

    # 1. plans: per source, the feasible intents (treatment_effect first: it is the base the others are edited from)
    plans = []
    for r in src:
        f = feasible(labels[r["id"]])
        if f:
            plans.append((r, f, rng.choice(STYLES)))
    # 2a. base questions
    base_txt = [clean(x) for x in be.write([write_msgs(r["prompt"], f[0][0], f[0][1], st, phrasing(f[0][0], f[0][1], rng)) for r, f, st in plans])]
    # 2b. minimal-pair edits of the base into each other intent
    edit_jobs = [(i, k, tg) for i, (r, f, st) in enumerate(plans) for k, tg in f[1:]]
    edit_txt = [clean(x) for x in be.write([edit_msgs(base_txt[i], k, tg, phrasing(k, tg, rng)) for i, k, tg in edit_jobs])] if edit_jobs else []
    items = [(i, plans[i][1][0][0], plans[i][1][0][1], base_txt[i]) for i in range(len(plans))] + \
            [(i, k, tg, t) for (i, k, tg), t in zip(edit_jobs, edit_txt)]
    # 3. blind labels and the consistency check
    blind = [common.parse(x) for x in be.label([q for *_, q in items])]
    os.makedirs(a.out, exist_ok=True)
    out = os.path.join(a.out, f"variants_{a.role}_{a.source}_{tag}.jsonl")
    kept = 0
    by_goal = {}
    with common.new_file(out) as fh:
        for n, ((i, key, tg, q), lb) in enumerate(zip(items, blind)):
            r, f, st = plans[i]
            probs = common.check(lb, q) if q else ["empty question"]
            ok, why = (False, "; ".join(probs)) if probs else consistent(lb, tg)
            kept += ok
            g = by_goal.setdefault(key, [0, 0]); g[0] += 1; g[1] += ok
            fh.write(json.dumps({"id": f"{a.role}_{r['id']}_{key}", "source_id": r["id"], "role": a.role, "pair_id": f"{a.role}_{r['id']}",
                                 "target_goal": tg["goal"], "intent_key": key, "style": st, "question": q,
                                 "target": {"goal": tg["goal"], "terms": [{"factor": t.get("factor"), "role": ro} for t, ro in tg["terms"]]},
                                 "label": lb, "kept": ok, "why": why}, ensure_ascii=False) + "\n")
    print(f"{a.source} -> {out}: {len(plans)} sources, {len(items)} questions, kept {kept} ({kept / max(1, len(items)):.0%})")
    for k, (n_all, n_ok) in sorted(by_goal.items()):
        print(f"  {k:18s} written {n_all:5d}  kept {n_ok:5d}")


if __name__ == "__main__":
    main()
