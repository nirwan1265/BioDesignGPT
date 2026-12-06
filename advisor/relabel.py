"""Re-label the assays and analyses of existing cards with the current techniques.tsv kinds.

Cards made before a kind existed (enrichment, clustering_or_ordination, classification_or_prediction,
sequencing_assembly, questionnaire) had to use the nearest one, so GO enrichment was called `association` and
genome assembly `genotyping`, with the wrong suite links. This pass reads only each card's technique names and
their verified quotes (no paper text), asks the teacher for each item's kind from the current list, and writes
the cards again with the new kinds and links. Names, quotes and everything else on the card are unchanged; a
change is noted in the card's checks. Each input file gets a new file `<stem>_relabeled.jsonl`; nothing is
overwritten.
"""
import argparse, json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import answer, paths  # noqa: E402

FIELDS = (("assay", "assays"), ("analysis", "analyses"))
SYSTEM = (
    "You label the techniques of one study. Each item is a technique as the paper names it, with the paper's words. "
    "Give each item the kind it is, from the list for its field. Assay kinds: "
    + "; ".join(f"{v} = {d}" for v, d, _ in paths.TECH["assay"]) + ". Analysis kinds: "
    + "; ".join(f"{v} = {d}" for v, d, _ in paths.TECH["analysis"]) + ". Answer in the same order, one kind per item."
)
_SCHEMAS = {}


def schema(na, nn):
    if (na, nn) not in _SCHEMAS:
        item = lambda f: {"type": "object", "additionalProperties": False, "required": ["kind"],
                          "properties": {"kind": {"enum": paths.VALUES[f]}}}
        _SCHEMAS[(na, nn)] = {
            "type": "object", "additionalProperties": False, "required": ["assays", "analyses"],
            "properties": {"assays": {"type": "array", "minItems": na, "maxItems": na, "items": item("assay")},
                           "analyses": {"type": "array", "minItems": nn, "maxItems": nn, "items": item("analysis")}}}
    return _SCHEMAS[(na, nn)]


def prompt(card):
    t = card["techniques"]
    lines = [f"Study: {card.get('title', '')}"]
    for field, key in FIELDS:
        for i, x in enumerate(t.get(key) or [], 1):
            lines.append(f"{key[:-1] if key == 'assays' else 'analysis'} {i}: {x.get('name', '')} | words: {x.get('quote', '')}")
    return "\n".join(lines)


def apply(card, labels):
    """New kinds and links; the old kind is kept in checks when it changes."""
    t = card["techniques"]
    for field, key in FIELDS:
        for x, lab in zip(t.get(key) or [], labels.get(key) or []):
            new = lab.get("kind")
            if new and new != x.get("kind"):
                card.setdefault("checks", []).append(f"{field} relabeled: {x.get('kind')} -> {new} ({x.get('name', '')})")
                x["kind"] = new
                x["links"] = paths.LINKS.get((field, new), {})
    return card


class Fake:
    def run(self, jobs):
        out = []
        for _, u, sc in jobs:
            na, nn = (sc["properties"][k]["minItems"] for k in ("assays", "analyses"))
            out.append(json.dumps({"assays": [{"kind": "sequencing_assembly"}] * na, "analyses": [{"kind": "enrichment"}] * nn}))
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cards", nargs="+", required=True)
    ap.add_argument("--backend", default="vllm", choices=["vllm", "fake"])
    ap.add_argument("--max-num-seqs", type=int, default=64)
    a = ap.parse_args()
    outs = [os.path.splitext(f)[0] + "_relabeled.jsonl" for f in a.cards]
    for o in outs:
        if os.path.exists(o):
            sys.exit(f"{o} exists; never overwritten")
    be = Fake() if a.backend == "fake" else answer.Teacher(a.max_num_seqs, max_model_len=4096)
    t0, n_card, n_change = time.time(), 0, 0
    for f, o in zip(a.cards, outs):
        rows = [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]
        todo = [i for i, r in enumerate(rows) if "techniques" in r and (r["techniques"].get("assays") or r["techniques"].get("analyses"))]
        jobs = []
        for i in todo:
            t = rows[i]["techniques"]
            sc = schema(len(t.get("assays") or []), len(t.get("analyses") or []))
            if a.backend != "fake" and id(sc) not in be.params:
                be.params[id(sc)] = be._mk(sc, 40 + 12 * (len(t.get("assays") or []) + len(t.get("analyses") or [])))
            jobs.append((SYSTEM, prompt(rows[i]), sc))
        for i, txt in zip(todo, be.run(jobs)):
            lab = answer.parse(txt)
            if lab:
                before = len(rows[i].get("checks", []))
                apply(rows[i], lab)
                n_change += len(rows[i].get("checks", [])) - before
        with open(o, "x", encoding="utf-8") as w:
            for r in rows:
                w.write(json.dumps(r, ensure_ascii=False) + "\n")
        n_card += len(todo)
        print(f"{f}: {len(todo)} cards relabeled -> {o}", flush=True)
    print(json.dumps({"cards": n_card, "kinds_changed": n_change, "seconds": round(time.time() - t0)}), flush=True)


if __name__ == "__main__":
    main()
