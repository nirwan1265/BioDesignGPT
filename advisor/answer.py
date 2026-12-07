"""Answer design questions from published methods passages: the BioCore advisor test.

For each question: the 72B reads it into search words (organism, factors, traits); retrieve.py finds the closest
papers (each must name the organism and every factor) and
their best methods passages; the pinned 72B teacher (1) judges each paper's relevance to the question and only
relevant papers go on, (2) writes a structured answer under a JSON schema, (3) judges every published fact and
every option that claims a cited paper used it. Code checks quotes and writes a report to review.

The answer has three parts:
  published  what the retrieved studies did (plant or animal material, treatments, setting, layout,
             measurements, population, sample sizes), each with a quote copied from one numbered passage;
  options    designs the researcher could consider, each marked published (a cited passage used it) or
             suggestion (BioCore's idea, not something a cited paper did);
  decide     what the researcher must settle before a design can be fixed.
Checks (never repairs, all listed in the report):
  quote      a published fact whose quote is not word for word in its passage (or that passage's title) is dropped;
  support    a published fact the judge finds its quote does not state, or not useful for the question, is dropped;
  option     an option marked published without a shown passage, or whose cited study the judge finds did not use
             it for a comparable question, becomes a suggestion with the reason;
  names      line- or strain-like codes (letters with digits and a capital, e.g. a line name) in no passage and not
             in the question are flagged.

    python advisor/answer.py --index INDEX_DIR --questions advisor/questions/FILE.txt --out-root RUNS --job-id ID [--backend fake]
Writes RUNS/advisor_<file>_<ID>/ (answers.jsonl, report.md, review.tsv, passages.jsonl); refuses an existing folder.
passages.jsonl holds the full passages shown to the model and stays on the cluster; report.md quotes only the
checked quotes.
"""
import argparse, json, os, re, sys, time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retrieve  # noqa: E402

TEACHER = "Qwen/Qwen2.5-72B-Instruct-AWQ"
REVISION = "698703eae6604af048a3d2f509995dc302088217"
VERSION = "advisor_v7"  # v7: facts judged for support only (topic is per paper); suggestions judged; quotes cut where the copy drifts. Was v6  # v6: the judge picks which of the question's topics a study covers; direct, then partial papers; space-insensitive quotes. Was v5  # v5: option parts separate, taken only from the cited study; foreign characters flagged; topic words used by half the corpus not required
KINDS = ["material", "treatment", "setting", "layout", "measurement", "population", "sample_size"]

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["published", "options", "decide"],
    "properties": {
        "published": {"type": "array", "maxItems": 12, "items": {
            "type": "object", "additionalProperties": False, "required": ["kind", "what", "quote", "passage"],
            "properties": {"kind": {"enum": KINDS}, "what": {"type": "string", "maxLength": 300},
                           "quote": {"type": "string", "minLength": 10, "maxLength": 250}, "passage": {"type": "string", "pattern": "P[0-9]+"}}}},
        "options": {"type": "array", "maxItems": 5, "items": {
            "type": "object", "additionalProperties": False,
            "required": ["design", "material", "treatments", "layout", "replication", "why", "basis", "passages"],
            "properties": {"design": {"type": "string", "maxLength": 120},
                           "material": {"type": "string", "maxLength": 160}, "treatments": {"type": "string", "maxLength": 160},
                           "layout": {"type": "string", "maxLength": 160}, "replication": {"type": "string", "maxLength": 120},
                           "why": {"type": "string", "maxLength": 300},
                           "basis": {"enum": ["published", "suggestion"]},
                           "passages": {"type": "array", "maxItems": 4, "items": {"type": "string", "pattern": "P[0-9]+"}}}}},
        "decide": {"type": "array", "maxItems": 8, "items": {"type": "string", "maxLength": 160}},
    },
}

