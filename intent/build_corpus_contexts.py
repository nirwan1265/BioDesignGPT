"""Contexts for question writing from the screened paper corpus (corpus_runs/candidates_v1/candidates.jsonl.gz).

Each candidate paper becomes one short context: its title, the organism words and the comparison words the
relevance screen verified against the text. Papers are split by a hash of the PMCID (5% dev, the rest train), so a
paper is in one role only; held-out papers were already removed when the corpus was prepared. Only candidates whose
organism and comparison quotes were verified are used.
    python intent/build_corpus_contexts.py
Writes intent/corpus_contexts/{train,dev}.jsonl (rows: id, pmcid, prompt), replacing nothing: it refuses to run if
they exist.
"""
import gzip, hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "corpus_runs", "candidates_v1", "candidates.jsonl.gz")
OUT = os.path.join(HERE, "corpus_contexts")


def role(pmcid):
    return "dev" if int(hashlib.sha256(pmcid.encode()).hexdigest(), 16) % 100 < 5 else "train"


def main():
    if os.path.exists(OUT) and os.listdir(OUT):
        sys.exit(f"{OUT} exists; contexts are never overwritten")
    os.makedirs(OUT, exist_ok=True)
    rows = {"train": [], "dev": []}
    for line in gzip.open(SRC, "rt", encoding="utf-8"):
        r = json.loads(line)
        if str(r.get("organism_verified")) != "True" or str(r.get("comparison_verified")) != "True":
            continue
        title, org, cmp_ = (r.get("title") or "").strip(), (r.get("organism") or "").strip(), (r.get("comparison") or "").strip()
        if not title or not org or not cmp_:
            continue
        rl = role(r["pmcid"])
        if rl == "dev" and str(r.get("already_used_for_training_questions")) == "True":
            rl = "train"   # a paper that already gave training questions never seeds dev questions
        rows[rl].append({"id": f"corpus_{r['pmcid']}", "pmcid": r["pmcid"],
                         "prompt": f"{title} Organism: {org}. Compared: {cmp_}."})
    for rl, rs in rows.items():
        with open(os.path.join(OUT, f"{rl}.jsonl"), "x", encoding="utf-8") as fh:
            for x in rs:
                fh.write(json.dumps(x, ensure_ascii=False) + "\n")
        print(rl, len(rs))


if __name__ == "__main__":
    main()
