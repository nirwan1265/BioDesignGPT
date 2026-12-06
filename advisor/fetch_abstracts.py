"""Abstracts for the advisor's study paths, from Europe PMC (login node: it needs the internet).

The corpus keeps each paper's methods section only; a study path's outcome (what the study found) is in its
abstract. This fetches the abstracts of the papers selected by --select from Europe PMC's REST search
(resultType=core), 50 PMCIDs per request, one request per second.
    python advisor/fetch_abstracts.py --index INDEX_DIR --select maize --out $BASE/advisor_index/abstracts_maize_v1.jsonl
--select: a regular expression matched (case-insensitive) against each paper's title and the screen's organism
words; 'maize' means maize|zea mays|corn. Output rows: pmcid, pmid, title, abstract (empty if Europe PMC has none).
--skip earlier files fetches only papers not in them (after the corpus grows). The output file is never overwritten.
"""
import argparse, json, os, re, sys, time, urllib.parse, urllib.request

API = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
PRESETS = {"maize": r"\b(maize|zea mays|corn)\b", "all": r"."}


def select(index_dir, pattern):
    rx = re.compile(PRESETS.get(pattern, pattern), re.I)
    out = []
    for line in open(os.path.join(index_dir, "papers.jsonl"), encoding="utf-8"):
        p = json.loads(line)
        if rx.search(f"{p.get('title', '')} {p.get('organism', '')}"):
            out.append(p)
    return out


def fetch(pmcids):
    q = " OR ".join(f"PMCID:{p}" for p in pmcids)
    url = API + "?" + urllib.parse.urlencode({"query": q, "resultType": "core", "format": "json", "pageSize": len(pmcids)})
    with urllib.request.urlopen(url, timeout=60) as r:
        data = json.load(r)
    got = {}
    for res in data.get("resultList", {}).get("result", []):
        if res.get("pmcid"):
            got[res["pmcid"]] = {"pmid": res.get("pmid", ""), "abstract": re.sub(r"<[^>]+>", "", res.get("abstractText") or "")}
    return got


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True)
    ap.add_argument("--select", default="maize")
    ap.add_argument("--out", required=True)
    ap.add_argument("--batch", type=int, default=50)
    ap.add_argument("--skip", nargs="*", default=[], help="earlier abstracts files: their papers are not fetched again (new papers only)")
    a = ap.parse_args()
    if os.path.exists(a.out):
        sys.exit(f"{a.out} exists; never overwritten")
    papers = select(a.index, a.select)
    done = {json.loads(l)["pmcid"] for f in a.skip for l in open(f, encoding="utf-8")}
    if done:
        papers = [p for p in papers if p["pmcid"] not in done]
        print(f"{len(done)} papers already in {len(a.skip)} earlier file(s): skipped", flush=True)
    print(f"{len(papers)} papers selected by '{a.select}'", flush=True)
    rows, missing = [], 0
    for i in range(0, len(papers), a.batch):
        chunk = papers[i:i + a.batch]
        for attempt in range(3):
            try:
                got = fetch([p["pmcid"] for p in chunk]); break
            except Exception as e:
                print(f"  retry {attempt + 1}: {e}", flush=True); time.sleep(5 * (attempt + 1))
        else:
            got = {}
        for p in chunk:
            g = got.get(p["pmcid"], {})
            missing += not g.get("abstract")
            rows.append({"pmcid": p["pmcid"], "pmid": g.get("pmid", ""), "title": p.get("title", ""), "abstract": g.get("abstract", "")})
        print(f"  {min(i + a.batch, len(papers))}/{len(papers)}", flush=True)
        time.sleep(1)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "x", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} rows ({missing} without an abstract) -> {a.out}")


if __name__ == "__main__":
    main()