SYSTEM = (
    "You help a researcher plan an experiment. You are given their question and numbered passages (P1, P2, ...) "
    "copied from the methods sections of published papers. Answer in three parts.\n"
    "published: what these studies actually did that is useful for the question: the plant or animal material "
    "(lines, varieties, strains, populations), the treatments and their levels, the setting (field, greenhouse, "
    "growth chamber), the layout (blocks, plots, replication), what was measured, and sample sizes. Each item "
    "states one fact in plain words (what) and copies the exact words from ONE passage that show it (quote), with "
    "that passage's number. The quote is the shortest exact words (under 200 characters) that show the fact, copied "
    "with the same spelling, spacing and case. Only facts you can quote: never write 'not stated' as a quote.\n"
    "options: two to five designs the researcher could use for their question, each a different approach (different "
    "material or population, setting, layout or goal), never variations of one design. design is a short name "
    "(e.g. 'Diversity panel in an incomplete block design under two N levels'); material, treatments, layout and "
    "replication each say that part in a few words. For a published option take them only from the cited passages "
    "and write 'not stated' for a part they do not give; never fill one from another study. For a suggestion, write "
    "your own plan for the question; never carry over a material or treatment from a study of another topic. basis published when a cited "
    "passage used that design or material; basis suggestion when it is your idea (for example a mapping "
    "population, a different layout, or a different setting) and no cited passage did it. Say why it fits the "
    "question. Name a line, variety, strain or population only if it appears in a passage or in the question.\n"
    "decide: one decision per item, a short phrase each: what the researcher still has to settle (available material, field or greenhouse, treatment levels, "
    "experimental unit, replication, the measurement that matters most), only what the question leaves open.\n"
    "Write design, why and decide for the researcher: never mention passage numbers (P1, P2) in them.\n"
    "A passage marked 'covers only: X' comes from a study of X alone: use it only for X and say so.\n"
    "If the passages do not fit the question, keep published short and say so in decide."
)


READ_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["organism", "topic", "factors", "traits"],
               "properties": {"organism": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 40}},
                              "topic": {"type": "array", "minItems": 1, "maxItems": 2, "items": {"type": "string", "maxLength": 40}},
                              "factors": {"type": "array", "maxItems": 4, "items": {"type": "string", "maxLength": 40}},
                              "traits": {"type": "array", "maxItems": 4, "items": {"type": "string", "maxLength": 40}}}}
READ_SYSTEM = (
    "Read a researcher's planning question for a literature search. organism: the organism's common and Latin "
    "names (empty if none is named). topic: the one or two things the question is about, the factor varied or the "
    "trait to study or map (e.g. a stress, a nutrient, a disease, a trait), never a method or material word like "
    "population, lines, field or design. factors: what the researcher varies, compares or maps, as short search words "
    "(a treatment, genotype, environment; empty if none). traits: what is measured or mapped. Use words methods "
    "sections would use; no full sentences.")
def paper_schema(topics):
    """The paper judge's answer for one question: the study's own topic, which of the question's topics it covers
    (chosen from the question's own list), whether it is on the question's organism, and a reason."""
    return {"type": "object", "additionalProperties": False, "required": ["study_topic", "covers", "same_organism", "reason"],
            "properties": {"study_topic": {"type": "string", "maxLength": 120},
                           "covers": {"type": "array", "maxItems": len(topics), "items": {"enum": list(topics)}},
                           "same_organism": {"type": "boolean"}, "reason": {"type": "string", "maxLength": 250}}}


PAPER_SYSTEM = (
    "You decide what a published study can offer a researcher planning an experiment. First write study_topic: the "
    "factor the study varies or the trait it studies or maps, in the study's own words. Then covers: which of the "
    "question's topics (listed) the study itself varies, compares, measures or maps, whatever its method (field "
    "trial, RNA-seq, proteomics, mutants, mapping); a topic counts only if the study works on that exact thing, not "
    "something merely related (water-use efficiency does not cover nitrogen-use efficiency). Empty if none. "
    "same_organism: the study works on the question's organism (true if the question names none). Judge only from the "
    "title and passages shown; reason in one sentence.")
CLAIM_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["supports"],
                "properties": {"supports": {"type": "boolean"}}}
CLAIM_SYSTEM = (
    "You check one fact taken from a published methods passage. supports: true only if the quote itself states the "
    "fact (the same material, numbers, setting or method), false if the fact adds anything the quote does not say.")
SUGG_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["fits_question", "parts_consistent"],
               "properties": {"fits_question": {"type": "boolean"}, "parts_consistent": {"type": "boolean"}}}
SUGG_SYSTEM = (
    "You check a design suggested to a researcher. fits_question: true only if the design addresses the "
    "question's topics. parts_consistent: true only if its material, treatments, layout and replication match its "
    "own name and the question (false, for example, if the treatments are a different stress or nutrient than the "
    "design names).")
