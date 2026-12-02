#!/usr/bin/env python3
"""Build one deduplicated manifest of harvested methods sections, with held-out papers removed.

Input: one or more harvest roots, each holding <topic>/papers.tsv and <topic>/methods_text/PMC*.txt
(written by data-raw/evidence/search_papers.R, e.g. ~/evidence_search copied to the cluster, and the
older evidence/ folders). The methods text stays where it is; the manifest only points at it, because
these texts are a local cache and must not be committed.

Every paper is kept once, keyed by PMCID, with all topics it was found under. A paper is EXCLUDED when
its PMCID or DOI appears in any held-out split (dev*, test* in training/paper_questions/splits) or in an
--exclude-ids file (for example the PMCIDs behind a private test set). Papers already used for training
questions (train split, batches) are kept but flagged, so a later draw can skip or include them on purpose.
Very short or very long texts are flagged, not edited.

    python training/corpus/prepare_corpus.py \
        --root /gpfs_common/share01/maize/ntanduk/evidence_search \
        --root /gpfs_common/share01/maize/ntanduk/design/evidence \
        --splits training/paper_questions/splits --batches training/paper_questions/batches \
        --out /gpfs_common/share01/maize/ntanduk/corpus/corpus_v1_$(date +%Y%m%d_%H%M)

The output folder must not exist (outputs are never overwritten). It holds manifest.jsonl,
excluded.tsv and report.json.
"""
import argparse, csv, glob, hashlib, json, os, re, sys

csv.field_size_limit(10 ** 9)
PMCID = re.compile(r"^PMC\d+$")


def norm_doi(x):
    x = (x or "").strip().lower()
    x = re.sub(r"^https?://(dx\.)?doi\.org/", "", x)
    return x


