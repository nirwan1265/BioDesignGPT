"""Study paths (cards v3: techniques added; v2 added organism and genes): one card per paper, start -> steps -> outcome, every part quoted from that paper.

A path card is what one study did, in order, so an answer can show a design that really existed instead of one
assembled from scattered passages:
  objective  what the study set out to do (develop a variety, find genes, test a treatment, ...)
  approach   how (breeding and selection, a mapping population, a treatment trial, a survey, omics, ...)
  topic      the factor or trait it is about, in the paper's words
  start      the starting material, with a quote
  steps      what was done, in order (crossing, selection, generations, treatments and their levels, setting,
             layout and replication, measurements, analysis), each with a quote
  outcome    what was found: the measure, its direction (increased, decreased, no change, mixed, identified) and
             a quote, normally from the abstract
The pinned 72B writes the card from the title, abstract and methods text under a JSON schema; code then checks
every quote word for word (whitespace ignored; a drifted ending is cut, see answer.verified_quote) against that
paper's own text. A step whose quote fails is dropped; a start or outcome whose quote fails is kept but marked
unverified. Nothing is repaired.
Techniques (v3): the layout, the population, the assays and the analyses, each from a fixed list read from
techniques.tsv (with the exact words), so a card links to what the suite can do: the StudyForge layout, the
Simitall route or mating scheme and the Bioana data type for that value (the table's columns; empty = not
supported yet). An assay or analysis whose quote fails is dropped; a layout or population whose quote fails is
kept, marked unverified, and gets no links.
    python advisor/paths.py --index INDEX_DIR --abstracts ABSTRACTS.jsonl --out $BASE/advisor_index/paths_maize_<job>.jsonl
The output is never overwritten.
"""
import argparse, json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import answer, retrieve  # noqa: E402

OBJECTIVES = ["develop_variety", "find_genes", "test_treatment", "compare_genotypes", "compare_groups", "natural_variation",
              "mechanism", "diagnose_or_predict", "method_development", "other"]
APPROACHES = ["breeding_selection", "mapping_population", "association_panel", "treatment_trial", "cohort_followup",
              "case_control_or_cross_sectional", "field_survey", "omics_profiling", "mutant_or_transgenic",
              "molecular_assay", "modeling", "other"]
SETTINGS = ["field", "greenhouse", "growth_chamber", "hydroponic", "laboratory", "animal_housing", "clinical_or_community",
            "mixed", "not_stated"]
DIRECTIONS = ["increased", "decreased", "no_change", "mixed", "identified", "not_stated"]
Q = {"type": "string", "maxLength": 250}


def read_techniques(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "techniques.tsv")):
    """field -> [(value, definition, {studyforge, simitall, bioana})] from techniques.tsv."""
    out = {}
    with open(path, encoding="utf-8") as f:
        head = f.readline().rstrip("\n").split("\t")
        for line in f:
            r = dict(zip(head, line.rstrip("\n").split("\t")))
            out.setdefault(r["field"], []).append((r["value"], r["definition"],
                                                   {k: r.get(k, "") for k in ("studyforge", "simitall", "bioana")}))
    return out


TECH = read_techniques()
VALUES = {f: [v for v, _, _ in rows] for f, rows in TECH.items()}
LINKS = {(f, v): {k: x for k, x in links.items() if x} for f, rows in TECH.items() for v, _, links in rows}


def _item(field, extra=None):
    props = {"kind": {"enum": VALUES[field]}, "name": {"type": "string", "maxLength": 80}, "quote": Q}
    props.update(extra or {})
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