OPTION_SCHEMA = {"type": "object", "additionalProperties": False,
                 "required": ["study_topic", "used_there", "fits_question", "details_from_cited"],
                 "properties": {"study_topic": {"type": "string", "maxLength": 120}, "used_there": {"type": "boolean"},
                                "fits_question": {"type": "boolean"}, "details_from_cited": {"type": "boolean"}}}
OPTION_SYSTEM = (
    "You check a design suggested to a researcher against the published passages it cites. First write "
    "study_topic: the factor or trait the cited study worked on, in its own words. used_there: true only if the "
    "passages show the study used this design or this material. fits_question: true only if study_topic covers at "
    "least one of the question's topics (the same thing, not merely related), whatever method the study used. "
    "details_from_cited: true only if every stated material, treatment, layout and replication detail appears in "
    "the cited passages ('not stated' parts are fine).")


def norm(s):
    s = re.sub(r"<[^>]+>", "", s or "")
    s = s.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", " ".join(s.split())))
    return s.lower()


def nospace(s):
    """Quote matching ignores whitespace: extracted text splits formulas and units ('H 2 O 2', 'CaSO 4')."""
    return re.sub(r"\s+", "", norm(s))


CODE = re.compile(r"\b(?=[A-Za-z0-9\-]*[A-Z])(?=[A-Za-z0-9\-]*\d)[A-Za-z][A-Za-z0-9\-]{1,14}\b")


def verified_quote(quote, text, min_chars=40, min_share=0.85):
    """The part of the quote that is word for word in the text (whitespace ignored): the whole quote, or its longest
    opening when that is at least min_chars and min_share of it (the model's copy drifted at the end, e.g. a symbol
    or a stray character), cut there and marked '…'. None otherwise, or for 'not stated' and similar non-quotes."""
    q = nospace(quote)
    if len(q) < 10 or q in ("notstated", "notgiven", "notspecified"):
        return None
    tn = nospace(text)
    if q in tn:
        return quote
    lo, hi = 0, len(q)          # longest opening of q found in the text (binary search: openings nest)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        lo, hi = (mid, hi) if q[:mid] in tn else (lo, mid - 1)
    if lo < min_chars or lo < min_share * len(q):
        return None
    n = 0                       # map back to the original quote: the first lo non-space characters
    for pos, ch in enumerate(quote):
        if not ch.isspace():
            n += 1
            if n == lo:
                return quote[: pos + 1].rstrip() + "…"
    return quote


def check(ans, passages, question, titles=None):
    """Quote checks and option re-marking (no model): kept and dropped facts, options, unfound code-like names.
    titles: passage id -> its paper's title, which the model was shown and may quote."""
    titles = titles or {}
    by_id = dict(passages)
    allnorm = norm(" ".join(by_id.values()) + " " + " ".join(titles.values()) + " " + question)
    kept, dropped = [], []
    for it in ans.get("published") or []:
        t = by_id.get(it.get("passage"))
        if t is None:
            dropped.append(dict(it, why="cites a passage that was not shown"))
        else:
            cut = verified_quote(it.get("quote"), t + " " + titles.get(it["passage"], ""))
            if cut is None:
                dropped.append(dict(it, why="quote is not word for word in its passage"))
            else:
                kept.append(dict(it, quote=cut) if cut != it["quote"] else it)
    opts = []
    for o in ans.get("options") or []:
        real = [p for p in o.get("passages") or [] if p in by_id]
        o = dict(o, passages=real)
        if o.get("basis") == "published" and not real:
            o["basis"], o["note"] = "suggestion", "marked published without a passage shown"
        opts.append(o)
    text = " ".join([i["what"] for i in kept] + [o["design"] + " " + o["why"] for o in opts] + list(ans.get("decide") or []))
    unfound = sorted({m for m in CODE.findall(text) if norm(m) not in allnorm and not re.fullmatch(r"P\d+", m)})
    text_all = text + " " + " ".join(option_details(o) for o in opts)
    foreign = sorted(set(re.findall(r"[^\x00-\u024f\u0370-\u03ff\u2000-\u22ff\u00b0-\u00ff]", text_all)))
    return {"published": kept, "options": opts, "decide": list(ans.get("decide") or []), "dropped": dropped,
            "unfound_names": unfound, "foreign_chars": foreign}


