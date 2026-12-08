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
import argparse, json, math, os, re, sys, time
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import answer, gemini, retrieve, traits  # noqa: E402
from paths import OBJECTIVES  # noqa: E402

VERSION = "paths_v4.6"  # v4.6: a design draft per route for Biodes (layout, replicates, units, response from checked card fields; factors and levels from the model, quoted). v4.5: v4.5: widening pass (rules.tsv topic_term) when fewer than 3 studies match the question's own words; several questions per run fixed. v4.4: v4.4: search terms are names for the topic only (a term repeating an aspect is dropped); templates ranked by the aspects (methods) alone. v4.3: v4.3: search terms for everyday words (heavy rain -> waterlogging), a candidate must hold a whole topic phrase, templates ranked by method words not the topic. v4.2: v4.2: groups and routes ordered by fit to the question (specific thing, topics covered), then size; answers that are not valid JSON retried once. v4.1: second objective when the question fits two; steps checked against the question (optional when they serve only the cited study); plan budget 2600. v4: the main topic must show in the title, topic, start or result (a quote checked there, not in
# methods steps); one plan per route (approach); plan steps must carry a concrete value; questions asking for a number
# get the numbers the studies report, with checked quotes. v3: main topic required; groups by approach and direction; the plan uses method templates. Was v2: templates shown
READ_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["organism", "objective", "also_objective", "main_topic", "search_terms", "aspects", "specific", "asks_for_value"],
               "properties": {"organism": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 40}},
                              "objective": {"enum": OBJECTIVES},
                              "also_objective": {"enum": OBJECTIVES + ["none"]},
                              "search_terms": {"type": "array", "maxItems": 6, "items": {"type": "string", "maxLength": 40}},
                              "main_topic": {"type": "string", "maxLength": 40},
                              "aspects": {"type": "array", "maxItems": 2, "items": {"type": "string", "maxLength": 40}},
                              "specific": {"type": "string", "maxLength": 120},
                              "asks_for_value": {"type": "boolean"}}}
READ_SYSTEM = (
    "Read a researcher's planning question. organism: common and Latin names (empty if none). objective: what they "
    "want to achieve: develop_variety (breed or select an improved line, hybrid or variety), find_genes (map or "
    "identify genes or loci), test_treatment (effect of a treatment, rate, timing or management), compare_genotypes, "
    "natural_variation (observe existing variation, no treatments applied), mechanism (how a gene, protein, binding "
    "or pathway works), method_development, other. Growing or treating material under conditions the researcher sets "
    "(e.g. sufficient vs deficient supply) is test_treatment or mechanism, not natural_variation. also_objective: a "
    "second objective the question equally fits, or none. main_topic: the one factor or trait the question is about (e.g. "
    "nitrogen, low-nitrogen tolerance, grain nitrogen), never a method or a generic word like genes or proteins. "
    "search_terms: other names papers use for the main topic itself, when the question uses everyday words or one of "
    "several names: technical terms, synonyms, or the specific conditions or traits it covers (e.g. 'heart attack' -> "
    "myocardial infarction; 'stunted plants' -> reduced plant height, growth inhibition); up to six short phrases; "
    "never a method, technique or goal (those are aspects or the objective); empty if the main topic is already the "
    "usual term. "
    "aspects: up to two other things it asks about (a method, a tissue, a gene, a stage), or empty. specific: the precise thing asked, in a few words (e.g. 'timing of nitrogen "
    "application', 'promoter of NRT1', 'breeding scheme for low-N tolerance'). asks_for_value: the question asks for a "
    "number (an amount, rate, dose, time, size or count), e.g. 'how much', 'what rate', 'how many'.")


def judge_schema(aspects):
    return {"type": "object", "additionalProperties": False,
            "required": ["same_objective", "covers_main_topic", "topic_quote", "covers_aspects", "answers_specific"],
            "properties": {"same_objective": {"type": "boolean"}, "covers_main_topic": {"type": "boolean"},
                           "topic_quote": {"type": "string", "maxLength": 120},
                           "covers_aspects": {"type": "array", "maxItems": max(1, len(aspects)), "items": {"enum": list(aspects) or ["(none)"]}},
                           "answers_specific": {"type": "boolean"}}}


JUDGE_SYSTEM = (
    "You compare a published study's path with a researcher's question. same_objective: the study set out to do "
    "the same kind of thing (its objective matches the question's objective). covers_main_topic: the study itself "
    "varies, measures or maps the question's main topic (the same thing, not merely related: drought tolerance is "
    "not nitrogen-use efficiency), judged from the study's title, topic, start and result, never from a methods step: "
    "a reagent, solvent, tool or storage named in a step is not the topic. topic_quote: the exact words of the title, "
    "topic, start or result that show the main topic (empty if none). covers_aspects: which of the question's aspects the study also works on. "
    "answers_specific: the study addresses the specific thing asked (e.g. it varies timing when timing is asked, not "
    "only rate).")
PLAN_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["steps", "decide"],
               "properties": {"steps": {"type": "array", "maxItems": 8, "items": {
                   "type": "object", "additionalProperties": False, "required": ["step", "from"],
                   "properties": {"step": {"type": "string", "maxLength": 250},
                                  "from": {"type": "array", "maxItems": 3, "items": {"type": "string", "pattern": "[ST][0-9]+"}}}}},
                   "decide": {"type": "array", "maxItems": 6, "items": {"type": "string", "maxLength": 160}}}}
