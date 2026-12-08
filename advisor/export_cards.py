"""Pack the advisor for a service without the corpus index or a GPU (the BioCore advisor Space).

Writes into --out: cards.jsonl.gz (each paper's last valid card, without the fields answers never use: checks,
technique quotes and links, which the service recomputes from techniques.tsv), idf.json (the corpus index's word
weights for the words the cards use), the trait ontologies given, the advisor code it runs (advise, answer,
gemini, paths, retrieve, traits, techniques.tsv) and manifest.json (counts, sources, sha256 of every file). The
folder is uploaded as one versioned Hugging Face dataset repo; nothing in it is a key or token.
"""
import argparse, collections, gzip, hashlib, json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import advise, retrieve  # noqa: E402

CODE = ["advise.py", "answer.py", "gemini.py", "paths.py", "retrieve.py", "traits.py", "techniques.tsv", "../inst/agent/rules.tsv"]


def slim(c):
    c = {k: v for k, v in c.items() if k not in ("checks", "has_abstract")}
    t = c.get("techniques")
    if t:
        t = dict(t)
        for key in ("assays", "analyses"):
            t[key] = [{k: v for k, v in x.items() if k not in ("quote", "links")} for x in t.get(key) or []]
        for key in ("layout", "population"):
            if t.get(key):
                t[key] = {k: v for k, v in t[key].items() if k != "links"}
        c["techniques"] = t
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", nargs="+", required=True)
    ap.add_argument("--index", required=True)
    ap.add_argument("--ontology", nargs="*", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if os.path.exists(a.out):
        sys.exit(f"{a.out} exists; never overwritten")
    os.makedirs(a.out)
    by = {}
    for f in a.paths:
        for l in open(f, encoding="utf-8"):
            c = json.loads(l)
            if "error" not in c:
                by[c["pmcid"]] = c
    cards = [slim(c) for c in by.values()]
    words = set()
    with gzip.open(os.path.join(a.out, "cards.jsonl.gz"), "wt", encoding="utf-8") as w:
        for c in cards:
            words.update(retrieve.tokens(advise.card_text(c)))
            w.write(json.dumps(c, ensure_ascii=False) + "\n")
    ix = retrieve.Index(a.index)
    terms = sorted(t for t in words if t in ix.vocab)
    json.dump({"terms": terms, "idf": [float(ix.idf[ix.vocab[t]]) for t in terms]},
              open(os.path.join(a.out, "idf.json"), "w", encoding="utf-8"))
    os.makedirs(os.path.join(a.out, "ontologies"))
    for o in a.ontology:
        shutil.copy(o, os.path.join(a.out, "ontologies", os.path.basename(o)))
    os.makedirs(os.path.join(a.out, "code"))
    for f in CODE:
        shutil.copy(os.path.join(HERE, f), os.path.join(a.out, "code", os.path.basename(f)))
    orgs = collections.Counter((c.get("organism") or {}).get("name", "not named") for c in cards)
    files = {}
    for root, _, fs in os.walk(a.out):
        for f in fs:
            p = os.path.join(root, f)
            files[os.path.relpath(p, a.out)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    man = {"cards": len(cards), "terms": len(terms), "advisor_version": advise.VERSION, "sources": a.paths,
           "index": a.index, "top_organisms": orgs.most_common(25), "files": files}
    json.dump(man, open(os.path.join(a.out, "manifest.json"), "w"), indent=1)
    print(json.dumps({k: man[k] for k in ("cards", "terms", "advisor_version")}))
    print("size MB:", round(sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(a.out) for f in fs) / 1e6, 1))


if __name__ == "__main__":
    main()