def apply_judgements(c, claim_j, option_j, sugg_j=()):
    """Facts the judge finds unsupported or off the question are dropped; published options it finds were not used
    there, or not for this question, become suggestions. Judgements that failed to parse change nothing."""
    kept = []
    for it, j in zip(c["published"], claim_j):
        if j and not j.get("supports"):
            c["dropped"].append(dict(it, why="judge: the quote does not state this"))
        else:
            kept.append(it)
    c["published"] = kept
    for o, j in zip([o for o in c["options"] if o["basis"] == "published"], option_j):
        if j and not j.get("used_there"):
            o["basis"], o["note"] = "suggestion", "the cited study did not use this"
        elif j and not j.get("details_from_cited"):
            o["note"] = "some details are not from the cited study; check them"
    bad = set()
    for o, j in zip([o for o in c["options"] if o["basis"] == "suggestion" and not o.get("note")], sugg_j):
        if j and not (j.get("fits_question") and j.get("parts_consistent")):
            bad.add(id(o))
            c.setdefault("dropped_options", []).append(dict(o, why="judge: the suggestion does not fit the question or its parts contradict it"))
    c["options"] = [o for o in c["options"] if id(o) not in bad]
    return c


def link(pmcid):
    return f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"


def report(rows, path, meta):
    L = [f"# BioCore advisor test: {meta['questions']}", "",
         f"Teacher {meta['teacher']} ({meta['revision'][:7]}), {meta['version']}, index {meta['index']}, job {meta['job_id']}.",
         "Mark each answer useful or not, and each citation supports or not, in review.tsv.", ""]
    for r in rows:
        L += [f"## Q{r['q']}. {r['question']}", ""]
        L += [f"Topics: {'; '.join(r.get('read', {}).get('topics') or [])}. Every paper had to use: " + (", ".join(r["required"]) or "(nothing required)") +
              (f"; ranked also by: {', '.join(r['read'].get('traits') or [])}" if r.get("read", {}).get("traits") else ""), ""]
        nd = sum(p['relevant'] == 'direct' for p in r['judged']); npart = sum(p['relevant'] == 'partial' for p in r['judged'])
        L += [f"<details><summary>Papers judged: {nd} direct, {npart} partial, of {len(r['judged'])}</summary>", ""]
        L += [f"- [{p['pmcid']}]({link(p['pmcid'])}) **{p['relevant']}**" + (f" (covers: {', '.join(p.get('covers') or [])})" if p.get('covers') else "") +
              f" — studies: {p.get('study_topic') or '?'}. {p['title']} — {p['reason']}" for p in r["judged"]]
        L += ["", "</details>", ""]
        if r.get("error"):
            L += [f"**No answer:** {r['error']}", ""]; continue
        c = r["checked"]; pm = r["passage_pmcid"]
        L += ["### 1. What published studies did", ""]
        cv = r.get("covers_of", {})
        L += [f"- **{i['kind']}**: {i['what']}" + (f" *(from a study of {', '.join(cv[i['passage']])} only)*" if cv.get(i['passage']) else "") +
              f"  \n  > \"{i['quote']}\" ([{pm[i['passage']]}]({link(pm[i['passage']])}), {i['passage']})"
              for i in c["published"]] or ["- (nothing from these papers fits the question)"]
        L += ["", "### 2. Designs you could consider", ""]
        for o in c["options"]:
            src = ("used in " + ", ".join(f"[{pm[p]}]({link(pm[p])})" + (f" (a study of {', '.join(cv[p])} only)" if cv.get(p) else "")
                                          for p in dict.fromkeys(o["passages"]))) if o["basis"] == "published" \
                else "BioCore's suggestion" + (f"; {o['note']}" if o.get("note") else "; no cited paper did this")
            L += [f"- **{unnumber(o['design'], pm)}** ({src})" + (f" *{o['note']}*" if o.get("note") and o["basis"] == "published" else "") +
                  f"  \n  {unnumber(option_details(o), pm)}  \n  *Why:* {unnumber(o['why'], pm)}"]
        L += ["", "### 3. What you must decide", ""] + [f"- {unnumber(d, pm)}" for d in c["decide"]]
        if c["dropped"] or c["unfound_names"] or c.get("foreign_chars") or c.get("dropped_options"):
            L += ["", "<details><summary>Checks</summary>", ""]
            L += [f"- dropped ({d['why']}): {d.get('what', '')} — \"{d.get('quote', '')}\"" for d in c["dropped"]]
            L += [f"- dropped design ({d['why']}): {d['design']} — {option_details(d)}" for d in c.get("dropped_options", [])]
            if c["unfound_names"]:
                L += [f"- names in the answer that are in no passage and not in the question: {', '.join(c['unfound_names'])}"]
            if c.get("foreign_chars"):
                L += [f"- characters from another script in the answer: {' '.join(c['foreign_chars'])}"]
            L += ["", "</details>"]
        L += [""]
    Path(path).write_text("\n".join(L), encoding="utf-8")