PLAN_SYSTEM = (
    "You plan one route of an experiment for a researcher from published study paths of that route (one approach): "
    "S1, S2, ... are studies on their topic; "
    "T1, T2, ... are method templates, studies with the same objective on another topic, whose scheme (crossing, "
    "selection, testers, layout, replication) may be reused but whose material and treatments belong to another "
    "topic. steps: the plan for their question by this route, in order, from starting material to what is measured; "
    "every step states concrete values taken from the paths (materials, rates or doses, timings, number of lines or "
    "individuals, layout, replicates, plot or pot size, what is measured and when), never a heading such as "
    "'Experimental design' or 'Site selection'; for each step list in 'from' the paths it comes from (empty when it is "
    "your own idea). Never move a material or treatment "
    "from a study of another topic into the plan. decide: what the researcher must "
    "settle, one short phrase each.")
STEP_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["in_path", "has_value", "serves_question"],
               "properties": {"in_path": {"type": "boolean"}, "has_value": {"type": "boolean"}, "serves_question": {"type": "boolean"}}}
STEP_SYSTEM = ("in_path: does the study path below contain this plan step (the same material, treatment, method or "
               "measurement)? has_value: does the step itself state something concrete to do (a material, amount, rate, "
               "time, number, layout or measurement), rather than only naming a stage such as 'experimental design'? "
               "serves_question: is the step needed for the researcher's question, rather than only for the cited "
               "study's own aim (e.g. a measurement of something the question does not ask about)?")
VALUE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["values"],
                "properties": {"values": {"type": "array", "maxItems": 10, "items": {
                    "type": "object", "additionalProperties": False, "required": ["path", "value", "quote"],
                    "properties": {"path": {"type": "string", "pattern": "S[0-9]+"}, "value": {"type": "string", "maxLength": 120},
                                   "quote": {"type": "string", "maxLength": 200}}}}}}
VALUE_SYSTEM = ("A researcher asks for a number. From the study paths below, list the values each study reports that answer "
                "it (e.g. the best rate, the dose without loss, the number of plants), with the path id and the exact "
                "words of the path that give it. Only values written in the paths; empty if none.")


DRAFT_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["factors"],
                "properties": {"factors": {"type": "array", "maxItems": 3, "items": {
                    "type": "object", "additionalProperties": False, "required": ["name", "levels", "from", "quote"],
                    "properties": {"name": {"type": "string", "maxLength": 40},
                                   "levels": {"type": "array", "minItems": 2, "maxItems": 8, "items": {"type": "string", "maxLength": 40}},
                                   "from": {"type": "string", "pattern": "[ST][0-9]+"},
                                   "quote": {"type": "string", "maxLength": 250}}}}}}
DRAFT_SYSTEM = ("From the study paths of one route, name the treatment factors a researcher would vary to answer the "
                "question, each with its levels as the studies used them (e.g. nitrogen rate: 0, 150, 225, 300 kg/ha; "
                "genotype: tolerant line, sensitive line), the path it comes from and the exact words of that path that "
                "give the levels. Only factors and levels written in the paths; at most 3 factors; empty if none.")
NUM = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}


def first_number(text):
    """The first whole number in a replication phrase ('three replicates' -> 3, '4 blocks' -> 4), else None."""
    for w in re.findall(r"[A-Za-z]+|\d+", text or ""):
        n = int(w) if w.isdigit() else int(NUM[w.lower()]) if w.lower() in NUM else None
        if n is not None and 1 < n <= 50:
            return n
    return None


def majority(values):
    """(value, [ids]) for the most common value, earlier ids winning ties; None when no value."""
    seen = {}
    for sid, v in values:
        if v:
            seen.setdefault(v, []).append(sid)
    if not seen:
        return None
    v = max(seen, key=lambda k: len(seen[k]))
    return v, seen[v]


def route_draft(route, by):
    """A design draft for Biodes from one route's studies (or its templates when it has none): layout, replicates,
    units and response from the cards' checked fields (most common value, with the studies it comes from); factors
    and levels are added by the model (DRAFT_SCHEMA) and checked against the cited card."""
    ids = route["sids"] or route["tids"]
    d, src = {}, {}
    lay = [(i, ((by[i].get("techniques") or {}).get("layout") or {})) for i in ids]
    lay = [(i, x) for i, x in lay if x.get("verified") and x.get("kind") not in (None, "not_stated")]
    m = majority([(i, (x.get("links") or {}).get("studyforge") or paths_link("layout", x.get("kind"))) for i, x in lay])
    if m:
        d["design.chosen"], src["design.chosen"] = m
    m = majority([(i, first_number(x.get("replication"))) for i, x in lay])
    if m:
        d["design.reps"], src["design.reps"] = m
    m = majority([(i, (x.get("allocation_unit") or "").strip().lower()) for i, x in lay])
    if m:
        d["experimental_unit"], src["experimental_unit"] = m
    m = majority([(i, (x.get("measured_unit") or "").strip().lower()) for i, x in lay])
    if m and m[0] != d.get("experimental_unit"):
        d["measurement_unit"], src["measurement_unit"] = m
    m = majority([(i, clean(by[i]["outcome"].get("measure", "")).strip()) for i in ids if by[i]["outcome"].get("verified")])
    if m:
        d["primary_outcome.name"], src["primary_outcome.name"] = m
    return {"fields": d, "sources": src, "factors": []}


def paths_link(field, kind):
    """StudyForge's design for a technique kind (techniques.tsv), for cards whose links were stripped."""
    try:
        import paths
        return paths.LINKS.get((field, kind), {}).get("studyforge")
    except Exception:
        return None


