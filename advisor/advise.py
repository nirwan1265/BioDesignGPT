"""Answer planning questions from study paths (paths.py cards): matched on what the researcher wants to achieve.

For each question:
  1. read   the 72B reads the question: organism, objective (the same list as the cards: develop_variety,
            find_genes, test_treatment, ...), topics, and the specific thing asked (e.g. 'timing of N application');
  2. find   cards ranked by their words (topic, start, steps, outcome) against the question's words;
  3. judge  for each of the top cards the 72B says whether the study has the same objective, which of the
            question's topics it covers (from the question's own list), and whether it addresses the specific
            thing asked; only same-objective cards that cover a topic are kept;
  4. group  kept cards are grouped by approach and outcome direction, so agreeing studies are counted together
            ('treatment trial, yield increased: 3 studies');
  5. plan   the 72B writes 'for your case' steps from the kept cards; each step names the cards it comes from,
            and a judge checks that the named card has that step: steps without one are BioCore's suggestion.
Each path is shown whole, from its one paper, with its checked quotes; nothing is assembled across papers except
in the plan, where every borrowed step names its paper. If no card has the question's objective, the answer says
so and lists the closest cards with other objectives as such.
    python advisor/advise.py --paths PATHS.jsonl --index INDEX_DIR --questions FILE --out-root RUNS --job-id ID
Writes RUNS/paths_<questions>_<ID>/ (report.md, review.tsv, answers.jsonl, summary.json); never overwrites.
"""
import argparse, json, math, os, sys, time
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import answer, retrieve  # noqa: E402
from paths import OBJECTIVES  # noqa: E402

VERSION = "paths_v2"  # v2: same-objective studies on other topics shown as method templates
READ_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["organism", "objective", "topics", "specific"],
               "properties": {"organism": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 40}},
                              "objective": {"enum": OBJECTIVES},
                              "topics": {"type": "array", "minItems": 1, "maxItems": 2, "items": {"type": "string", "maxLength": 40}},
                              "specific": {"type": "string", "maxLength": 120}}}
READ_SYSTEM = (
    "Read a researcher's planning question. organism: common and Latin names (empty if none). objective: what they "
    "want to achieve: develop_variety (breed or select an improved line, hybrid or variety), find_genes (map or "
    "identify genes or loci), test_treatment (effect of a treatment, rate, timing or management), compare_genotypes, "
    "natural_variation (observe existing variation, no treatments applied), mechanism (how a gene, protein, binding "
    "or pathway works), method_development, other. topics: the one or two factors or traits it is about, never a "
    "method or material word. specific: the precise thing asked, in a few words (e.g. 'timing of nitrogen "
    "application', 'promoter of NRT1', 'breeding scheme for low-N tolerance').")


def judge_schema(topics):
    return {"type": "object", "additionalProperties": False, "required": ["same_objective", "covers", "answers_specific"],
            "properties": {"same_objective": {"type": "boolean"},
                           "covers": {"type": "array", "maxItems": len(topics), "items": {"enum": list(topics)}},
                           "answers_specific": {"type": "boolean"}}}


JUDGE_SYSTEM = (
    "You compare a published study's path with a researcher's question. same_objective: the study set out to do "
    "the same kind of thing (its objective matches the question's objective). covers: which of the question's "
    "topics the study itself works on (the same thing, not merely related). answers_specific: the study addresses "
    "the specific thing asked (e.g. it varies timing when timing is asked, not only rate).")
PLAN_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["steps", "decide"],
               "properties": {"steps": {"type": "array", "maxItems": 8, "items": {
                   "type": "object", "additionalProperties": False, "required": ["step", "from"],
                   "properties": {"step": {"type": "string", "maxLength": 250},
                                  "from": {"type": "array", "maxItems": 3, "items": {"type": "string", "pattern": "S[0-9]+"}}}}},
                   "decide": {"type": "array", "maxItems": 6, "items": {"type": "string", "maxLength": 160}}}}
PLAN_SYSTEM = (
    "You plan an experiment for a researcher from published study paths (S1, S2, ...). steps: the plan for their "
    "question, in order, from starting material to what is measured; for each step list the paths it comes from in "
    "'from' (empty when it is your own idea for their case). Follow the paths that match the question best; never "
    "move a material or treatment from a study of another topic into the plan. decide: what the researcher must "
    "settle, one short phrase each.")
