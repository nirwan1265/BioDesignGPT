"""Answer design questions from published methods passages: the BioCore advisor test.

For each question: retrieve.py finds the closest papers and their best methods passages; the pinned 72B teacher
writes a structured answer under a JSON schema; code then checks it and writes a report to review.

The answer has three parts:
  published  what the retrieved studies did (plant or animal material, treatments, setting, layout,
             measurements, population, sample sizes), each with a quote copied from one numbered passage;
  options    designs the researcher could consider, each marked published (a cited passage used it) or
             suggestion (BioCore's idea, not something a cited paper did);
  decide     what the researcher must settle before a design can be fixed.
Checks (never repairs): a published item whose quote is not word for word in its passage is dropped and listed;
an option marked published without a real passage becomes a suggestion; names that look like germplasm or strain
codes (letters and digits together, e.g. a line name) that appear in no passage and not in the question are flagged.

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
VERSION = "advisor_v1"
KINDS = ["material", "treatment", "setting", "layout", "measurement", "population", "sample_size"]

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["published", "options", "decide"],
    "properties": {
        "published": {"type": "array", "maxItems": 12, "items": {
            "type": "object", "additionalProperties": False, "required": ["kind", "what", "quote", "passage"],
            "properties": {"kind": {"enum": KINDS}, "what": {"type": "string", "maxLength": 300},
                           "quote": {"type": "string", "maxLength": 400}, "passage": {"type": "string", "pattern": "P[0-9]+"}}}},
        "options": {"type": "array", "maxItems": 5, "items": {
            "type": "object", "additionalProperties": False, "required": ["design", "why", "basis", "passages"],
            "properties": {"design": {"type": "string", "maxLength": 300}, "why": {"type": "string", "maxLength": 400},
                           "basis": {"enum": ["published", "suggestion"]},
                           "passages": {"type": "array", "maxItems": 4, "items": {"type": "string", "pattern": "P[0-9]+"}}}}},
        "decide": {"type": "array", "maxItems": 8, "items": {"type": "string", "maxLength": 250}},
    },
}

SYSTEM = (
    "You help a researcher plan an experiment. You are given their question and numbered passages (P1, P2, ...) "
    "copied from the methods sections of published papers. Answer in three parts.\n"
    "published: what these studies actually did that is useful for the question: the plant or animal material "
    "(lines, varieties, strains, populations), the treatments and their levels, the setting (field, greenhouse, "
    "growth chamber), the layout (blocks, plots, replication), what was measured, and sample sizes. Each item "
    "states one fact in plain words (what) and copies the exact words from ONE passage that show it (quote), with "
    "that passage's number. Copy the quote exactly, same spelling and case. Only facts the passages state.\n"
    "options: two to five designs the researcher could use for their question. basis published when a cited "
    "passage used that design or material; basis suggestion when it is your idea (for example a mapping "
    "population, a different layout, or a different setting) and no cited passage did it. Say why it fits the "
    "question. Name a line, variety, strain or population only if it appears in a passage or in the question.\n"
    "decide: what the researcher still has to settle (available material, field or greenhouse, treatment levels, "
    "experimental unit, replication, the measurement that matters most), only what the question leaves open.\n"
    "If the passages do not fit the question, keep published short and say so in decide."
)


def norm(s):
    return " ".join((s or "").split()).lower()


CODE = re.compile(r"\b(?=[A-Za-z0-9\-]*[A-Za-z])(?=[A-Za-z0-9\-]*\d)[A-Za-z][A-Za-z0-9\-]{1,14}\b")


def check(ans, passages, question):
    """Checked answer: dropped items with reasons, options re-marked, unfound code-like names flagged."""
    by_id = {pid: text for pid, text in passages.items()}
    allnorm = norm(" ".join(by_id.values()) + " " + question)
    kept, dropped = [], []
    for it in ans.get("published") or []:
        t = by_id.get(it.get("passage"))
        if t is None:
            dropped.append(dict(it, why="cites a passage that was not shown"))
        elif not norm(it.get("quote")) or norm(it["quote"]) not in norm(t):
            dropped.append(dict(it, why="quote is not word for word in its passage"))
        else:
            kept.append(it)
    opts = []
    for o in ans.get("options") or []:
        real = [p for p in o.get("passages") or [] if p in by_id]
        o = dict(o, passages=real)
        if o.get("basis") == "published" and not real:
            o["basis"], o["note"] = "suggestion", "marked published without a passage shown; shown as a suggestion"
        opts.append(o)
    text = " ".join([i["what"] for i in kept] + [o["design"] + " " + o["why"] for o in opts] + list(ans.get("decide") or []))
    unfound = sorted({m for m in CODE.findall(text) if norm(m) not in allnorm and not re.fullmatch(r"[A-Za-z]\d{1,2}", m)})
    return {"published": kept, "options": opts, "decide": list(ans.get("decide") or []), "dropped": dropped,
            "unfound_names": unfound}


def link(pmcid):
    return f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"


def report(rows, path, meta):
    L = [f"# BioCore advisor test: {meta['questions']}", "",
         f"Teacher {meta['teacher']} ({meta['revision'][:7]}), {meta['version']}, index {meta['index']}, job {meta['job_id']}.",
         "Mark each answer useful or not, and each citation supports or not, in review.tsv.", ""]
    for r in rows:
        L += [f"## Q{r['q']}. {r['question']}", ""]
        L += ["Papers searched (best first): " + ", ".join(f"[{p['pmcid']}]({link(p['pmcid'])})" for p in r["papers"]), ""]
        if r.get("error"):
            L += [f"**No answer:** {r['error']}", ""]; continue
        c = r["checked"]; pid2pmc = r["passage_pmcid"]
        L += ["### 1. What published studies did", ""]
        L += [f"- **{i['kind']}**: {i['what']}  \n  > \"{i['quote']}\" ([{pid2pmc[i['passage']]}]({link(pid2pmc[i['passage']])}), {i['passage']})"
              for i in c["published"]] or ["- (nothing from these papers fits the question)"]
        L += ["", "### 2. Designs you could consider", ""]
        for o in c["options"]:
            src = ("used in " + ", ".join(f"[{pid2pmc[p]}]({link(pid2pmc[p])})" for p in o["passages"])) if o["basis"] == "published" \
                else "BioCore's suggestion (no cited paper did this)"
            L += [f"- **{o['design']}** ({src}). {o['why']}" + (f" *{o['note']}*" if o.get("note") else "")]
        L += ["", "### 3. What you must decide", ""] + [f"- {d}" for d in c["decide"]]
        if c["dropped"] or c["unfound_names"]:
            L += ["", "<details><summary>Checks</summary>", ""]
            L += [f"- dropped ({d['why']}): {d.get('what', '')} — \"{d.get('quote', '')}\"" for d in c["dropped"]]
            if c["unfound_names"]:
                L += [f"- names in the answer that are in no passage and not in the question: {', '.join(c['unfound_names'])}"]
            L += ["", "</details>"]
        L += [""]
    Path(path).write_text("\n".join(L), encoding="utf-8")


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
    """Offline stand-in for tests: quotes the first sentence of the first passage."""
    def answer(self, prompts, passages_list):
        out = []
        for ps in passages_list:
            pid, text = next(iter(ps.items()))
            q = text.split(". ")[0]
            out.append(json.dumps({"published": [{"kind": "setting", "what": "first sentence", "quote": q, "passage": pid},
                                                 {"kind": "material", "what": "made up", "quote": "not in any passage", "passage": pid}],
                                   "options": [{"design": "use line XZ123 in a split plot", "why": "fits", "basis": "published", "passages": ["P99"]}],
                                   "decide": ["field or greenhouse"]}))
        return out


class Teacher:
    def __init__(self, max_num_seqs):
        from huggingface_hub import snapshot_download
        from transformers import AutoTokenizer
        from vllm import LLM, SamplingParams
        from vllm.sampling_params import StructuredOutputsParams
        snap = Path(snapshot_download(TEACHER, revision=REVISION, local_files_only=True)).resolve()
        if snap.name != REVISION:
            raise SystemExit("cached teacher revision differs from the pin")
        self.tok = AutoTokenizer.from_pretrained(str(snap), local_files_only=True)
        self.llm = LLM(model=str(snap), tokenizer=str(snap), quantization="awq", dtype="float16", max_model_len=12288,
                       max_num_seqs=max_num_seqs, tensor_parallel_size=1, gpu_memory_utilization=0.90, enforce_eager=True,
                       seed=1265, trust_remote_code=False, generation_config="vllm", structured_outputs_config={"backend": "xgrammar"})
        self.params = SamplingParams(temperature=0, max_tokens=2000, seed=1265, structured_outputs=StructuredOutputsParams(json=SCHEMA))

    def answer(self, prompts, passages_list):
        chats = [self.tok.apply_chat_template([{"role": "system", "content": SYSTEM}, {"role": "user", "content": p}],
                                              tokenize=False, add_generation_prompt=True) for p in prompts]
        return [o.outputs[0].text for o in self.llm.generate(chats, self.params)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True)
    ap.add_argument("--questions", required=True, help="text file, one question per line (# starts a comment)")
    ap.add_argument("--out-root", required=True)
    ap.add_argument("--job-id", required=True)
    ap.add_argument("--papers", type=int, default=8)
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
    rows, prompts, plist = [], [], []
    t0 = time.time()
    for i, q in enumerate(qs, 1):
        hits = retrieve.retrieve(index, q, a.papers, a.per_paper)
        passages, pid2pmc, blocks, k = {}, {}, [], 0
        for h in hits:
            p = h["paper"]
            for text, _ in h["passages"]:
                k += 1; pid = f"P{k}"
                passages[pid] = text; pid2pmc[pid] = p["pmcid"]
                blocks.append(f"[{pid}] ({p['pmcid']}, {p['year']}) {p['title']}\n{text}")
        rows.append({"q": i, "question": q, "papers": [{"pmcid": h["paper"]["pmcid"], "title": h["paper"]["title"],
                     "year": h["paper"]["year"], "score": round(h["paper_score"], 2)} for h in hits],
                     "passages": passages, "passage_pmcid": pid2pmc})
        prompts.append(f"Question: {q}\n\nPassages:\n\n" + "\n\n".join(blocks))
        plist.append(passages)
    retrieve_s = time.time() - t0
    be = Fake() if a.backend == "fake" else Teacher(a.max_num_seqs)
    t1 = time.time()
    texts = be.answer(prompts, plist) if prompts else []
    gen_s = time.time() - t1
    for r, t in zip(rows, texts):
        try:
            ans = json.loads(t)
        except Exception:
            r["error"] = "the model's answer is not valid JSON"; r["raw"] = t[:2000]; continue
        r["answer"] = ans
        r["checked"] = check(ans, r["passages"], r["question"])
    out.mkdir(parents=True)
    meta = {"questions": a.questions, "teacher": TEACHER if a.backend == "vllm" else "fake", "revision": REVISION,
            "version": VERSION, "index": a.index, "job_id": a.job_id, "papers": a.papers, "per_paper": a.per_paper,
            "retrieve_s": round(retrieve_s, 1), "generate_s": round(gen_s, 1)}
    with open(out / "passages.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({"q": r["q"], "passages": r["passages"], "passage_pmcid": r["passage_pmcid"]}, ensure_ascii=False) + "\n")
    with open(out / "answers.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({k: v for k, v in r.items() if k != "passages"}, ensure_ascii=False) + "\n")
    report(rows, out / "report.md", meta)
    review_sheet(rows, out / "review.tsv")
    s = {"n_questions": len(rows), "answered": sum("checked" in r for r in rows),
         "published_kept": sum(len(r["checked"]["published"]) for r in rows if "checked" in r),
         "published_dropped": sum(len(r["checked"]["dropped"]) for r in rows if "checked" in r),
         "options_published": sum(o["basis"] == "published" for r in rows if "checked" in r for o in r["checked"]["options"]),
         "options_suggestion": sum(o["basis"] == "suggestion" for r in rows if "checked" in r for o in r["checked"]["options"]),
         "unfound_names": sum(len(r["checked"]["unfound_names"]) for r in rows if "checked" in r), **meta}
    (out / "summary.json").write_text(json.dumps(s, indent=1))
    print(json.dumps(s))
    print(f"report: {out / 'report.md'}")


if __name__ == "__main__":
    main()
