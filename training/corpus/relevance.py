#!/usr/bin/env python3
"""Screen harvested methods sections with the pinned 72B teacher: is this the authors' own designed experiment?

Reads manifest.jsonl from prepare_corpus.py. For each paper the model sees the title and the start of the
methods section and returns three fields under a JSON schema (constrained decoding):

  designed_experiment  true when the authors ran their own study on living material in which something was
                       varied or groups were compared; false for reviews, purely computational re-analyses,
                       method/tool papers without a biological comparison, and non-biological material work
  organism             exact text naming the main organism or cell source studied, or ""
  comparison           exact text naming what is compared or varied, or ""

Code never edits an answer. `organism` and `comparison` are checked to be exact substrings of what the
model was shown; a failed check is recorded, not repaired. One pass, no retries.

    python training/corpus/relevance.py --manifest CORPUS/manifest.jsonl --out-root RUNS --job-id JOBID \
        [--limit 300 --seed 1] [--shard 0/4]

Writes RUNS/corpus_relevance_<tag>_<JOBID>/ with relevance.jsonl and summary.json; refuses an existing folder.
"""
import argparse, hashlib, json, os, random, sys, time
from pathlib import Path

TEACHER = "Qwen/Qwen2.5-72B-Instruct-AWQ"
REVISION = "698703eae6604af048a3d2f509995dc302088217"
VERSION = "relevance_v1"
EXCERPT_CHARS = 4000

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["designed_experiment", "organism", "comparison"],
    "properties": {
        "designed_experiment": {"type": "boolean"},
        "organism": {"type": "string", "maxLength": 120},
        "comparison": {"type": "string", "maxLength": 200},
    },
}

SYSTEM = (
    "You screen the methods sections of biology papers. Answer only from the text shown.\n"
    "designed_experiment: true when the authors ran their own study on living organisms, tissues or cells in "
    "which something was varied or groups were compared (treatments, genotypes, environments, time points, "
    "cases versus controls, populations). false for reviews and meta-analyses, purely computational analyses "
    "of existing public data, method or software development without a biological comparison, and work on "
    "non-living materials, chemistry or food processing.\n"
    "organism: copy the exact words from the text that name the main organism or cell source studied; "
    "\"\" if none is named.\n"
    "comparison: copy the exact words from the text that name what is varied or compared; \"\" if none.\n"
    "Copy text exactly, with the same spelling and case. Do not paraphrase."
)