TECH_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["layout", "population", "assays", "analyses"],
    "properties": {
        "layout": _item("layout", {"replication": {"type": "string", "maxLength": 80},
                                   "allocation_unit": {"type": "string", "maxLength": 60},
                                   "measured_unit": {"type": "string", "maxLength": 60}}),
        "population": _item("population", {"size": {"type": "string", "maxLength": 60}}),
        "assays": {"type": "array", "maxItems": 6, "items": _item("assay")},
        "analyses": {"type": "array", "maxItems": 6, "items": _item("analysis", {"software": {"type": "string", "maxLength": 60}})},
    },
}
PATH_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["organism", "objective", "approach", "topic", "start", "steps", "setting", "genes", "techniques", "outcome"],
    "properties": {
        "organism": {"type": "object", "additionalProperties": False, "required": ["name", "quote"],
                     "properties": {"name": {"type": "string", "maxLength": 80}, "quote": Q}},
        "genes": {"type": "array", "maxItems": 10, "items": {
            "type": "object", "additionalProperties": False, "required": ["name", "role", "quote"],
            "properties": {"name": {"type": "string", "maxLength": 60},
                           "role": {"enum": ["studied", "candidate", "marker_or_reference", "transgene"]}, "quote": Q}}},
        "techniques": TECH_SCHEMA,
        "objective": {"enum": OBJECTIVES}, "approach": {"enum": APPROACHES},
        "topic": {"type": "string", "maxLength": 80},
        "start": {"type": "object", "additionalProperties": False, "required": ["what", "quote"],
                  "properties": {"what": {"type": "string", "maxLength": 200}, "quote": Q}},
        "steps": {"type": "array", "maxItems": 8, "items": {
            "type": "object", "additionalProperties": False, "required": ["step", "quote"],
            "properties": {"step": {"type": "string", "maxLength": 200}, "quote": Q}}},
        "setting": {"enum": SETTINGS},
        "outcome": {"type": "object", "additionalProperties": False, "required": ["measure", "direction", "what", "quote"],
                    "properties": {"measure": {"type": "string", "maxLength": 80}, "direction": {"enum": DIRECTIONS},
                                   "what": {"type": "string", "maxLength": 250}, "quote": Q}}},
}
SYSTEM = (
    "You turn one published study into its path: what it started from, what it did in order, and what it found. "
    "objective: what the study set out to do: develop_variety (breed or select an improved line, hybrid or variety), "
    "find_genes (map or identify genes or loci), test_treatment (effect of a treatment, intervention, drug, diet, dose, "
    "rate, timing or management that the investigators assigned), compare_genotypes (compare existing lines, varieties, "
    "strains or breeds), compare_groups (compare existing groups the investigators did not assign: healthy vs diseased, "
    "cases vs controls, exposed vs unexposed), natural_variation (observe variation without applying treatments), "
    "mechanism (how a gene, protein or pathway works), diagnose_or_predict (accuracy of a test, marker or model for "
    "diagnosis, prognosis or prediction), method_development, other. approach: "
    "how it did it: breeding_selection (crossing, backcrossing, recurrent or genomic selection, testcrosses), "
    "mapping_population (biparental, RIL, NAM, MAGIC, F2 used to map loci), association_panel (a panel of unrelated "
    "lines scanned with markers, GWAS), treatment_trial (treatments assigned by the investigators to plants, animals, "
    "people, cells or plots: rates, doses, diets, drugs, products, stresses; randomized trials included), "
    "cohort_followup (following people or animals over time without assigning treatments), "
    "case_control_or_cross_sectional (comparing existing groups, or sampling once, without assigning treatments), "
    "field_survey (observing existing fields, farms, sites or wild populations without applying treatments), "
    "omics_profiling (transcriptome, proteome, metabolome profiling), mutant_or_transgenic, molecular_assay "
    "(binding, promoter, enzyme or cell assays), modeling, other. setting: where it was done (animal_housing = pens, "
    "cages, tanks, barns; clinical_or_community = hospitals, clinics, homes, schools). organism: the species studied, Latin name if given, "
    "with the exact words. topic: the factor or trait it is about, in the paper's words. start: the starting material "
    "(lines, varieties, populations, strains) with the exact words that name it. steps: what was done, in order: "
    "crossing and population development, selection and its cycles, generations, treatments with their levels, "
    "setting, layout and replication, measurements, analysis; one step each, with the exact words that show it. "
    "genes: genes the study names (symbols or IDs as written), with their role: studied (the study's focus), "
    "candidate (found or proposed by it), marker_or_reference (reference or housekeeping genes, markers), transgene; "
    "empty if none. "
    "techniques: layout (how units were arranged: " + "; ".join(f"{v} = {d}" for v, d, _ in TECH["layout"]) + "), with "
    "the replication as written, the allocation unit (what a treatment was assigned to: plot, pot, cage, pen, tank, "
    "litter, patient, cluster) and the measured unit (what was measured: plant, leaf, animal, sample, biopsy), which "
    "can differ; population (the material's structure: "
    + "; ".join(f"{v} = {d}" for v, d, _ in TECH["population"]) + "), with its size as written; assays (what was "
    "measured: " + "; ".join(f"{v} = {d}" for v, d, _ in TECH["assay"]) + "); analyses (the statistics: "
    + "; ".join(f"{v} = {d}" for v, d, _ in TECH["analysis"]) + "), with the method and software as written. "
    "name is the technique in the paper's words; each has the exact words that show it; use not_stated, "
    "not_applicable or empty lists when the text does not say. "
    "outcome: what the study found for its main measure, with the direction and the exact words, usually from the "
    "abstract; direction not_stated if the text gives no result. Every quote is the shortest exact words (under 200 "
    "characters) copied from the title, abstract or methods given; never write 'not stated' as a quote.")