def unnumber(text, pm):
    """Passage numbers the model left in prose become the paper's PMCID."""
    return re.sub(r"\bP(\d+)\b", lambda m: pm.get(m.group(0), m.group(0)), text or "")


def review_sheet(rows, path):
    with open(path, "w", encoding="utf-8") as f:
        f.write("q\titem\tsection\ttext\tpmcid\tuseful (y/n)\tcitation supports it (y/n/na)\tnote\n")
        for r in rows:
            f.write(f"Q{r['q']}\tanswer\twhole answer\t{r['question']}\t\t\t\t\n")
            if r.get("error"):
                continue
            c, pm = r["checked"], r["passage_pmcid"]
            for k, i in enumerate(c["published"], 1):
                f.write(f"Q{r['q']}\tP{k}\tpublished\t{i['what']}\t{pm[i['passage']]}\t\t\t\n")
            for k, o in enumerate(c["options"], 1):
                f.write(f"Q{r['q']}\tO{k}\t{o['basis']}\t{o['design']}\t{','.join(pm[p] for p in o['passages'])}\t\t{'na' if o['basis'] == 'suggestion' else ''}\t\n")


class Fake:
    """Offline stand-in for tests: every paper relevant; the answer quotes the first sentence of P1, makes one fact
    up and claims an unshown passage; every claim and option judged supported."""
    def run(self, jobs):
        out = []
        for system, user, schema in jobs:
            if schema is READ_SCHEMA:
                out.append(json.dumps({"organism": ["maize"], "topic": ["nitrogen", "lines"], "factors": [], "traits": []}))
            elif "covers" in schema.get("properties", {}):
                out.append(json.dumps({"study_topic": "fake", "covers": schema["properties"]["covers"]["items"]["enum"],
                                       "same_organism": True, "reason": "fake"}))
            elif schema is CLAIM_SCHEMA:
                out.append(json.dumps({"supports": True}))
            elif schema is SUGG_SCHEMA:
                out.append(json.dumps({"fits_question": True, "parts_consistent": "XZ123" not in user}))
            elif schema is OPTION_SCHEMA:
                out.append(json.dumps({"study_topic": "fake", "used_there": True, "fits_question": True, "details_from_cited": True}))
            else:
                first = user.split("\n[P1] ", 1)[1].split("\n", 1)[1]
                q = first.split(". ")[0]
                out.append(json.dumps({"published": [{"kind": "setting", "what": "first sentence", "quote": q, "passage": "P1"},
                                                     {"kind": "material", "what": "made up", "quote": "not in any passage", "passage": "P1"}],
                                       "options": [{"design": "use line XZ123 in a split plot", "material": "", "treatments": "", "layout": "", "replication": "", "why": "fits", "basis": "published", "passages": ["P99"]}],
                                       "decide": ["field or greenhouse"]}))
        return out