def excerpt(text, n=EXCERPT_CHARS):
    text = " ".join(text.split())
    if len(text) <= n:
        return text
    cut = text.rfind(" ", 0, n)
    return text[: cut if cut > n // 2 else n]


def user_message(title, body):
    return f"Title: {title}\n\nMethods (start):\n{body}"


def select(rows, limit, seed, shard):
    rows = [r for r in rows if not any(f in ("short_text", "long_text") or f.startswith("same_text_as_")
                                       for f in r.get("flags", []))]
    if shard:
        k, n = (int(x) for x in shard.split("/"))
        if not 0 <= k < n:
            raise SystemExit("--shard must be K/N with 0 <= K < N")
        rows = [r for i, r in enumerate(rows) if i % n == k]
    if limit:
        # spread the sample across topics: round-robin over each paper's first topic, shuffled within topic
        rng = random.Random(seed)
        by = {}
        for r in rows:
            by.setdefault(r["topics"][0], []).append(r)
        for v in by.values():
            rng.shuffle(v)
        order, keys = [], sorted(by)
        while len(order) < limit and any(by.values()):
            for t in keys:
                if by[t] and len(order) < limit:
                    order.append(by[t].pop())
        rows = order
    return rows


def check(answer, shown):
    out = dict(answer)
    for k in ("organism", "comparison"):
        v = answer.get(k, "")
        out[k + "_verified"] = (v == "") or (v in shown)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out-root", required=True)
    ap.add_argument("--job-id", required=True)
    ap.add_argument("--limit", type=int, default=0, help="screen a topic-balanced sample of this many papers")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--shard", default="", help="K/N: screen every N-th paper starting at K")
    ap.add_argument("--max-num-seqs", type=int, default=32)
    a = ap.parse_args(argv)

    tag = f"sample{a.limit}" if a.limit else (f"shard{a.shard.replace('/', 'of')}" if a.shard else "all")
    out = Path(a.out_root) / f"corpus_relevance_{tag}_{a.job_id}"
    out.mkdir(parents=True, exist_ok=False)

    with open(a.manifest, encoding="utf-8") as f:
        rows = [json.loads(l) for l in f if l.strip()]
    todo = select(rows, a.limit, a.seed, a.shard)
    if not todo:
        raise SystemExit("nothing to screen")

    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", VLLM_NO_USAGE_STATS="1")
    from huggingface_hub import snapshot_download
    from transformers import AutoTokenizer
    from vllm import LLM, SamplingParams
    from vllm.sampling_params import StructuredOutputsParams

    snap = Path(snapshot_download(TEACHER, revision=REVISION, local_files_only=True)).resolve()
    if snap.name != REVISION:
        raise SystemExit("cached teacher revision differs from the pin")
    tok = AutoTokenizer.from_pretrained(str(snap), local_files_only=True)

    prompts, shown = [], []
    for r in todo:
        with open(r["path"], encoding="utf-8", errors="replace") as f:
            body = excerpt(f.read())
        msg = user_message(r.get("title", ""), body)
        shown.append(msg)
        prompts.append(tok.apply_chat_template([{"role": "system", "content": SYSTEM}, {"role": "user", "content": msg}],
                                               tokenize=False, add_generation_prompt=True))

    settings = {"model": str(snap), "tokenizer": str(snap), "quantization": "awq", "dtype": "float16",
                "max_model_len": 8192, "max_num_seqs": a.max_num_seqs, "tensor_parallel_size": 1,
                "gpu_memory_utilization": 0.90, "enforce_eager": True, "seed": 1265, "trust_remote_code": False,
                "generation_config": "vllm", "structured_outputs_config": {"backend": "xgrammar"}}
    t0 = time.time()
    llm = LLM(**settings)
    load_s = time.time() - t0
    params = SamplingParams(temperature=0, max_tokens=200, seed=1265, structured_outputs=StructuredOutputsParams(json=SCHEMA))
    t1 = time.time()
    outs = llm.generate(prompts, params)
    gen_s = time.time() - t1

    counts = {"screened": 0, "designed_experiment": 0, "not_experiment": 0, "invalid_json": 0,
              "organism_unverified": 0, "comparison_unverified": 0, "not_stopped": 0}
    with open(out / "relevance.jsonl", "x", encoding="utf-8") as f:
        for r, o, s in zip(todo, outs, shown):
            c = o.outputs[0]
            rec = {"pmcid": r["pmcid"], "topics": r["topics"], "title": r.get("title", ""), "finish_reason": c.finish_reason,
                   "input_tokens": len(o.prompt_token_ids), "output_tokens": len(c.token_ids), "raw": c.text}
            counts["screened"] += 1
            if c.finish_reason != "stop":
                counts["not_stopped"] += 1
            try:
                ans = check(json.loads(c.text), s)
                rec.update(ans)
                counts["designed_experiment" if ans["designed_experiment"] else "not_experiment"] += 1
                counts["organism_unverified"] += not ans["organism_verified"]
                counts["comparison_unverified"] += not ans["comparison_verified"]
            except (json.JSONDecodeError, TypeError, KeyError):
                counts["invalid_json"] += 1
                rec["invalid_json"] = True
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    summary = {"version": VERSION, "teacher": TEACHER, "revision": REVISION, "job_id": a.job_id,
               "manifest": os.path.abspath(a.manifest),
               "manifest_sha256": hashlib.sha256(Path(a.manifest).read_bytes()).hexdigest(),
               "selection": {"limit": a.limit, "seed": a.seed, "shard": a.shard}, "excerpt_chars": EXCERPT_CHARS,
               "system_prompt_sha256": hashlib.sha256(SYSTEM.encode()).hexdigest(), "schema": SCHEMA,
               "settings": settings, "load_seconds": round(load_s, 1), "generate_seconds": round(gen_s, 1),
               "papers_per_second": round(len(todo) / gen_s, 2) if gen_s else None, "counts": counts}
    with open(out / "summary.json", "x", encoding="utf-8") as f:
        json.dump(summary, f, indent=1)
    print(json.dumps({"out": str(out), **counts, "papers_per_second": summary["papers_per_second"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
