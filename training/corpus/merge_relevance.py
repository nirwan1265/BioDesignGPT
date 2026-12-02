#!/usr/bin/env python3
"""Merge relevance shards into one candidate list for teacher labelling, and draw a topic-balanced set.

Checks before merging: every shard K/N for one N is present exactly once, all shards screened the same
manifest (same sha256) with the same prompt and teacher, and no paper appears twice. Only papers the
teacher called a designed experiment, with valid JSON, become candidates. Nothing is edited.

    python training/corpus/merge_relevance.py --shards corpus_runs/corpus_relevance_shard*of6_* \
        --out corpus_runs/candidates_v1 [--draw 1200 --per-topic-cap 40 --seed 1 --skip-used]

Outputs (folder must not exist): candidates.jsonl.gz (all candidates), summary.json, and with --draw a
draw_<n>_seed<s>.jsonl of PMCIDs spread round-robin over search topics.
"""
import argparse, gzip, json, os, random, re, sys
from collections import Counter, defaultdict


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shards", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--manifest", help="optional corpus manifest.jsonl, to flag papers already used for training questions")
    ap.add_argument("--draw", type=int, default=0)
    ap.add_argument("--per-topic-cap", type=int, default=0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--skip-used", action="store_true", help="leave out papers flagged already_used_for_training_questions (needs --manifest)")
    a = ap.parse_args(argv)
    if os.path.exists(a.out):
        sys.exit(f"refusing to overwrite {a.out}")

    sums, shard_ids = [], []
    for d in sorted(a.shards):
        s = json.load(open(os.path.join(d, "summary.json")))
        m = re.match(r"^(\d+)/(\d+)$", s["selection"].get("shard") or "")
        if not m or s["selection"].get("limit"):
            sys.exit(f"{d} is not a full shard run")
        sums.append((d, s))
        shard_ids.append((int(m.group(1)), int(m.group(2))))
    ns = {n for _, n in shard_ids}
    if len(ns) != 1:
        sys.exit(f"shards come from different splits: {sorted(ns)}")
    n = ns.pop()
    if sorted(k for k, _ in shard_ids) != list(range(n)):
        sys.exit(f"expected shards 0..{n-1} exactly once, got {sorted(k for k, _ in shard_ids)}")
    for key in ("manifest_sha256", "system_prompt_sha256", "teacher", "revision", "version"):
        vals = {s[key] for _, s in sums}
        if len(vals) != 1:
            sys.exit(f"shards differ in {key}: {vals}")

    used = set()
    if a.manifest:
        for line in open(a.manifest, encoding="utf-8"):
            r = json.loads(line)
            if "already_used_for_training_questions" in r.get("flags", []):
                used.add(r["pmcid"])
    elif a.skip_used:
        sys.exit("--skip-used needs --manifest")

    seen, cands = set(), []
    counts = Counter()
    by_topic = defaultdict(lambda: Counter())
    for d, _ in sums:
        for line in open(os.path.join(d, "relevance.jsonl"), encoding="utf-8"):
            r = json.loads(line)
            if r["pmcid"] in seen:
                sys.exit(f"{r['pmcid']} appears in more than one shard")
            seen.add(r["pmcid"])
            counts["screened"] += 1
            t0 = r["topics"][0]
            if r.get("invalid_json"):
                counts["invalid_json"] += 1
                by_topic[t0]["invalid"] += 1
                continue
            if not r["designed_experiment"]:
                counts["not_experiment"] += 1
                by_topic[t0]["not_experiment"] += 1
                continue
            counts["candidates"] += 1
            by_topic[t0]["candidate"] += 1
            c = {k: r.get(k) for k in ("pmcid", "topics", "title", "organism", "organism_verified", "comparison", "comparison_verified")}
            c["already_used_for_training_questions"] = r["pmcid"] in used
            cands.append(c)

    os.makedirs(a.out)
    with gzip.open(os.path.join(a.out, "candidates.jsonl.gz"), "wt", encoding="utf-8") as f:
        for c in cands:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    summary = {"shards": [d for d, _ in sums], "n_shards": n, **{k: sums[0][1][k] for k in ("manifest_sha256", "teacher", "revision", "version")},
               "counts": dict(counts), "candidates_already_used_for_training": sum(c["already_used_for_training_questions"] for c in cands) if a.manifest else None,
               "by_first_topic": {t: dict(v) for t, v in sorted(by_topic.items())}}

    if a.draw:
        pool = [c for c in cands if not (a.skip_used and c["already_used_for_training_questions"])]
        rng = random.Random(a.seed)
        groups = defaultdict(list)
        for c in pool:
            groups[c["topics"][0]].append(c)
        for g in groups.values():
            rng.shuffle(g)
            if a.per_topic_cap:
                del g[a.per_topic_cap:]
        draw, keys = [], sorted(groups)
        while len(draw) < a.draw and any(groups.values()):
            for t in keys:
                if groups[t] and len(draw) < a.draw:
                    draw.append(groups[t].pop())
        name = f"draw_{len(draw)}_seed{a.seed}.jsonl"
        with open(os.path.join(a.out, name), "x", encoding="utf-8") as f:
            for c in draw:
                f.write(json.dumps({"pmcid": c["pmcid"], "topic": c["topics"][0], "title": c["title"]}, ensure_ascii=False) + "\n")
        summary["draw"] = {"file": name, "requested": a.draw, "drawn": len(draw), "seed": a.seed, "per_topic_cap": a.per_topic_cap,
                           "skip_used": a.skip_used, "by_topic": dict(Counter(c["topics"][0] for c in draw))}
    with open(os.path.join(a.out, "summary.json"), "x") as f:
        json.dump(summary, f, indent=1)
    print(json.dumps({k: summary[k] for k in ("n_shards", "counts")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