def text_of(paper, abstract, limit=24000):
    methods = retrieve.read_text(paper["path"])[:limit]
    return f"Title: {paper['title']}\n\nAbstract: {abstract or '(none)'}\n\nMethods: {methods}"


def verify(card, source):
    """Quotes checked against the paper's own title + abstract + methods; failed steps dropped, start/outcome marked."""
    out = dict(card, checks=[])
    v = answer.verified_quote(card["start"].get("quote"), source)
    out["start"] = dict(card["start"], quote=v or card["start"].get("quote"), verified=v is not None)
    steps = []
    for s in card.get("steps") or []:
        v = answer.verified_quote(s.get("quote"), source)
        if v is None:
            out["checks"].append(f"step dropped, quote not in the paper: {s.get('step', '')}")
        else:
            steps.append(dict(s, quote=v))
    out["steps"] = steps
    v = answer.verified_quote(card["outcome"].get("quote"), source)
    out["outcome"] = dict(card["outcome"], quote=v or card["outcome"].get("quote"), verified=v is not None)
    if "organism" in card:
        v = answer.verified_quote(card["organism"].get("quote"), source)
        out["organism"] = dict(card["organism"], verified=v is not None)
    genes = []
    for g in card.get("genes") or []:
        # a gene is kept only if its name itself appears in the paper (whitespace ignored) and its quote checks out
        v = answer.verified_quote(g.get("quote"), source)
        if v is not None and answer.nospace(g.get("name")) and answer.nospace(g["name"]) in answer.nospace(source):
            genes.append(dict(g, quote=v))
        else:
            out["checks"].append(f"gene dropped, name or quote not in the paper: {g.get('name', '')}")
    out["genes"] = genes
    if "techniques" in card:
        out["techniques"] = verify_techniques(card["techniques"], source, out["checks"])
    return out


def verify_techniques(t, source, checks):
    """Assays and analyses need their quote in the paper; layout and population are kept but marked. Verified
    values get their suite links from techniques.tsv."""
    out = {}
    for field, key in (("layout", "layout"), ("population", "population")):
        x = dict(t.get(key) or {})
        v = answer.verified_quote(x.get("quote"), source) if x.get("quote") else None
        x["quote"] = v or x.get("quote", "")
        x["verified"] = v is not None
        x["links"] = LINKS.get((field, x.get("kind")), {}) if v is not None else {}
        out[key] = x
    defs = {d.lower() for rows in TECH.values() for _, d, _ in rows}
    for field, key in (("assay", "assays"), ("analysis", "analyses")):
        kept = []
        for x in t.get(key) or []:
            if (x.get("name") or "").strip().lower() in defs:
                checks.append(f"{field} dropped, name copied from the instructions: {x.get('name')}")
                continue
            v = answer.verified_quote(x.get("quote"), source)
            if v is None:
                checks.append(f"{field} dropped, quote not in the paper: {x.get('name', '')}")
            else:
                kept.append(dict(x, quote=v, links=LINKS.get((field, x.get("kind")), {})))
        out[key] = kept
    return out


