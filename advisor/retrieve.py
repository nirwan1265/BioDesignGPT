"""Search the screened paper corpus for the methods passages that answer a design question.

Two levels, both BM25 (Robertson & Zaragoza 2009; k1 = 1.2, b = 0.75):
  1. papers: one document per candidate paper (title, the screen's organism and comparison words, and the whole
     methods text), built once into a sparse matrix (build);
  2. passages: the top papers' methods text is cut into passages of about PASSAGE_CHARS at sentence ends and
     scored with the same idf; each paper keeps its best passages.
No embeddings and no model: what is retrieved is reproducible and every passage is the paper's own text.

    python advisor/retrieve.py build --manifest CORPUS/manifest.jsonl --candidates corpus_runs/candidates_v1/candidates.jsonl.gz --out INDEX_DIR
    python advisor/retrieve.py search --index INDEX_DIR "maize nitrogen use efficiency field trial"
The index folder is never overwritten.
"""
import argparse, array, gzip, json, os, re, sys
import numpy as np

K1, B = 1.2, 0.75
PASSAGE_CHARS = 1000
# function words carry no topic; a short fixed list (no domain words)
STOP = set("""a an the and or of in on at to for from by with without as is are was were be been being this that these
those it its into than then there their our we us they them which who whom whose what when where how why also not no
nor but if so such each per both either neither all any some most more other same very can could may might will would
shall should do does did done has have had having i you he she his her my your""".split())
TOKEN = re.compile(r"[a-z0-9][a-z0-9\-]*[a-z0-9]|[a-z0-9]")


def stem(t):
    """A light, general suffix strip so 'compared' meets 'compare' and 'lines' meets 'line' (no word lists)."""
    if len(t) > 5 and t.endswith("ies"):
        return t[:-3] + "y"
    for suf, keep in (("ing", 5), ("ed", 4), ("es", 4), ("s", 3)):
        if t.endswith(suf) and len(t) - len(suf) >= keep and not t.endswith("ss"):
            t = t[: -len(suf)]
            break
    return t[:-1] if len(t) > 4 and t.endswith("e") else t   # 'compare' and 'compar(ed)' meet


def tokens(text):
    return [stem(t) for t in TOKEN.findall((text or "").lower()) if t not in STOP and len(t) > 1]