class Teacher:
    def __init__(self, max_num_seqs, max_model_len=12288):
        from huggingface_hub import snapshot_download
        from transformers import AutoTokenizer
        from vllm import LLM, SamplingParams
        from vllm.sampling_params import StructuredOutputsParams
        snap = Path(snapshot_download(TEACHER, revision=REVISION, local_files_only=True)).resolve()
        if snap.name != REVISION:
            raise SystemExit("cached teacher revision differs from the pin")
        self.tok = AutoTokenizer.from_pretrained(str(snap), local_files_only=True)
        self.max_len = max_model_len
        self.llm = LLM(model=str(snap), tokenizer=str(snap), quantization="awq", dtype="float16", max_model_len=max_model_len,
                       max_num_seqs=max_num_seqs, tensor_parallel_size=1, gpu_memory_utilization=0.90, enforce_eager=True,
                       seed=1265, trust_remote_code=False, generation_config="vllm", structured_outputs_config={"backend": "xgrammar"})
        self._mk = lambda schema, n, temperature=0, seed=1265: SamplingParams(
            temperature=temperature, max_tokens=n, seed=seed, structured_outputs=StructuredOutputsParams(json=schema))
        mk = self._mk
        self.params = {id(SCHEMA): mk(SCHEMA, 2000), id(READ_SCHEMA): mk(READ_SCHEMA, 150),
                       id(CLAIM_SCHEMA): mk(CLAIM_SCHEMA, 20), id(SUGG_SCHEMA): mk(SUGG_SCHEMA, 30), id(OPTION_SCHEMA): mk(OPTION_SCHEMA, 80)}

    def fit(self, sy, us, max_tokens):
        """The chat, with the end of the user text cut so that prompt + answer fit the context (a few papers are
        longer in tokens than the character limit allows). Returns (chat, cut tokens)."""
        chat = lambda u: self.tok.apply_chat_template([{"role": "system", "content": sy}, {"role": "user", "content": u}],
                                                      tokenize=False, add_generation_prompt=True)
        c = chat(us)
        over = len(self.tok(c, add_special_tokens=False).input_ids) + max_tokens + 16 - self.max_len
        if over <= 0:
            return c, 0
        ids = self.tok(us, add_special_tokens=False).input_ids
        return chat(self.tok.decode(ids[:max(0, len(ids) - over)])), over

    def run(self, jobs):
        if not jobs:
            return []
        for _, _, sc in jobs:
            if id(sc) not in self.params:
                self.params[id(sc)] = self._mk(sc, 250)
        fitted = [self.fit(sy, us, self.params[id(sc)].max_tokens) for sy, us, sc in jobs]
        cut = [n for _, n in fitted if n]
        if cut:
            print(f"  {len(cut)} prompt(s) cut to fit the context (up to {max(cut)} tokens from the end)", flush=True)
        chats = [c for c, _ in fitted]
        outs = [o.outputs[0] for o in self.llm.generate(chats, [self.params[id(sc)] for _, _, sc in jobs])]
        texts = [o.text for o in outs]
        # an answer that is not complete JSON (it ran to the token limit, e.g. a run of whitespace inside the JSON)
        # is generated once more with a little sampling; what still fails stays as it was (the caller's fallback)
        bad = [i for i, t in enumerate(texts) if parse(t) is None]
        if bad:
            ex = outs[bad[0]]
            print(f"  {len(bad)} of {len(jobs)} answers not valid JSON (finish: {ex.finish_reason}, "
                  f"{len(ex.token_ids)} tokens, ends {ex.text[-60:]!r}); retrying once", flush=True)
            retry = [self._mk(jobs[i][2], self.params[id(jobs[i][2])].max_tokens, temperature=0.3, seed=7) for i in bad]
            for i, o in zip(bad, self.llm.generate([chats[i] for i in bad], retry)):
                if parse(o.outputs[0].text) is not None:
                    texts[i] = o.outputs[0].text
            print(f"  {sum(parse(texts[i]) is None for i in bad)} still not valid after the retry", flush=True)
        return texts


def option_details(o):
    return "; ".join(f"{k.capitalize()}: {o[k]}" for k in ("material", "treatments", "layout", "replication") if o.get(k))


def topic_line(rd, question):
    """What the judges compare each study against: the topic read from the question (else the question itself)."""
    t = rd.get("topic_used") or rd.get("topic") or []
    org = ", ".join(rd.get("organism") or [])
    return (", ".join(t) or question) + (f" (organism: {org})" if org else "")