class FakePaths:
    def run(self, jobs):
        return [json.dumps({"organism": {"name": "Zea mays", "quote": u.split("Methods: ", 1)[1][:30]},
                            "genes": [{"name": "B73", "role": "studied", "quote": "Maize inbred lines B73"},
                                      {"name": "ZmFAKE1", "role": "candidate", "quote": "ZmFAKE1 was cloned"}],
                            "objective": "test_treatment", "approach": "treatment_trial", "topic": "nitrogen",
                            "start": {"what": "lines", "quote": u.split("Methods: ", 1)[1][:40]},
                            "steps": [{"step": "made up", "quote": "not in the paper at all here"}],
                            "techniques": {
                                "layout": {"kind": "rcbd", "name": "RCBD", "replication": "3", "allocation_unit": "plot", "measured_unit": "plant",
                                           "quote": u.split("Methods: ", 1)[1][:25]},
                                "population": {"kind": "diversity_panel", "name": "panel", "size": "", "quote": "no such words"},
                                "assays": [{"kind": "rnaseq", "name": "RNA-seq", "quote": u.split("Methods: ", 1)[1][:20]},
                                           {"kind": "qpcr", "name": "qPCR", "quote": "made-up words here"}],
                                "analyses": []},
                            "setting": "field", "outcome": {"measure": "yield", "direction": "not_stated", "what": "", "quote": "nothing like this"}})
                for _, u, _ in jobs]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True)
    ap.add_argument("--abstracts", required=True, help="fetch_abstracts.py output; its papers are the ones carded")
    ap.add_argument("--out", required=True)
    ap.add_argument("--backend", default="vllm", choices=["vllm", "fake"])
    ap.add_argument("--max-num-seqs", type=int, default=32)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--shard", default="", help="K/N: card every N-th paper starting at K (0-based), for parallel jobs")
    ap.add_argument("--pmcids", default="", help="a file of PMCIDs: card only these (e.g. papers whose card failed)")
    ap.add_argument("--chunk", type=int, default=256, help="papers per batch; each batch is written before the next starts")
    ap.add_argument("--resume", action="store_true",
                    help="if --out exists, add to it and skip the papers already in it (a timed-out shard resubmitted)")
    a = ap.parse_args()
    done = set()
    if os.path.exists(a.out):
        if not a.resume:
            sys.exit(f"{a.out} exists; never overwritten (use --resume to add the missing papers)")
        done = {r["pmcid"] for r in map(json.loads, filter(str.strip, open(a.out, encoding="utf-8"))) if "error" not in r}
    papers = {json.loads(l)["pmcid"]: json.loads(l) for l in open(os.path.join(a.index, "papers.jsonl"), encoding="utf-8")}
    absr = [json.loads(l) for l in open(a.abstracts, encoding="utf-8")]
    todo = [(papers[r["pmcid"]], r.get("abstract", "")) for r in absr if r["pmcid"] in papers]
    if a.shard:
        k, n = (int(x) for x in a.shard.split("/"))
        todo = todo[k::n]
    if a.limit:
        todo = todo[:a.limit]
    if a.pmcids:
        want = {l.strip() for l in open(a.pmcids) if l.strip()}
        todo = [x for x in todo if x[0]["pmcid"] in want]
    n_all = len(todo)
    todo = [x for x in todo if x[0]["pmcid"] not in done]
    print(f"{n_all} papers in this shard, {len(done)} already carded, {len(todo)} to do", flush=True)
    if a.backend == "fake":
        be = FakePaths()
    else:
        be = answer.Teacher(a.max_num_seqs, max_model_len=16384)
        be.params[id(PATH_SCHEMA)] = be._mk(PATH_SCHEMA, 3000)
    t0 = time.time()
    n_ok = n_steps = n_drop = 0
    with open(a.out, "a" if os.path.exists(a.out) else "x", encoding="utf-8") as f:   # exists only with --resume
      for c0 in range(0, len(todo), a.chunk):
        part = todo[c0:c0 + a.chunk]
        sources = [text_of(p, ab) for p, ab in part]
        texts = be.run([(SYSTEM, s, PATH_SCHEMA) for s in sources])
        for (p, ab), src, t in zip(part, sources, texts):
            card = answer.parse(t)
            row = {"pmcid": p["pmcid"], "title": p["title"], "year": p.get("year", ""), "has_abstract": bool(ab)}
            if card is None:
                row["error"] = "the card is not valid JSON"
            else:
                v = verify(card, src)
                row.update(v); n_ok += 1; n_steps += len(v["steps"]); n_drop += len(v["checks"])
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        print(f"  {c0 + len(part)} / {len(todo)} carded, {round(time.time() - t0)} s", flush=True)
    print(json.dumps({"papers": len(todo), "cards": n_ok, "steps_kept": n_steps, "steps_dropped": n_drop,
                      "seconds": round(time.time() - t0, 1), "out": a.out}))


if __name__ == "__main__":
    main()