def check_factors(factors, by):
    """Factors whose path is cited and whose quote is in that card; each level with a number must have its number in
    the quote, each other level a word of it in the quote; a factor keeps at least two levels."""
    out = []
    for f in factors or []:
        c = by.get(f.get("from"))
        q = f.get("quote", "")
        if not c or not found_in(q, all_text(c)):
            continue
        ql = " ".join(q.lower().split())
        lv = []
        for x in f.get("levels") or []:
            nums = re.findall(r"\d+(?:\.\d+)?", x)
            ok = all(n in ql for n in nums) if nums else any(w in ql for w in retrieve.tokens(x))
            if ok and x not in lv:
                lv.append(x)
        if len(lv) >= 2 and f.get("name"):
            out.append({"name": f["name"].strip(), "levels": lv, "from": f["from"], "quote": q})
    return out


def core_text(c):
    """Title, topic, start and result of a card: where the main topic must show (not its methods steps)."""
    o, st = c.get("outcome", {}), c.get("start", {})
    return " ".join([c.get("title", ""), c.get("topic", ""), st.get("what", ""), st.get("quote", ""),
                     o.get("measure", ""), o.get("what", ""), o.get("quote", "")])


def all_text(c):
    """Every quoted or written part of a card, for checking the quotes of reported values."""
    return " ".join([core_text(c), *[s.get("step", "") + " " + s.get("quote", "") for s in c.get("steps", [])]])


def found_in(quote, text):
    q = " ".join((quote or "").lower().split())
    return bool(q) and q in " ".join(text.lower().split())


def card_text(c):
    return " ".join([c.get("topic", ""), c["start"].get("what", ""), *[s["step"] for s in c.get("steps", [])],
                     c["outcome"].get("measure", ""), c["outcome"].get("what", "")])


def card_brief(sid, c):
    steps = "; ".join(s["step"] for s in c.get("steps", []))
    t = c.get("techniques") or {}
    lay, pop = t.get("layout") or {}, t.get("population") or {}
    tech = "; ".join(x for x in [
        lay.get("verified") and lay.get("kind") != "not_stated" and
        f"layout {lay.get('name') or lay.get('kind')}, {lay.get('replication', '')}, treatments on {lay.get('allocation_unit', '')}, measured on {lay.get('measured_unit', '')}",
        pop.get("verified") and pop.get("kind") != "not_applicable" and f"population {pop.get('name') or pop.get('kind')} {pop.get('size', '')}",
        t.get("assays") and "measured with " + ", ".join(a["name"] for a in t["assays"]),
        t.get("analyses") and "analysed with " + ", ".join(a["name"] for a in t["analyses"])] if x)
    return (f"[{sid}] ({c['pmcid']}) {c.get('title', '')}\nobjective {c['objective']}, approach {c['approach']}, topic {c['topic']}, setting {c['setting']}.\n"
            f"Start: {c['start']['what']}\nSteps: {steps}\n" + (f"Techniques: {tech}\n" if tech else "") +
            f"Found: {c['outcome']['measure']} {c['outcome']['direction']}: {c['outcome']['what']}")


class IdfTable:
    """The corpus index's word weights only (vocab + idf), for deployments without the full index (export_cards.py)."""
    def __init__(self, path):
        d = json.load(open(path, encoding="utf-8"))
        self.vocab = {t: i for i, t in enumerate(d["terms"])}
        self.idf = d["idf"]


class CardIndex:
    """Word ranking over the cards (BM25 over card text, idf from the corpus index). Cards may carry their tokens
    in "_toks" (computed once at load in a long-running service)."""
    def __init__(self, cards, idf_index):
        self.cards, self.ix = cards, idf_index
        self.toks = [c.get("_toks") or retrieve.tokens(card_text(c)) for c in cards]
        self.pos = {id(c): i for i, c in enumerate(cards)}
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


def organism_cards(cards, names):
    """Cards whose organism (v2 cards) shares a word of 4+ letters with one of the question's organism names; cards
    without an organism field (v1, carded for one organism) are kept."""
    want = {w for n in names for w in retrieve.TOKEN.findall(n.lower()) if len(w) >= 4}
    if not want:
        return cards
    out = []
    for c in cards:
        org = (c.get("organism") or {}).get("name")
        if org is None or want & {w for w in retrieve.TOKEN.findall(org.lower()) if len(w) >= 4}:
            out.append(c)
    return out


def link(p):
    return f"https://pmc.ncbi.nlm.nih.gov/articles/{p}/"


def render_card(sid, c, cover):
    L = [f"  - **{sid}** [{c['pmcid']}]({link(c['pmcid'])}) ({c.get('year', '')}, {c['setting']})" +
         (f" *(covers {', '.join(cover)} only)*" if cover else "") + f": {c['title']}",
         f"    - Start: {c['start']['what']} — \"{c['start']['quote']}\"" + ("" if c["start"].get("verified") else " *(quote not found in the paper)*")]
    L += [f"    - Step {k}: {s['step']} — \"{s['quote']}\"" for k, s in enumerate(c.get("steps", []), 1)]
    L += technique_lines(c.get("techniques"))
    genes = [g for g in c.get("genes") or [] if g.get("role") in ("studied", "candidate")]
    if genes:
        L.append("    - Genes: " + ", ".join(f"{g['name']} ({g['role']})" for g in genes))
    o = c["outcome"]
    L += [f"    - Found: {o['measure']} {o['direction'].replace('_', ' ')}: {o['what']}" +
          (f" — \"{o['quote']}\"" if o.get("verified") else " *(no checked quote for the result)*")]
    return L