def parse(t):
    try:
        return json.loads(t)
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True)
    ap.add_argument("--questions", required=True, help="text file, one question per line (# starts a comment)")
    ap.add_argument("--out-root", required=True)
    ap.add_argument("--job-id", required=True)
    ap.add_argument("--papers", type=int, default=8, help="papers kept for the answer, after the relevance judge")
    ap.add_argument("--pool", type=int, default=30, help="papers retrieved and judged")
    ap.add_argument("--per-paper", type=int, default=2)
    ap.add_argument("--backend", default="vllm", choices=["vllm", "fake"])
    ap.add_argument("--max-num-seqs", type=int, default=16)
    a = ap.parse_args()
    name = Path(a.questions).stem
    out = Path(a.out_root) / f"advisor_{name}_{a.job_id}"
    if out.exists():
        sys.exit(f"{out} exists; outputs are never overwritten")
    qs = [l.strip() for l in open(a.questions, encoding="utf-8") if l.strip() and not l.lstrip().startswith("#")]
    index = retrieve.Index(a.index)
    be = Fake() if a.backend == "fake" else Teacher(a.max_num_seqs)
    t0 = time.time()

    # 0. read the question into search words: a paper must name the organism (any of its names) and at least one
    #    topic's most specific word; factors and traits help the ranking. If the reading fails, the question's terms.
    reads = [parse(t) or {} for t in be.run([(READ_SYSTEM, q, READ_SCHEMA) for q in qs])]
    # 1. retrieve a pool and judge each paper's relevance
    rows, jobs = [], []
    for i, (q, rd) in enumerate(zip(qs, reads), 1):
        topic = [t for t in rd.get("topic") or [] if index.specific(t)]
        must = ([(" ".join(rd["organism"]), "any")] if rd.get("organism") else []) + ([(topic, "oneof")] if topic else [])
        rd["topic_used"] = topic
        terms = [*rd.get("organism", []), *rd.get("topic", []), *rd.get("factors", []), *rd.get("traits", [])]
        hits = retrieve.retrieve(index, q, a.pool, a.per_paper, pool=max(30, a.pool + 10), must=must or None, terms=terms)
        req = ([("one of: " + ", ".join(ph)) if mode == "oneof" else f"{ph} ({mode})" for ph, mode in must] if must else
               [t for t, j in index.vocab.items() if j in set(index.required(q))])
        # the judges' topics: the specific ones (a word half the corpus uses, like 'lines', is not a topic)
        topics = list(dict.fromkeys(topic or rd.get("topic") or [])) or [q[:40]]
        rd["topics"] = topics
        schema = paper_schema(topics)
        rows.append({"q": i, "question": q, "read": rd, "required": req, "hits": hits})
        for h in hits:
            body = "\n\n".join(t for t, _ in h["passages"])
            jobs.append((PAPER_SYSTEM, f"Question: {q}\nQuestion's topics: {'; '.join(topics)}\nQuestion's organism: "
                                       f"{', '.join(rd.get('organism') or []) or 'none named'}\n\nStudy: {h['paper']['title']}\n\nPassages:\n{body}", schema))
    verdicts = iter(be.run(jobs))
    prompts = []
    for r in rows:
        judged = []
        for h in r["hits"]:
            v = parse(next(verdicts)) or {"covers": [], "same_organism": False, "reason": "the judgement did not parse"}
            cov = [t for t in dict.fromkeys(v.get("covers") or []) if t in r["read"]["topics"]]
            # direct: every topic, same organism; partial: some topics, same organism; other organism: some topics
            rel = ("no" if not cov else "other organism" if not v.get("same_organism") else
                   "direct" if len(cov) == len(r["read"]["topics"]) else "partial")
            judged.append({"pmcid": h["paper"]["pmcid"], "title": h["paper"]["title"], "year": h["paper"]["year"],
                           "relevant": rel, "covers": cov, "reason": v.get("reason", ""), "study_topic": v.get("study_topic", ""), "hit": h})
        # direct papers first, then partial ones (labelled with what they cover); other organisms are only listed
        keep = ([j for j in judged if j["relevant"] == "direct"] + [j for j in judged if j["relevant"] == "partial"])[:a.papers]
        passages, pid2pmc, titles, blocks, k, covers_of = {}, {}, {}, [], 0, {}
        for j in keep:
            p = j["hit"]["paper"]
            for text, _ in j["hit"]["passages"]:
                k += 1; pid = f"P{k}"
                passages[pid], pid2pmc[pid], titles[pid] = text, p["pmcid"], p["title"]
                cover = "" if j["relevant"] == "direct" else f"; covers only: {', '.join(j['covers'])}"
                blocks.append(f"[{pid}] ({p['pmcid']}, {p['year']}{cover}) {p['title']}\n{text}")
                covers_of[pid] = None if j["relevant"] == "direct" else j["covers"]
        r.update(judged=[{k2: v for k2, v in j.items() if k2 != "hit"} for j in judged], passages=passages, covers_of=covers_of,
                 passage_pmcid=pid2pmc, titles=titles)
        r.pop("hits")
        prompts.append(f"Question: {r['question']}\n\nPassages:\n\n" + "\n\n".join(blocks) if blocks else None)

    # 2. answer from the kept papers
    answers = iter(be.run([(SYSTEM, p, SCHEMA) for p in prompts if p]))
    for r, p in zip(rows, prompts):
        if not p:
            r["error"] = "no retrieved study on this organism works on any of the question's topics (see the judged papers)"; continue
        ans = parse(next(answers))
        if ans is None:
            r["error"] = "the model's answer is not valid JSON"; continue
        r["answer"] = ans
        r["checked"] = check(ans, r["passages"], r["question"], r["titles"])

    # 3. judge every published fact and every published option
    cj, oj, sj = [], [], []
    for r in rows:
        if "checked" not in r:
            continue
        c = r["checked"]
        for it in c["published"]:
            cj.append((CLAIM_SYSTEM, f"Study: {r['titles'][it['passage']]}\nPassage: {r['passages'][it['passage']]}\n\n"
                                     f"Fact: {it['what']}\nQuote: {it['quote']}", CLAIM_SCHEMA))
        for o in c["options"]:
            if o["basis"] == "published":
                cited = "\n\n".join(f"Study: {r['titles'][p]}\nPassage: {r['passages'][p]}" for p in o["passages"])
                oj.append((OPTION_SYSTEM, f"Question: {r['question']}\nQuestion's topics: {'; '.join(r['read']['topics'])}\n\n{cited}\n\n"
                                          f"Design: {o['design']}\n{option_details(o)}", OPTION_SCHEMA))
            elif not o.get("note"):
                sj.append((SUGG_SYSTEM, f"Question: {r['question']}\nQuestion's topics: {'; '.join(r['read']['topics'])}\n\n"
                                        f"Design: {o['design']}\n{option_details(o)}\nWhy: {o['why']}", SUGG_SCHEMA))
    cjr, ojr, sjr = (iter([parse(t) for t in be.run(x)]) for x in (cj, oj, sj))
    for r in rows:
        if "checked" not in r:
            continue
        c = r["checked"]
        n_pub = sum(o["basis"] == "published" for o in c["options"])
        n_sug = sum(o["basis"] == "suggestion" and not o.get("note") for o in c["options"])
        r["checked"] = apply_judgements(c, [next(cjr) for _ in c["published"]], [next(ojr) for _ in range(n_pub)],
                                        [next(sjr) for _ in range(n_sug)])
    gen_s = time.time() - t0

    out.mkdir(parents=True)
    meta = {"questions": a.questions, "teacher": TEACHER if a.backend == "vllm" else "fake", "revision": REVISION,
            "version": VERSION, "index": a.index, "job_id": a.job_id, "papers": a.papers, "pool": a.pool,
            "per_paper": a.per_paper, "seconds": round(gen_s, 1)}
    with open(out / "passages.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({"q": r["q"], "passages": r["passages"], "passage_pmcid": r["passage_pmcid"]}, ensure_ascii=False) + "\n")
    with open(out / "answers.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({k: v for k, v in r.items() if k != "passages"}, ensure_ascii=False) + "\n")
    report(rows, out / "report.md", meta)
    review_sheet(rows, out / "review.tsv")
    ok = [r for r in rows if "checked" in r]
    s = {"n_questions": len(rows), "answered": len(ok),
         "papers_judged": sum(len(r["judged"]) for r in rows),
         "papers_direct": sum(p["relevant"] == "direct" for r in rows for p in r["judged"]),
         "papers_partial": sum(p["relevant"] == "partial" for r in rows for p in r["judged"]),
         "papers_other_organism": sum(p["relevant"] == "other organism" for r in rows for p in r["judged"]),
         "published_kept": sum(len(r["checked"]["published"]) for r in ok),
         "published_dropped_quote": sum(d["why"].startswith("quote") or d["why"].startswith("cites") for r in ok for d in r["checked"]["dropped"]),
         "published_dropped_judge": sum(d["why"].startswith("judge") for r in ok for d in r["checked"]["dropped"]),
         "options_published": sum(o["basis"] == "published" for r in ok for o in r["checked"]["options"]),
         "options_suggestion": sum(o["basis"] == "suggestion" for r in ok for o in r["checked"]["options"]),
         "options_dropped_judge": sum(len(r["checked"].get("dropped_options", [])) for r in ok),
         "unfound_names": sum(len(r["checked"]["unfound_names"]) for r in ok), **meta}
    (out / "summary.json").write_text(json.dumps(s, indent=1))
    print(json.dumps(s))
    print(f"report: {out / 'report.md'}")


if __name__ == "__main__":
    main()