def read_split_ids(paths):
    """PMCIDs and DOIs named in jsonl rows (fields pmcid / doi)."""
    pmcids, dois = set(), set()
    for p in paths:
        opener = open
        if p.endswith(".gz"):
            import gzip
            opener = gzip.open
        with opener(p, "rt", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                if row.get("pmcid"):
                    pmcids.add(row["pmcid"].strip())
                if row.get("doi"):
                    dois.add(norm_doi(row["doi"]))
    return pmcids, dois


def read_id_file(path):
    """One identifier per line: PMCIDs or DOIs, '#' comments allowed."""
    pmcids, dois = set(), set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            x = line.split("#", 1)[0].strip()
            if not x:
                continue
            (pmcids if PMCID.match(x) else dois).add(x if PMCID.match(x) else norm_doi(x))
    return pmcids, dois


def scan_root(root):
    """Yield (topic, pmcid, text_path, metadata_row) for every methods text under one harvest root."""
    for topic_dir in sorted(glob.glob(os.path.join(root, "*"))):
        if not os.path.isdir(topic_dir) or os.path.basename(topic_dir).startswith("_"):
            continue
        topic = os.path.basename(topic_dir)
        meta = {}
        pf = os.path.join(topic_dir, "papers.tsv")
        if os.path.exists(pf):
            with open(pf, encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                    if row.get("pmcid"):
                        meta[row["pmcid"].strip()] = row
        for tp in sorted(glob.glob(os.path.join(topic_dir, "methods_text", "PMC*.txt"))):
            pmcid = os.path.basename(tp)[:-4]
            if PMCID.match(pmcid):
                yield topic, pmcid, os.path.abspath(tp), meta.get(pmcid, {})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", action="append", required=True, help="harvest root (repeatable)")
    ap.add_argument("--splits", required=True, help="folder with train/dev/test jsonl splits")
    ap.add_argument("--batches", help="folder of already-labelled batches (*.jsonl[.gz]); flagged, not excluded")
    ap.add_argument("--exclude-ids", action="append", default=[], help="file of PMCIDs/DOIs to exclude (repeatable)")
    ap.add_argument("--min-chars", type=int, default=800)
    ap.add_argument("--max-chars", type=int, default=60000)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    if os.path.exists(a.out):
        sys.exit(f"refusing to overwrite existing output folder {a.out}")

    split_files = sorted(glob.glob(os.path.join(a.splits, "*.jsonl")))
    held_files = [p for p in split_files if not os.path.basename(p).startswith("train")]
    train_files = [p for p in split_files if os.path.basename(p).startswith("train")]
    if not held_files:
        sys.exit(f"no held-out split files found in {a.splits}")
    held_pmcid, held_doi = read_split_ids(held_files)
    for p in a.exclude_ids:
        x, y = read_id_file(p)
        held_pmcid |= x
        held_doi |= y
    train_pmcid, train_doi = read_split_ids(train_files)
    if a.batches:
        bp, bd = read_split_ids(sorted(glob.glob(os.path.join(a.batches, "*.jsonl*"))))
        train_pmcid |= bp
        train_doi |= bd

    papers = {}
    n_files = 0
    for root in a.root:
        if not os.path.isdir(root):
            sys.exit(f"harvest root not found: {root}")
        for topic, pmcid, tp, meta in scan_root(root):
            n_files += 1
            rec = papers.get(pmcid)
            size = os.path.getsize(tp)
            if rec is None:
                rec = papers[pmcid] = {"pmcid": pmcid, "topics": [], "paths": [], "pmid": "", "doi": "",
                                       "year": "", "title": "", "journal": ""}
            rec["topics"].append(topic)
            rec["paths"].append((size, tp))
            for k in ("pmid", "doi", "year", "title", "journal"):
                if not rec[k] and meta.get(k):
                    rec[k] = meta[k].strip()

    os.makedirs(a.out)
    kept, excluded = [], []
    flags_count = {}
    text_hashes = {}
    for pmcid in sorted(papers):
        rec = papers[pmcid]
        size, path = max(rec.pop("paths"))          # the longest copy if a paper was saved more than once
        with open(path, "rb") as f:
            raw = f.read()
        text = raw.decode("utf-8", errors="replace")
        rec.update(path=path, n_chars=len(text), sha256=hashlib.sha256(raw).hexdigest(),
                   topics=sorted(set(rec["topics"])), doi=norm_doi(rec["doi"]))
        why = []
        if pmcid in held_pmcid:
            why.append("held_out_pmcid")
        if rec["doi"] and rec["doi"] in held_doi:
            why.append("held_out_doi")
        if why:
            excluded.append((pmcid, ";".join(why), rec["doi"], ";".join(rec["topics"])))
            continue
        flags = []
        if pmcid in train_pmcid or (rec["doi"] and rec["doi"] in train_doi):
            flags.append("already_used_for_training_questions")
        if rec["n_chars"] < a.min_chars:
            flags.append("short_text")
        if rec["n_chars"] > a.max_chars:
            flags.append("long_text")
        if rec["sha256"] in text_hashes:
            flags.append("same_text_as_" + text_hashes[rec["sha256"]])
        else:
            text_hashes[rec["sha256"]] = pmcid
        for fl in flags:
            key = "same_text" if fl.startswith("same_text_as_") else fl
            flags_count[key] = flags_count.get(key, 0) + 1
        rec["flags"] = flags
        kept.append(rec)

    with open(os.path.join(a.out, "manifest.jsonl"), "x", encoding="utf-8") as f:
        for rec in kept:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    with open(os.path.join(a.out, "excluded.tsv"), "x", encoding="utf-8") as f:
        f.write("pmcid\treason\tdoi\ttopics\n")
        for row in excluded:
            f.write("\t".join(row) + "\n")

    by_topic = {}
    for rec in kept:
        for t in rec["topics"]:
            by_topic[t] = by_topic.get(t, 0) + 1
    multi = sum(1 for rec in kept if len(rec["topics"]) > 1)
    usable = sum(1 for rec in kept if not any(fl in ("short_text", "long_text") or fl.startswith("same_text_as_")
                                              for fl in rec["flags"]))
    report = {
        "roots": [os.path.abspath(r) for r in a.root],
        "methods_files_seen": n_files,
        "unique_papers": len(papers),
        "excluded_held_out": len(excluded),
        "kept": len(kept),
        "kept_without_length_or_duplicate_flags": usable,
        "kept_in_more_than_one_topic": multi,
        "flags": dict(sorted(flags_count.items())),
        "kept_by_topic": dict(sorted(by_topic.items())),
        "held_out_files": [os.path.basename(p) for p in held_files],
        "held_out_ids": {"pmcid": len(held_pmcid), "doi": len(held_doi)},
        "exclude_id_files": a.exclude_ids,
        "length_bounds_chars": [a.min_chars, a.max_chars],
    }
    with open(os.path.join(a.out, "report.json"), "x", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    print(json.dumps({k: report[k] for k in ("methods_files_seen", "unique_papers", "excluded_held_out", "kept",
                                             "kept_without_length_or_duplicate_flags")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