def clean(text):
    """Model-written text without CJK characters (the 72B teacher sometimes slips a Chinese word into English text)."""
    return re.sub(r"\s{2,}", " ", re.sub(r"[\u3000-\u9fff\uac00-\ud7af\uff00-\uffef]+", " ", text or "")).strip()


def technique_lines(t):
    """Cards v3: the checked techniques and what in the suite can run them (techniques.tsv)."""
    if not t:
        return []
    def one(x, show_links=True):
        # suite links only where they decide what can be run (layout: StudyForge; population: Simitall); for every
        # assay and analysis they only repeat the same few routes. Letters outside the paper's script, which the
        # teacher sometimes slips into a name, are dropped.
        links = ", ".join(f"{k}: {v}" for k, v in (x.get("links") or {}).items()) if show_links else ""
        name = clean(x.get("name") or x.get("kind", "").replace("_", " "))
        return name + (f" [{links}]" if links else "")
    L = []
    lay, pop = t.get("layout") or {}, t.get("population") or {}
    if lay.get("verified") and lay.get("kind") not in ("not_stated", None):
        au, mu = lay.get("allocation_unit"), lay.get("measured_unit")
        units = f"treatments on {au}" + (f", measured on {mu}" if mu and mu != au else "") if au else ""
        extra = "; ".join(x for x in (lay.get("replication"), units) if x)
        L.append(f"    - Layout: {one(lay)}" + (f" ({extra})" if extra else ""))
    if pop.get("verified") and pop.get("kind") not in ("not_applicable", None):
        L.append(f"    - Population: {one(pop)}" + (f" ({pop['size']})" if pop.get("size") else ""))
    if t.get("assays"):
        L.append("    - Measured with: " + "; ".join(one(x, False) for x in t["assays"]))
    if t.get("analyses"):
        L.append("    - Analysed with: " + "; ".join(one(x, False) for x in t["analyses"]))
    return L