STEP_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["in_path"], "properties": {"in_path": {"type": "boolean"}}}
STEP_SYSTEM = "Does the study path below contain this plan step (the same material, treatment, method or measurement)? in_path."


def card_text(c):
    return " ".join([c.get("topic", ""), c["start"].get("what", ""), *[s["step"] for s in c.get("steps", [])],
                     c["outcome"].get("measure", ""), c["outcome"].get("what", "")])


def card_brief(sid, c):
    steps = "; ".join(s["step"] for s in c.get("steps", []))
    return (f"[{sid}] ({c['pmcid']}) objective {c['objective']}, approach {c['approach']}, topic {c['topic']}, setting {c['setting']}.\n"
            f"Start: {c['start']['what']}\nSteps: {steps}\nFound: {c['outcome']['measure']} {c['outcome']['direction']}: {c['outcome']['what']}")


class CardIndex:
    """Word ranking over the cards (BM25 over card text, idf from the corpus index)."""
    def __init__(self, cards, idf_index):
        self.cards, self.ix = cards, idf_index
        self.toks = [retrieve.tokens(card_text(c)) for c in cards]
        self.avg = sum(map(len, self.toks)) / max(1, len(self.toks))

    def rank(self, query, k):
        qt = [t for t in dict.fromkeys(retrieve.tokens(query)) if t in self.ix.vocab]
        out = []
        for i, toks in enumerate(self.toks):
            c = Counter(toks)
            s = sum(self.ix.idf[self.ix.vocab[t]] * c[t] * 2.2 / (c[t] + 1.2 * (0.25 + 0.75 * len(toks) / self.avg)) for t in qt if t in c)
            if s > 0:
                out.append((s, i))
        return [self.cards[i] for s, i in sorted(out, reverse=True)[:k]]


def link(p):
    return f"https://pmc.ncbi.nlm.nih.gov/articles/{p}/"