def read_text(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return " ".join(f.read().split())


def build(a):
    from scipy import sparse
    if os.path.exists(a.out):
        sys.exit(f"{a.out} exists; the index is never overwritten")
    meta = {}
    with gzip.open(a.candidates, "rt", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            meta[r["pmcid"]] = r
    # compact typed arrays: tens of millions of (paper, term, count) entries
    papers, vocab, lengths = [], {}, []
    rows, cols, vals = array.array("i"), array.array("i"), array.array("f")
    with open(a.manifest, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            c = meta.get(r["pmcid"])
            if c is None or not r.get("path") or not os.path.exists(r["path"]):
                continue
            head = " ".join([c.get("title") or r.get("title") or "", c.get("organism") or "", c.get("comparison") or ""])
            toks = tokens(head) * 2 + tokens(read_text(r["path"]))   # title and the screen's quotes count twice
            counts = {}
            for t in toks:
                j = vocab.setdefault(t, len(vocab))
                counts[j] = counts.get(j, 0) + 1
            i = len(papers)
            rows.extend([i] * len(counts)); cols.extend(counts.keys()); vals.extend(counts.values())
            lengths.append(len(toks))
            papers.append({"pmcid": r["pmcid"], "path": r["path"], "title": c.get("title") or r.get("title") or "",
                           "year": r.get("year", ""), "journal": r.get("journal", ""), "doi": r.get("doi", ""),
                           "topics": c.get("topics") or r.get("topics") or [], "organism": c.get("organism", ""),
                           "comparison": c.get("comparison", "")})
            if len(papers) % 2000 == 0:
                print(f"{len(papers)} papers, {len(vocab)} terms", flush=True)
            if a.limit and len(papers) >= a.limit:
                break
    tf = sparse.csr_matrix((np.frombuffer(vals, dtype=np.float32), (np.frombuffer(rows, dtype=np.int32), np.frombuffer(cols, dtype=np.int32))),
                           shape=(len(papers), len(vocab)))
    df = np.asarray((tf > 0).sum(axis=0)).ravel()
    n = len(papers)
    idf = np.log(1 + (n - df + 0.5) / (df + 0.5)).astype(np.float32)
    os.makedirs(a.out)
    sparse.save_npz(os.path.join(a.out, "tf.npz"), tf)
    np.save(os.path.join(a.out, "idf.npy"), idf)
    np.save(os.path.join(a.out, "lengths.npy"), np.array(lengths, dtype=np.float32))
    with open(os.path.join(a.out, "vocab.json"), "w", encoding="utf-8") as f:
        json.dump(vocab, f)
    with open(os.path.join(a.out, "papers.jsonl"), "w", encoding="utf-8") as f:
        for p in papers:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    info = {"papers": n, "vocabulary": len(vocab), "manifest": os.path.abspath(a.manifest),
            "candidates": os.path.abspath(a.candidates), "k1": K1, "b": B}
    with open(os.path.join(a.out, "index.json"), "w") as f:
        json.dump(info, f, indent=1)
    print(json.dumps(info))


class Index:
    def __init__(self, folder):
        from scipy import sparse
        self.tf = sparse.load_npz(os.path.join(folder, "tf.npz")).tocsc()
        self.idf = np.load(os.path.join(folder, "idf.npy"))
        self.len = np.load(os.path.join(folder, "lengths.npy"))
        self.avg = float(self.len.mean()) if len(self.len) else 1.0
        self.vocab = json.load(open(os.path.join(folder, "vocab.json"), encoding="utf-8"))
        self.papers = [json.loads(l) for l in open(os.path.join(folder, "papers.jsonl"), encoding="utf-8")]

    def _terms(self, q):
        return [self.vocab[t] for t in dict.fromkeys(tokens(q)) if t in self.vocab]

    def required(self, q):
        """The question's specific terms: those whose idf is at least the median idf of the question's terms
        (common words like 'field', 'lines' or 'experiment' fall below it). A paper must use all of them."""
        cols = self._terms(q)
        if len(cols) < 2:
            return cols
        med = float(np.median(self.idf[cols]))
        return [j for j in cols if self.idf[j] >= med]

    def specific(self, phrase, max_share=0.5):
        """True when the phrase's most specific word is used by fewer than max_share of all papers: a word most
        papers use ('lines', 'plants', 'field') cannot narrow the search to a topic. Half, not less: topic words
        also turn up in lab methods (liquid nitrogen) and a quarter dropped real topics."""
        cols = self._terms(phrase)
        if not cols:
            return False
        n = len(self.papers)
        best = max(cols, key=lambda j: self.idf[j])
        return self.tf[:, best].nnz < max_share * n

    def has_any(self, phrase, mode="any"):
        """Papers using a phrase (boolean mask), or None if none of its words is indexed. mode any: at least one of its
        words (names: 'maize Zea mays'); top: its most specific word (factors: 'low and high nitrogen' -> nitrogen)."""
        cols = self._terms(phrase)
        if not cols:
            return None
        if mode == "top":
            cols = [max(cols, key=lambda j: self.idf[j])]
        m = np.zeros(len(self.papers), dtype=bool)
        for j in cols:
            m[self.tf[:, j].indices] = True
        return m

    def papers_for(self, q, k=30, require=True, must=None):
        """BM25 over papers. must: phrases each of which a paper has to use (any one word of each phrase), e.g. the
        organism and the factor read from the question; without them, the question's specific terms (required)."""
        cols = self._terms(q)
        score = np.zeros(len(self.papers), dtype=np.float32)
        has = np.ones(len(self.papers), dtype=bool)
        if must:
            for ph, mode in must:
                if mode == "oneof":   # a list of phrases: the paper uses the most specific word of at least one
                    ms = [self.has_any(x, "top") for x in ph]
                    ms = [x for x in ms if x is not None]
                    m = np.logical_or.reduce(ms) if ms else None
                else:
                    m = self.has_any(ph, mode)
                if m is not None:
                    has &= m
        elif require:
            for j in self.required(q):
                m = np.zeros(len(self.papers), dtype=bool); m[self.tf[:, j].indices] = True
                has &= m
        norm = K1 * (1 - B + B * self.len / self.avg)
        for j in cols:
            col = self.tf[:, j]
            idx, tf = col.indices, col.data
            score[idx] += self.idf[j] * tf * (K1 + 1) / (tf + norm[idx])
        score[~has] = 0
        top = np.argsort(-score)[:k]
        return [(self.papers[i], float(score[i])) for i in top if score[i] > 0]

    def passages_for(self, q, paper, per_paper=2):
        """The paper's methods text cut at sentence ends into ~PASSAGE_CHARS pieces, best per_paper by BM25."""
        text = read_text(paper["path"])
        pieces, cur = [], ""
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(])", text):
            if cur and len(cur) + len(s) > PASSAGE_CHARS:
                pieces.append(cur); cur = s
            else:
                cur = f"{cur} {s}".strip()
        if cur:
            pieces.append(cur)
        qt = [t for t in dict.fromkeys(tokens(q)) if t in self.vocab]
        avg = sum(len(tokens(p)) for p in pieces) / max(1, len(pieces))
        scored = []
        for i, p in enumerate(pieces):
            pt = tokens(p); c = {}
            for t in pt:
                c[t] = c.get(t, 0) + 1
            s = sum(self.idf[self.vocab[t]] * c[t] * (K1 + 1) / (c[t] + K1 * (1 - B + B * len(pt) / max(avg, 1)))
                    for t in qt if t in c)
            scored.append((s, i, p))
        best = sorted(scored, key=lambda x: -x[0])[:per_paper]
        return [(p, float(s)) for s, i, p in sorted(best, key=lambda x: x[1]) if s > 0]


def retrieve(index, question, n_papers=8, per_paper=2, pool=30, must=None, terms=()):
    """Papers using all of the question's specific terms (Index.required), best first, each with its best passages."""
    out = []
    q = " ".join([question, *terms])
    for paper, score in index.papers_for(q, pool, must=must):
        ps = index.passages_for(q, paper, per_paper)
        if ps:
            out.append({"paper": paper, "paper_score": score, "passages": ps})
        if len(out) >= n_papers:
            break
    return out


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--manifest", required=True); b.add_argument("--candidates", required=True)
    b.add_argument("--out", required=True); b.add_argument("--limit", type=int, default=0)
    s = sub.add_parser("search"); s.add_argument("--index", required=True); s.add_argument("query")
    s.add_argument("--n", type=int, default=8)
    a = ap.parse_args()
    if a.cmd == "build":
        build(a)
    else:
        ix = Index(a.index)
        print("required terms:", [t for t, j in ix.vocab.items() if j in set(ix.required(a.query))])
        for r in retrieve(ix, a.query, a.n):
            p = r["paper"]
            print(f"{p['pmcid']}  {r['paper_score']:.1f}  {p['title'][:90]}")
            for text, sc in r["passages"]:
                print(f"    [{sc:.1f}] {text[:160]}...")


if __name__ == "__main__":
    main()