TRAITS = None     # traits.Traits when --ontology is given; otherwise measures are listed as written


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", required=True, nargs="+", help="one or more card files (shards); a paper carded twice keeps its last card")
    ap.add_argument("--index", required=True, help="the corpus index (for word weights)")
    ap.add_argument("--questions", required=True)
    ap.add_argument("--out-root", required=True)
    ap.add_argument("--job-id", required=True)
    ap.add_argument("--pool", type=int, default=40)
    ap.add_argument("--keep", type=int, default=10)
    ap.add_argument("--backend", default="vllm", choices=["vllm", "gemini", "fake"],
                    help="vllm: Qwen2.5-72B on a GPU (the full advisor); gemini: Gemini over the internet (gemini.py)")
    ap.add_argument("--max-num-seqs", type=int, default=32)
    ap.add_argument("--ontology", nargs="*", default=[],
                    help="OBO trait ontologies (TO, VT, CMO, ...): outcomes grouped by their trait levels (traits.py)")
    a = ap.parse_args()
    global TRAITS
    TRAITS = traits.Traits(a.ontology) if a.ontology else None
    out = Path(a.out_root) / f"paths_{Path(a.questions).stem}_{a.job_id}"
    if out.exists():
        sys.exit(f"{out} exists; never overwritten")
    by_pmcid = {}
    for f in a.paths:
        for l in open(f, encoding="utf-8"):
            c = json.loads(l)
            if "error" not in c:
                by_pmcid[c["pmcid"]] = c
    cards = list(by_pmcid.values())
    corpus_ix = retrieve.Index(a.index)
    qs = [l.strip() for l in open(a.questions, encoding="utf-8") if l.strip() and not l.lstrip().startswith("#")]
    if a.backend == "fake":
        be = Fake()
    else:
        be = (gemini.Gemini(cache=os.environ.get("BIODES_GEMINI_CACHE") or str(Path(a.out_root) / "gemini_cache"))
              if a.backend == "gemini" else answer.Teacher(a.max_num_seqs))
        for sc, n in ((READ_SCHEMA, 220), (PLAN_SCHEMA, 2600), (STEP_SCHEMA, 40), (VALUE_SCHEMA, 900), (DRAFT_SCHEMA, 700)):
            be.params[id(sc)] = be._mk(sc, n)
    t0 = time.time()
    rows = answer_all(qs, cards, corpus_ix, be, a.pool, a.keep)
    secs = time.time() - t0
    out.mkdir(parents=True)
    report(rows, out / "report.md", {"version": VERSION, "paths": " ".join(a.paths), "job": a.job_id, "cards": len(cards),
                                        "model": getattr(be, "model", "Qwen2.5-72B-Instruct-AWQ" if a.backend == "vllm" else a.backend)})
    with open(out / "answers.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(out / "review.tsv", "w", encoding="utf-8") as f:
        f.write("q\titem\ttext\tpmcid\tuseful (y/n)\tsupported (y/n/na)\tnote\n")
        for r in rows:
            f.write(f"Q{r['q']}\tanswer\t{r['question']}\t\t\t\t\n")
            for k in r["kept"]:
                f.write(f"Q{r['q']}\t{k['sid']}\tpath: {k['card']['approach']} -> {k['card']['outcome']['measure']} {k['card']['outcome']['direction']}\t{k['card']['pmcid']}\t\t\t\n")
            for ro, route in enumerate(r.get("routes", []), 1):
                for n, st in enumerate(route["plan"]["steps"], 1):
                    f.write(f"Q{r['q']}\troute{ro}.{n}\t{st['step']}\t{','.join(st['from'])}\t\t{'na' if not st['from'] else ''}\t\n")
            for v in r.get("values", []):
                f.write(f"Q{r['q']}\tvalue\t{v['path']}: {v['value']}\t\t\t\t\n")
    s = {"questions": len(rows), "with_paths": sum(bool(r["kept"]) for r in rows), "paths_kept": sum(len(r["kept"]) for r in rows),
         "routes": sum(len(r.get("routes", [])) for r in rows),
         "plan_steps": sum(len(ro["plan"]["steps"]) for r in rows for ro in r.get("routes", [])),
         "plan_steps_from_papers": sum(bool(st["from"]) for r in rows for ro in r.get("routes", []) for st in ro["plan"]["steps"]),
         "plan_steps_dropped_no_value": sum(len(ro.get("dropped_steps", [])) for r in rows for ro in r.get("routes", [])),
         "values_reported": sum(len(r.get("values", [])) for r in rows),
         "papers_left_out_topic_only_in_methods": sum(len(r.get("topic_not_shown", [])) for r in rows),
         "cards": len(cards), "version": VERSION, "job_id": a.job_id, "seconds": round(secs, 1),
         "backend": be.usage() if hasattr(be, "usage") else {"model": "Qwen2.5-72B-Instruct-AWQ" if a.backend == "vllm" else a.backend}}
    (out / "summary.json").write_text(json.dumps(s, indent=1))
    print(json.dumps(s)); print(f"report: {out / 'report.md'}")


def judge_job(r, c, terms):
    rd, q = r["read"], r["question"]
    objs = " or ".join(o for o in (rd.get("objective"), rd.get("also_objective")) if o and o != "none")
    also = f" (also called: {', '.join(terms)})" if terms else ""
    return (JUDGE_SYSTEM, f"Question: {q}\nQuestion's objective: {objs}\nMain topic: {rd['topics'][0]}{also}\n"
                          f"Aspects: {'; '.join(rd['aspects']) or 'none'}\nSpecific thing asked: {rd.get('specific', '')}\n\n"
                          f"Study path:\n{card_brief('S', c)}", judge_schema(rd["aspects"]))


def judge_into(rows, texts, pools=None):
    """The judge's verdicts, in job order, into each row's judged list (pools: the cards judged per row; default
    each row's pool)."""
    verdicts = iter(answer.parse(t) or {} for t in texts)
    for r, pool in zip(rows, pools or [r["pool"] for r in rows]):
        for c in pool:
            v = next(verdicts)
            # covers: the main topic first (required to be kept, with words from the card's title, topic, start or
            # result that show it), then the aspects the study also works on
            main_ok = bool(v.get("covers_main_topic")) and found_in(v.get("topic_quote"), core_text(c))
            if v.get("covers_main_topic") and not main_ok:
                r.setdefault("topic_not_shown", []).append(c["pmcid"])
            cov = ([r["read"]["topics"][0]] if main_ok else []) + \
                  [t for t in dict.fromkeys(v.get("covers_aspects") or []) if t in r["read"]["aspects"]]
            r["judged"].append((c, bool(v.get("same_objective")), cov, bool(v.get("answers_specific"))))


_TOPIC_TERMS = None


def topic_terms_for(text):
    """Narrower terms and synonyms (rules.tsv category topic_term) for every row whose words all appear in the text."""
    global _TOPIC_TERMS
    if _TOPIC_TERMS is None:
        _TOPIC_TERMS = []
        here = os.path.dirname(os.path.abspath(__file__))
        for f in (os.path.join(here, "rules.tsv"), os.path.join(here, "..", "inst", "agent", "rules.tsv")):
            if os.path.exists(f):
                for line in open(f, encoding="utf-8"):
                    p = line.rstrip("\n").split("\t")
                    if len(p) >= 4 and p[0] == "topic_term":
                        _TOPIC_TERMS.append((set(retrieve.tokens(p[1])), [x.strip() for x in p[3].split(";") if x.strip()]))
                break
    words = set(retrieve.tokens(text))
    return list(dict.fromkeys(t for need, ts in _TOPIC_TERMS if need and need <= words for t in ts))


def answer_all(qs, cards, corpus_ix, be, n_pool=40, n_keep=10, n_widen=3):
    """The advisor for a list of questions over a list of cards; returns one row per question (see report_text).
    corpus_ix needs only .vocab and .idf (retrieve.Index, or IdfTable for a slim deployment)."""
    reads = [answer.parse(t) or {} for t in be.run([(READ_SYSTEM, q, READ_SCHEMA) for q in qs])]
    rows, jobs = [], []
    for i, (q, rd) in enumerate(zip(qs, reads), 1):
        rd["search_terms"] = rd.get("search_terms") or []
        main = rd.get("main_topic") or q[:40]
        aspects = [x for x in dict.fromkeys(rd.get("aspects") or []) if x and x != main]
        rd["topics"] = [main, *aspects]; rd["aspects"] = aspects
        # cards on the question's organism (v2 cards name it; v1 cards, carded for one organism, have none and stay)
        mine = organism_cards(cards, rd.get("organism") or [])
        r_org = "named" if rd.get("organism") else "none named"
        if rd.get("organism") and not mine:
            mine, r_org = cards, "no card on this organism; all organisms searched"
        cix = CardIndex(mine, corpus_ix)
        aspect_words = {w for x in aspects for w in retrieve.tokens(x)}
        terms = [t for t in dict.fromkeys(rd.get("search_terms") or [])
                 if t and t != main and not (set(retrieve.tokens(t)) & aspect_words)]
        rd["search_terms"] = terms
        ranked = cix.rank(" ".join([q, main, main, *terms, *aspects, rd.get("specific", "")]), n_pool * 5)
        # a candidate must hold every word of the main topic or of one of its search terms (so "heavy rain" does not
        # match "heavy metal"); if that leaves fewer than 5, the word ranking alone decides
        phrases = [set(retrieve.tokens(x)) for x in [main, *terms] if retrieve.tokens(x)]
        whole = [c for c in ranked if any(p <= set(cix.toks[cix.pos[id(c)]]) for p in phrases)]
        pool = (whole if len(whole) >= 5 else ranked)[:n_pool]
        rows.append({"q": i, "question": q, "read": rd, "pool": pool, "organism_cards": len(mine), "organism_note": r_org,
                     "cix": cix, "judged": []})
        jobs += [judge_job(rows[-1], c, terms) for c in pool]
    judge_into(rows, be.run(jobs))
    # widening: a question with fewer than n_widen studies kept is searched again with the vocabulary's narrower terms
    # and synonyms for its topic (rules.tsv topic_term), and only the new candidates are judged
    jobs, wide = [], []
    for r in rows:
        if sum(1 for _, same, cov, _ in r["judged"] if same and cov and cov[0] == r["read"]["topics"][0]) >= n_widen:
            continue
        extra = [t for t in topic_terms_for(r["question"] + " " + r["read"]["topics"][0]) if t not in r["read"]["search_terms"]]
        if not extra:
            continue
        seen = {c["pmcid"] for c in r["pool"]}
        cix = r["cix"]
        ranked = [c for c in cix.rank(" ".join([r["read"]["topics"][0], *extra, *r["read"]["aspects"]]), n_pool * 5) if c["pmcid"] not in seen]
        phrases = [set(retrieve.tokens(x)) for x in extra if retrieve.tokens(x)]
        new = [c for c in ranked if any(p <= set(cix.toks[cix.pos[id(c)]]) for p in phrases)][:n_pool]
        r["widened"] = extra
        r["pool"] = r["pool"] + new
        wide.append((r, new))
        jobs += [judge_job(r, c, r["read"]["search_terms"] + extra) for c in new]
    if jobs:
        judge_into([w for w, _ in wide], be.run(jobs), pools=[n for _, n in wide])
    plan_jobs, value_jobs, draft_jobs = [], [], []
    for r in rows:
        judged = r.pop("judged")
        keep = [x for x in judged if x[1] and x[2] and x[2][0] == r["read"]["topics"][0]]
        keep.sort(key=lambda x: (not x[3], len(x[2]) < len(r["read"]["topics"])))
        keep = keep[:n_keep]
        r["kept"] = [{"sid": f"S{k}", "card": c, "covers": None if len(cov) == len(r["read"]["topics"]) else cov, "specific": sp}
                     for k, (c, _, cov, sp) in enumerate(keep, 1)]
        r["other_objective"] = [c for c, same, cov, _ in judged if not same and cov and cov[0] == r["read"]["topics"][0]][:3]
        # method templates: studies with the question's objective on other topics (e.g. breeding schemes for another
        # trait when no low-N breeding study exists), chosen by the card's own objective, best-documented first
        kept_ids = {c["pmcid"] for c, *_ in keep}
        obj = {r["read"].get("objective"), r["read"].get("also_objective")} - {None, "none"}
        topic_words = {t for x in [r["read"]["topics"][0], *r["read"].get("search_terms", [])] for t in retrieve.tokens(x)}
        method_src = " ".join(r["read"]["aspects"]) or " ".join([r["question"], r["read"].get("specific", "")])
        method_q = " ".join(t for t in retrieve.tokens(method_src) if t not in topic_words)
        ranked = [c for c in r["cix"].rank(method_q, 300) if c.get("objective") in obj and c["pmcid"] not in kept_ids]
        rest = sorted([c for c in r["cix"].cards if c.get("objective") in obj and c["pmcid"] not in kept_ids and c not in ranked],
                      key=lambda c: (-len(c.get("steps", [])), not c["outcome"].get("verified")))
        r["templates"] = (ranked + rest)[:3]
        r["template_ids"] = {f"T{k}": c for k, c in enumerate(r["templates"], 1)}
        r.pop("pool"); r.pop("cix")
        # routes: one plan per approach of the kept studies (largest first, at most 3); with no kept study, the
        # templates' approaches. Each route sees its own studies and the templates of the same approach (or all
        # templates when none matches).
        groups = {}
        for k in r["kept"]:
            groups.setdefault(k["card"]["approach"], []).append(k["sid"])
        if not groups:
            for t, c in r["template_ids"].items():
                groups.setdefault(c["approach"], [])
        r["routes"] = []
        nt = len(r["read"]["topics"])
        fit = {k["sid"]: (k["specific"], len(k["covers"]) if k["covers"] else nt) for k in r["kept"]}
        # routes in order of how well their studies fit the question (the specific thing asked, then the topics
        # covered), then by number of studies
        rank = lambda sids: (-max((fit[x][0] for x in sids), default=False), -max((fit[x][1] for x in sids), default=0), -len(sids))
        for appr, sids in sorted(groups.items(), key=lambda x: rank(x[1]))[:3]:
            tids = [t for t, c in r["template_ids"].items() if c["approach"] == appr] or list(r["template_ids"])
            r["routes"].append({"approach": appr, "sids": sids, "tids": tids, "question": r["question"]})
        by = {**{k["sid"]: k["card"] for k in r["kept"]}, **r["template_ids"]}
        for route in r["routes"]:
            briefs = "\n\n".join([card_brief(sid, by[sid]) for sid in route["sids"]] +
                                   [card_brief(t, by[t]) + "\n(method template: same objective, another topic)" for t in route["tids"]])
            plan_jobs.append((route, (PLAN_SYSTEM, f"Question: {r['question']}\nSpecific thing asked: {r['read'].get('specific', '')}\n"
                                                   f"Route: {route['approach'].replace('_', ' ')}\n\nStudy paths:\n\n{briefs}", PLAN_SCHEMA), by))
            route["draft"] = route_draft(route, by)
            draft_jobs.append((route, by, (DRAFT_SYSTEM, f"Question: {r['question']}\n\nStudy paths:\n\n{briefs}", DRAFT_SCHEMA)))
        if r["read"].get("asks_for_value") and r["kept"]:
            value_jobs.append((r, (VALUE_SYSTEM, f"Question: {r['question']}\n\nStudy paths:\n\n" +
                                   "\n\n".join(card_brief(k["sid"], k["card"]) for k in r["kept"]), VALUE_SCHEMA)))
    plans = be.run([j for _, j, _ in plan_jobs])
    for (route, by, _), t in zip(draft_jobs, be.run([j for _, _, j in draft_jobs])):
        route["draft"]["factors"] = check_factors((answer.parse(t) or {}).get("factors"), by)
    step_jobs = []
    for (route, _, by), t in zip(plan_jobs, plans):
        route["plan"] = answer.parse(t) or {"steps": [], "decide": []}
        for st in route["plan"]["steps"]:
            st["from"] = [s for s in st.get("from") or [] if s in by]
            # every step is checked once for a concrete value (with its first path, or alone)
            cited = st["from"] or [None]
            for s in cited:
                path = card_brief(s, by[s]) if s else "(none)"
                step_jobs.append((st, s, (STEP_SYSTEM, f"Question: {route['question']}\nPlan step: {st['step']}\n\nStudy path:\n{path}", STEP_SCHEMA)))
    for (st, s, _), t in zip(step_jobs, be.run([j for _, _, j in step_jobs])):
        v = answer.parse(t) or {}
        if s and not v.get("in_path"):
            st.setdefault("not_in", []).append(s)
        st["has_value"] = st.get("has_value", False) or bool(v.get("has_value"))
        st["serves"] = st.get("serves", False) or bool(v.get("serves_question"))
    for (route, _, _) in plan_jobs:
        steps = route["plan"]["steps"]
        route["dropped_steps"] = [st["step"] for st in steps if not st.get("has_value")]
        route["plan"]["steps"] = [st for st in steps if st.get("has_value")]
        for st in route["plan"]["steps"]:
            st["from"] = [s for s in st["from"] if s not in st.get("not_in", [])]
    for (r, _), t in zip(value_jobs, be.run([j for _, j in value_jobs])):
        by = {k["sid"]: k["card"] for k in r["kept"]}
        vals = (answer.parse(t) or {}).get("values") or []
        r["values"] = [v for v in vals if v.get("path") in by and found_in(v.get("quote"), all_text(by[v["path"]]))]
        r["values_unchecked"] = len(vals) - len(r["values"])
    return rows


def template_lines(r):
    """Paths with the same objective on other topics, shown as method templates, never as evidence for the topic."""
    if not r.get("templates"):
        return []
    L = ["", f"### How others did the same kind of study on other topics (method templates, not evidence for {', '.join(r['read']['topics'])})", ""]
    for k, c in enumerate(r["templates"], 1):
        L += render_card(f"T{k}", c, [c.get("topic", "")])
    return L


def report(rows, path, meta):
    Path(path).write_text(report_text(rows, meta), encoding="utf-8")


def report_text(rows, meta):
    L = [f"# BioCore advisor (study paths): {meta['version']}, model {meta.get('model', '')}, {meta['cards']} study paths, job {meta['job']}", ""]
    for r in rows:
        rd = r["read"]
        L += [f"## Q{r['q']}. {r['question']}", "",
              f"Read as: objective **{rd.get('objective')}**, main topic **{rd['topics'][0]}**" +
              (f" (searched as: {', '.join(rd['search_terms'])})" if rd.get("search_terms") else "") +
              (f", also {', '.join(rd['aspects'])}" if rd.get("aspects") else "") + f"; specifically: {rd.get('specific', '')}. "
              f"Organism: {', '.join(rd.get('organism') or []) or 'none named'} ({r['organism_cards']} study paths; {r['organism_note']}).", ""]
        if r.get("widened"):
            L += [f"*Few studies used the question's own words, so the search was widened to: {', '.join(r['widened'])}.*", ""]
        if not r["kept"]:
            L += [f"**No study in our papers has this objective ({rd.get('objective')}) on these topics.**", ""]
            if r["other_objective"]:
                L += ["Closest studies, with a different objective (shown as such, not as an answer):"]
                for c in r["other_objective"]:
                    L += [f"- [{c['pmcid']}]({link(c['pmcid'])}) {c['objective']}, {c['approach']}: {c['title']}"]
            L += template_lines(r)
            if r.get("routes"):
                L += ["", "### For your case (from method templates and BioCore's suggestions)", ""]
                L += route_lines(r)
            L += [""]
            continue
        L += ["### What published studies did (each path from one paper)", ""]
        groups = {}
        for k in r["kept"]:
            c = k["card"]; groups.setdefault((c["approach"], c["outcome"]["direction"]), []).append(k)
        nt = len(rd["topics"])
        gkey = lambda ks: (-any(k["specific"] for k in ks), -max(len(k["covers"]) if k["covers"] else nt for k in ks), -len(ks))
        for (appr, dirn), ks in sorted(groups.items(), key=lambda x: gkey(x[1])):
            meas = traits.summary(TRAITS, [(k["sid"], k["card"]["outcome"]["measure"]) for k in ks])
            L += [f"- **{appr.replace('_', ' ')}** → {dirn.replace('_', ' ')}: {meas} — **{len(ks)} stud{'y' if len(ks) == 1 else 'ies'}**" +
                  (" (addresses the specific question)" if any(k["specific"] for k in ks) else "")]
            for k in ks:
                L += render_card(k["sid"], k["card"], k["covers"])
        if r.get("topic_not_shown"):
            L += ["", f"*{len(r['topic_not_shown'])} more paper(s) matched {rd['topics'][0]} only in a methods step and were left out.*"]
        if r.get("values"):
            ids = {k["sid"]: k["card"]["pmcid"] for k in r["kept"]}
            L += ["", "### Numbers the studies report", ""]
            L += [f"- **{v['value']}** ({v['path']}, {ids[v['path']]}) — \"{v['quote']}\"" for v in r["values"]]
        L += template_lines(r)
        L += ["", "### For your case", ""]
        L += route_lines(r)
        decide = list(dict.fromkeys(d for ro in r.get("routes", []) for d in ro["plan"].get("decide", [])))[:8]
        L += ["", "### What you must decide", ""] + [f"- {d}" for d in decide] + [""]
    return "\n".join(L)


def draft_lines(route, ids):
    """The design draft Biodes starts from for this route, each value with the studies it comes from."""
    dr = route.get("draft") or {}
    f, src = dr.get("fields", {}), dr.get("sources", {})
    names = {"design.chosen": "layout", "design.reps": "replicates", "experimental_unit": "treatments on",
             "measurement_unit": "measured on", "primary_outcome.name": "response"}
    cite = lambda xs: ", ".join(f"{x} ({ids[x]})" for x in xs)
    bits = [f"{names[k]} **{v}** ({cite(src[k])})" for k, v in f.items()]
    bits += [f"{x['name']}: **{', '.join(x['levels'])}** ({cite([x['from']])}: \"{x['quote']}\")" for x in dr.get("factors", [])]
    return ["", "*Design draft for Biodes (from these studies):* " + "; ".join(bits)] if bits else []


def route_lines(r):
    """One short plan per route (approach), each step with the paths it comes from."""
    ids = {**{k["sid"]: k["card"]["pmcid"] for k in r["kept"]}, **{t: c["pmcid"] for t, c in r.get("template_ids", {}).items()}}
    L = []
    for n, route in enumerate(r.get("routes", [])):
        based = ", ".join(route["sids"]) or "method templates " + ", ".join(route["tids"])
        L += [f"**Route {chr(65 + n)}: {route['approach'].replace('_', ' ')}** (based on {based})", ""]
        for k, st in enumerate(route["plan"]["steps"], 1):
            src = ", ".join(f"{s} ({ids[s]}{', method template' if s.startswith('T') else ''})" for s in st["from"]) or "BioCore's suggestion"
            L += [f"{k}. {st['step']} *({src})*" + ("" if st.get("serves", True) else " — *optional: serves the cited study's own aim more than your question*")]
        if not route["plan"]["steps"]:
            L += ["(no concrete step could be drawn from these studies)"]
        L += draft_lines(route, ids)
        L += [""]
    return L


class Fake:
    def run(self, jobs):
        out = []
        for _, u, sc in jobs:
            if sc is READ_SCHEMA:
                out.append(json.dumps({"organism": ["maize"], "objective": "test_treatment", "main_topic": "nitrogen", "aspects": [],
                                       "specific": "N rate", "asks_for_value": True, "also_objective": "none", "search_terms": []}))
            elif "same_objective" in sc.get("properties", {}):
                out.append(json.dumps({"same_objective": "test_treatment" in u, "covers_main_topic": True, "covers_aspects": [],
                                       "topic_quote": "nitrogen", "answers_specific": True}))
            elif sc is DRAFT_SCHEMA:
                out.append(json.dumps({"factors": [{"name": "nitrogen rate", "levels": ["0", "150", "999"], "from": "S1", "quote": "yield"},
                                                   {"name": "made up", "levels": ["a", "b"], "from": "S9", "quote": "x"}]}))
            elif sc is VALUE_SCHEMA:
                out.append(json.dumps({"values": [{"path": "S1", "value": "yield", "quote": "yield"},
                                                  {"path": "S1", "value": "999 kg", "quote": "999 kg/ha invented"}]}))
            elif sc is PLAN_SCHEMA:
                out.append(json.dumps({"steps": [{"step": "grow B73 at two N rates", "from": ["S1"]}, {"step": "add a drought factor", "from": ["S1"]},
                                                 {"step": "Experimental design", "from": []}], "decide": ["N rates"]}))
            else:
                out.append(json.dumps({"in_path": "drought" not in u, "has_value": "Experimental design" not in u, "serves_question": "drought" not in u}))
        return out


if __name__ == "__main__":
    main()
