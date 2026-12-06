"""Trait levels for study outcomes, read from trait ontologies (no trait lists in this code).

A study's measured outcome ("dry grain yield", "grain yield and green cob yield") is matched to terms of any OBO
trait ontology given (Plant Trait Ontology TO, Vertebrate Trait VT, Clinical Measurement CMO, ...), and studies are
grouped under a broader term of that ontology's own hierarchy (yield trait > grain yield trait). Nothing about
any trait is written here; everything comes from the files:

- A file's own terms are those with its most common id prefix (TO's file also carries PO, CHEBI, GO terms).
- Labels are each term's name and its EXACT synonyms, in the advisor's tokens (retrieve.tokens).
- Words in more than `filler_share` of a file's labels are naming conventions of that ontology ("trait",
  "content" in TO) and are ignored when matching; they are found by counting, not listed.
- A measure is split at commas, semicolons, "and", "or" and slashes. English noun phrases end in their head
  ("nitrogen use EFFICIENCY", "dry grain YIELD"), so a part matches only a term whose label has the part's last
  word and whose content words are all in the part; then more content words, fewer label words the part lacks,
  an exact label, and a deeper term win. A part with no such term stays as written ("other measures").
- A heading is a term or one of its ancestors that covers at most `max_cover` of the ontology (so "plant trait"
  or "plant morphology trait" is never a heading). Within one group of studies, headings are chosen greedily to
  cover the most studies, preferring the more specific heading when two cover the same studies.
"""
import collections, re
import retrieve

SPLIT = re.compile(r"\s*(?:[,;/]|\band\b|\bor\b|\bvs\.?\b)\s*", re.I)


def read_obo(path):
    terms, cur = {}, None
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("["):
                cur = {"syn": [], "par": [], "obsolete": False} if line == "[Term]" else None
                continue
            if cur is None or not line:
                continue
            if line.startswith("id: "):
                cur["id"] = line[4:].strip(); terms[cur["id"]] = cur
            elif line.startswith("name: "):
                cur["name"] = line[6:].strip()
            elif line.startswith("synonym: "):
                m = re.match(r'synonym: "(.*)" (\w+)', line)
                if m and m.group(2) == "EXACT":
                    cur["syn"].append(m.group(1))
            elif line.startswith("is_a: "):
                cur["par"].append(line[6:].split()[0])
            elif line.startswith("is_obsolete: true"):
                cur["obsolete"] = True
    prefix = collections.Counter(t.split(":")[0] for t in terms).most_common(1)[0][0] if terms else ""
    return {k: v for k, v in terms.items() if k.startswith(prefix + ":") and not v["obsolete"] and v.get("name")}


class Traits:
    def __init__(self, obo_paths, filler_share=0.15, max_cover=0.05):
        self.T, self.labels, self.depth, self.cover = {}, [], {}, {}
        for path in obo_paths:
            T = read_obo(path)
            labs = [(tid, lab, set(retrieve.tokens(lab))) for tid, t in T.items() for lab in [t["name"]] + t["syn"]]
            share = collections.Counter(w for _, _, ws in labs for w in ws)
            filler = {w for w, c in share.items() if c > filler_share * len(labs)}
            self.labels += [(tid, ws - filler, ws, set(re.findall(r"[a-z0-9]+", lab.lower())), lab.lower())
                            for tid, lab, ws in labs if ws - filler]
            kids = collections.defaultdict(set)
            for tid, t in T.items():
                for p in t["par"]:
                    if p in T:
                        kids[p].add(tid)
            self.T.update(T)
            below = {}
            def count(t, seen=()):
                if t not in below:
                    below[t] = set()
                    for k in kids[t]:
                        if k not in seen:
                            below[t] |= {k} | count(k, seen + (t,))
                return below[t]
            for tid in T:
                self.cover[tid] = len(count(tid)) / max(1, len(T))
        for tid in self.T:
            self.depth[tid] = self._depth(tid, set())
        self.max_cover = max_cover

    def _depth(self, t, seen):
        ps = [p for p in self.T[t]["par"] if p in self.T and p not in seen]
        return 0 if not ps else 1 + min(self._depth(p, seen | {t}) for p in ps)

    def ancestors(self, t):
        out, todo = {t}, [t]
        while todo:
            for p in self.T[todo.pop()]["par"]:
                if p in self.T and p not in out:
                    out.add(p); todo.append(p)
        return out

    def match(self, part):
        toks = retrieve.tokens(part)
        if not toks:
            return None
        ws, head, raw = set(toks), toks[-1], set(re.findall(r"[a-z0-9]+", part.lower()))
        hits = [(len(c), -len(rawlab - raw), lab == part.lower().strip(), self.depth[tid], tid)
                for tid, c, full, rawlab, lab in self.labels if c <= ws and head in full]
        return max(hits)[-1] if hits else None

    def parts(self, measure):
        measure = re.sub(r"\([^)]*\)", " ", measure or "")
        return [p.strip() for p in SPLIT.split(measure) if p and p.strip()]

    def name(self, tid):
        return self.T[tid]["name"]

    def group(self, items):
        """items: [(study_id, measure)]. Returns ([(heading, n_studies, [(term, [study ids])])], {study: [unmatched parts]})."""
        terms, other = collections.defaultdict(set), collections.defaultdict(list)
        for sid, measure in items:
            for part in self.parts(measure):
                tid = self.match(part)
                if tid:
                    terms[tid].add(sid)
                else:
                    other[sid].append(part)
        heads = {t: {a for a in self.ancestors(t) if self.cover[a] <= self.max_cover} or {t} for t in terms}
        left, out = set(terms), []
        while left:
            cand = collections.defaultdict(set)
            for t in left:
                for h in heads[t]:
                    cand[h].add(t)
            h = max(cand, key=lambda h: (len(set().union(*(terms[t] for t in cand[h]))), len(cand[h]), self.depth[h]))
            ts = sorted(cand[h], key=lambda t: -len(terms[t]))
            studies = set().union(*(terms[t] for t in ts))
            out.append((self.name(h), len(studies), [(self.name(t), sorted(terms[t])) for t in ts]))
            left -= set(ts)
        out.sort(key=lambda x: -x[1])
        return out, dict(other)


def summary(traits, items):
    """One line for a group of studies: 'yield trait (6): grain yield trait 5, biomass yield 1; other: ...'."""
    if traits is None:
        return "; ".join(dict.fromkeys(m for _, m in items))
    out, other = traits.group(items)
    bits = []
    for head, n, ts in out:
        inner = [f"{'unspecified' if t == head else t} {len(s)}" for t, s in ts]
        if len(ts) == 1 and ts[0][0] == head:
            inner = []
        bits.append(f"{head} ({n})" + (": " + ", ".join(inner) if inner else ""))
    rest = list(dict.fromkeys(p for ps in other.values() for p in ps))
    if rest:
        bits.append("other measures: " + ", ".join(rest))
    return "; ".join(bits)