def render_card(sid, c, cover):
    L = [f"  - **{sid}** [{c['pmcid']}]({link(c['pmcid'])}) ({c.get('year', '')}, {c['setting']})" +
         (f" *(covers {', '.join(cover)} only)*" if cover else "") + f": {c['title']}",
         f"    - Start: {c['start']['what']} — \"{c['start']['quote']}\"" + ("" if c["start"].get("verified") else " *(quote not found in the paper)*")]
    L += [f"    - Step {k}: {s['step']} — \"{s['quote']}\"" for k, s in enumerate(c.get("steps", []), 1)]
    o = c["outcome"]
    L += [f"    - Found: {o['measure']} {o['direction'].replace('_', ' ')}: {o['what']}" +
          (f" — \"{o['quote']}\"" if o.get("verified") else " *(no checked quote for the result)*")]
    return L


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", required=True)
    ap.add_argument("--index", required=True, help="the corpus index (for word weights)")
    ap.add_argument("--questions", required=True)
    ap.add_argument("--out-root", required=True)
    ap.add_argument("--job-id", required=True)
    ap.add_argument("--pool", type=int, default=40)
    ap.add_argument("--keep", type=int, default=10)
    ap.add_argument("--backend", default="vllm", choices=["vllm", "fake"])
    ap.add_argument("--max-num-seqs", type=int, default=32)
    a = ap.parse_args()
    out = Path(a.out_root) / f"paths_{Path(a.questions).stem}_{a.job_id}"
    if out.exists():
        sys.exit(f"{out} exists; never overwritten")
    cards = [c for c in (json.loads(l) for l in open(a.paths, encoding="utf-8")) if "error" not in c]
    cix = CardIndex(cards, retrieve.Index(a.index))
    qs = [l.strip() for l in open(a.questions, encoding="utf-8") if l.strip() and not l.lstrip().startswith("#")]
    if a.backend == "fake":
        be = Fake()
    else:
        be = answer.Teacher(a.max_num_seqs)
        for sc, n in ((READ_SCHEMA, 200), (PLAN_SCHEMA, 1500), (STEP_SCHEMA, 20)):
            be.params[id(sc)] = be._mk(sc, n)
    t0 = time.time()
    reads = [answer.parse(t) or {} for t in be.run([(READ_SYSTEM, q, READ_SCHEMA) for q in qs])]
    rows, jobs = [], []
    for i, (q, rd) in enumerate(zip(qs, reads), 1):
        topics = list(dict.fromkeys(rd.get("topics") or [])) or [q[:40]]
        rd["topics"] = topics
        pool = cix.rank(" ".join([q, *topics, rd.get("specific", "")]), a.pool)
        sch = judge_schema(topics)
        rows.append({"q": i, "question": q, "read": rd, "pool": pool})
        for c in pool:
            jobs.append((JUDGE_SYSTEM, f"Question: {q}\nQuestion's objective: {rd.get('objective')}\nQuestion's topics: {'; '.join(topics)}\n"
                                       f"Specific thing asked: {rd.get('specific', '')}\n\nStudy path:\n{card_brief('S', c)}", sch))
    verdicts = iter(answer.parse(t) or {} for t in be.run(jobs))
    plan_jobs = []
    for r in rows:
        judged = []
        for c in r["pool"]:
            v = next(verdicts)
            cov = [t for t in dict.fromkeys(v.get("covers") or []) if t in r["read"]["topics"]]
            judged.append((c, bool(v.get("same_objective")), cov, bool(v.get("answers_specific"))))
        keep = [x for x in judged if x[1] and x[2]]
        keep.sort(key=lambda x: (not x[3], len(x[2]) < len(r["read"]["topics"])))
        keep = keep[:a.keep]
        r["kept"] = [{"sid": f"S{k}", "card": c, "covers": None if len(cov) == len(r["read"]["topics"]) else cov, "specific": sp}
                     for k, (c, _, cov, sp) in enumerate(keep, 1)]
        r["other_objective"] = [c for c, same, cov, _ in judged if not same and cov][:3]
        # method templates: studies with the question's objective on other topics (e.g. breeding schemes for another
        # trait when no low-N breeding study exists), chosen by the card's own objective, best-documented first
        kept_ids = {c["pmcid"] for c, *_ in keep}
        obj = r["read"].get("objective")
        ranked = [c for c in cix.rank(" ".join([r["question"], r["read"].get("specific", "")]), 300)
                  if c.get("objective") == obj and c["pmcid"] not in kept_ids]
        rest = sorted([c for c in cards if c.get("objective") == obj and c["pmcid"] not in kept_ids and c not in ranked],
                      key=lambda c: (-len(c.get("steps", [])), not c["outcome"].get("verified")))
        r["templates"] = (ranked + rest)[:3]
        r.pop("pool")
        if r["kept"]:
            briefs = "\n\n".join(card_brief(k["sid"], k["card"]) for k in r["kept"])
            plan_jobs.append((r, (PLAN_SYSTEM, f"Question: {r['question']}\nSpecific thing asked: {r['read'].get('specific', '')}\n\nStudy paths:\n\n{briefs}", PLAN_SCHEMA)))
    plans = be.run([j for _, j in plan_jobs])
    step_jobs = []
    for (r, _), t in zip(plan_jobs, plans):
        r["plan"] = answer.parse(t) or {"steps": [], "decide": []}
        by = {k["sid"]: k["card"] for k in r["kept"]}
        for st in r["plan"]["steps"]:
            st["from"] = [s for s in st.get("from") or [] if s in by]
            for s in st["from"]:
                step_jobs.append((st, s, (STEP_SYSTEM, f"Plan step: {st['step']}\n\nStudy path:\n{card_brief(s, by[s])}", STEP_SCHEMA)))
    for (st, s, _), t in zip(step_jobs, be.run([j for _, _, j in step_jobs])):
        if not (answer.parse(t) or {}).get("in_path"):
            st.setdefault("not_in", []).append(s)
    for r in rows:
        for st in (r.get("plan") or {}).get("steps", []):
            st["from"] = [s for s in st["from"] if s not in st.get("not_in", [])]
    secs = time.time() - t0
    out.mkdir(parents=True)
    report(rows, out / "report.md", {"version": VERSION, "paths": a.paths, "job": a.job_id, "cards": len(cards)})
    with open(out / "answers.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(out / "review.tsv", "w", encoding="utf-8") as f:
        f.write("q\titem\ttext\tpmcid\tuseful (y/n)\tsupported (y/n/na)\tnote\n")
        for r in rows:
            f.write(f"Q{r['q']}\tanswer\t{r['question']}\t\t\t\t\n")
            for k in r["kept"]:
                f.write(f"Q{r['q']}\t{k['sid']}\tpath: {k['card']['approach']} -> {k['card']['outcome']['measure']} {k['card']['outcome']['direction']}\t{k['card']['pmcid']}\t\t\t\n")
            for n, st in enumerate((r.get("plan") or {}).get("steps", []), 1):
                f.write(f"Q{r['q']}\tplan{n}\t{st['step']}\t{','.join(st['from'])}\t\t{'na' if not st['from'] else ''}\t\n")
    s = {"questions": len(rows), "with_paths": sum(bool(r["kept"]) for r in rows), "paths_kept": sum(len(r["kept"]) for r in rows),
         "plan_steps": sum(len((r.get("plan") or {}).get("steps", [])) for r in rows),
         "plan_steps_from_papers": sum(bool(st["from"]) for r in rows for st in (r.get("plan") or {}).get("steps", [])),
         "cards": len(cards), "version": VERSION, "job_id": a.job_id, "seconds": round(secs, 1)}
    (out / "summary.json").write_text(json.dumps(s, indent=1))
    print(json.dumps(s)); print(f"report: {out / 'report.md'}")


def template_lines(r):
    """Paths with the same objective on other topics, shown as method templates, never as evidence for the topic."""
    if not r.get("templates"):
        return []
    L = ["", f"### How others did the same kind of study on other topics (method templates, not evidence for {', '.join(r['read']['topics'])})", ""]
    for k, c in enumerate(r["templates"], 1):
        L += render_card(f"T{k}", c, [c.get("topic", "")])
    return L


def report(rows, path, meta):
    L = [f"# BioCore advisor (study paths): {meta['version']}, {meta['cards']} study paths, job {meta['job']}", ""]
    for r in rows:
        rd = r["read"]
        L += [f"## Q{r['q']}. {r['question']}", "",
              f"Read as: objective **{rd.get('objective')}**, topics {', '.join(rd['topics'])}; specifically: {rd.get('specific', '')}", ""]
        if not r["kept"]:
            L += [f"**No study in our papers has this objective ({rd.get('objective')}) on these topics.**", ""]
            if r["other_objective"]:
                L += ["Closest studies, with a different objective (shown as such, not as an answer):"]
                for c in r["other_objective"]:
                    L += [f"- [{c['pmcid']}]({link(c['pmcid'])}) {c['objective']}, {c['approach']}: {c['title']}"]
            L += template_lines(r) + [""]
            continue
        L += ["### What published studies did (each path from one paper)", ""]
        groups = {}
        for k in r["kept"]:
            c = k["card"]; groups.setdefault((c["approach"], c["outcome"]["measure"].lower().strip(), c["outcome"]["direction"]), []).append(k)
        for (appr, meas, dirn), ks in sorted(groups.items(), key=lambda x: -len(x[1])):
            L += [f"- **{appr.replace('_', ' ')}** → {meas or 'result'} {dirn.replace('_', ' ')} — **{len(ks)} stud{'y' if len(ks) == 1 else 'ies'}**" +
                  (" (addresses the specific question)" if any(k["specific"] for k in ks) else "")]
            for k in ks:
                L += render_card(k["sid"], k["card"], k["covers"])
        L += template_lines(r)
        L += ["", "### For your case", ""]
        for n, st in enumerate((r.get("plan") or {}).get("steps", []), 1):
            src = ", ".join(f"{s} ({next(k['card']['pmcid'] for k in r['kept'] if k['sid'] == s)})" for s in st["from"]) or "BioCore's suggestion"
            L += [f"{n}. {st['step']} *({src})*"]
        L += ["", "### What you must decide", ""] + [f"- {d}" for d in (r.get("plan") or {}).get("decide", [])] + [""]
    Path(path).write_text("\n".join(L), encoding="utf-8")


class Fake:
    def run(self, jobs):
        out = []
        for _, u, sc in jobs:
            if sc is READ_SCHEMA:
                out.append(json.dumps({"organism": ["maize"], "objective": "test_treatment", "topics": ["nitrogen"], "specific": "N rate"}))
            elif "same_objective" in sc.get("properties", {}):
                out.append(json.dumps({"same_objective": "test_treatment" in u, "covers": ["nitrogen"], "answers_specific": True}))
            elif sc is PLAN_SCHEMA:
                out.append(json.dumps({"steps": [{"step": "grow B73 at two N rates", "from": ["S1"]}, {"step": "add a drought factor", "from": ["S1"]}],
                                       "decide": ["N rates"]}))
            else:
                out.append(json.dumps({"in_path": "drought" not in u}))
        return out


if __name__ == "__main__":
    main()
