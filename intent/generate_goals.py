#!/usr/bin/env python3
"""Questions for the goals the paper questions almost never ask (survival, regression, ranking, heritability,
GWAS, QTL, correlation, agreement, segregation ratios, microbiome, single cell, pure sample-size questions,
unsupported analyses ...), each set in the organism and assay of a real paper question, checked blind.

For each goal the teacher writes --per-goal questions; each starts from a random paper question of the source split
as context (organism, assay, setting) and asks for that goal in a random style. The teacher then labels every
question blind (no goal shown); a question is kept only if the blind label passes common.check and has that goal.

    python intent/generate_goals.py --source train --role train --per-goal 120 --out intent/generated   (cluster, GPU)
    python intent/generate_goals.py --source dev   --role dev   --per-goal 15  --out intent/generated
    python intent/generate_goals.py --backend fake --source dev --role dev --per-goal 2 --out /tmp/g       (pipeline test)

Output intent/generated/seeded_<role>_<source>_<run>.jsonl (same row format as generate_variants.py; never overwritten).
"""
import argparse, json, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
from generate_variants import STYLES, SPLITS, Fake, Teacher, clean  # noqa: E402

GOAL_DEF = {
    "survival": "the time until an event (germination, flowering day, death, wilting, failure, relapse) compared between groups; "
                "the person records when each unit has the event",
    "regression": "how the outcome changes with a measured continuous predictor (a slope on something measured, not an applied treatment)",
    "association": "which genetic markers are associated with a trait across a diversity panel or population (GWAS, eQTL)",
    "qtl_mapping": "QTL for a trait in an experimental cross (F2, RILs, backcross, bulked segregants)",
    "genomic_prediction": "predicting the traits or breeding values of untested lines or animals from their markers",
    "variance_components": "how much of the variation in a trait is genetic (heritability, repeatability, variance components)",
    "ranking": "which entries (lines, hybrids, varieties, strains, breeds) are best, or how they rank",
    "correlation": "whether two measured variables go together (are correlated) across the same units",
    "agreement": "whether two raters, instruments or methods give the same values on the same units",
    "expected_ratio": "whether the counts in classes fit an expected ratio (such as 3:1 or 9:3:3:1 segregation, or a 1:1 sex ratio)",
    "differential_abundance": "which microbial taxa or genes change in abundance between groups (amplicon or metagenomic data)",
    "community_composition": "whether whole microbial communities differ between groups (beta diversity)",
    "alpha_diversity": "whether the diversity within each sample (richness, Shannon) differs between groups",
    "cell_composition": "whether the proportions of cell types differ between conditions (single-cell data)",
    "transcript_usage": "whether isoform or splicing usage changes between conditions",
    "biomarker_classification": "which measured features best classify or predict the group a sample belongs to",
    "coexpression_network": "which genes form co-expression modules or networks",
    "none_stated": "only help with the design or the number of replicates or samples; the question names no treatment, group, "
                   "factor or comparison",
    "unsupported": "an analysis that is none of the usual comparisons, for example pathway or GO enrichment, causal mediation, "
                   "a selection scan, phylogenetic signal or a metabolic flux model",
}


SEED_SYS = """You write the question a researcher would type into an experimental-design assistant.
Write only the question text, nothing else."""


def write_msgs(context, goal, style):
    return [{"role": "system", "content": SEED_SYS},
            {"role": "user", "content": f"Context study: {context}\n\nWrite a new question from a researcher who works with the same organism "
                                        f"(and the same assay if it fits) and whose question asks {GOAL_DEF[goal]}. Change the design as needed so "
                                        f"the question makes sense. Style: {style}. Do not name the statistical method or the type of goal; write it "
                                        f"the way a researcher would. Write only the question."}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--role", required=True, choices=["train", "dev", "eval"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--per-goal", type=int, default=120)
    ap.add_argument("--goals", nargs="*", default=list(GOAL_DEF))
    ap.add_argument("--backend", default="vllm", choices=["vllm", "fake"])
    ap.add_argument("--model", default=os.environ.get("TEACHER", "Qwen/Qwen2.5-32B-Instruct"))
    ap.add_argument("--tp", type=int, default=1)
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--tag", default=None)
    a = ap.parse_args()
    if a.role == "train" and a.source.startswith("test"):
        sys.exit("training questions are never written from test splits")
    tag = a.tag or common.run_tag()
    rng = random.Random(a.seed)
    src = [json.loads(l) for l in open(os.path.join(SPLITS, f"{a.source}.jsonl"), encoding="utf-8") if l.strip()]
    jobs = [(g, rng.choice(src), rng.choice(STYLES)) for g in a.goals for _ in range(a.per_goal)]
    be = Fake() if a.backend == "fake" else Teacher(a.model, a.tp)
    qs = [clean(x) for x in be.write([write_msgs(c["prompt"], g, st) for g, c, st in jobs])]
    blind = [common.parse(x) for x in be.label(qs)]
    out = os.path.join(a.out, f"seeded_{a.role}_{a.source}_{tag}.jsonl")
    stats = {}
    with common.new_file(out) as fh:
        for i, ((g, c, st), q, lb) in enumerate(zip(jobs, qs, blind)):
            probs = common.check(lb, q) if q else ["empty question"]
            got = (lb or {}).get("analysis_goal") if isinstance(lb, dict) else None
            ok = not probs and got == g
            why = "; ".join(probs) if probs else ("" if ok else f"blind goal {got} != {g}")
            s = stats.setdefault(g, [0, 0]); s[0] += 1; s[1] += ok
            fh.write(json.dumps({"id": f"{a.role}_seed_{g}_{i:05d}", "source_id": c["id"], "role": a.role, "pair_id": f"{a.role}_seed_{g}_{i:05d}",
                                 "target_goal": g, "intent_key": g, "style": st, "question": q, "target": {"goal": g, "terms": []},
                                 "label": lb, "kept": ok, "why": why}, ensure_ascii=False) + "\n")
    print(f"{a.source} -> {out}: {len(jobs)} questions, kept {sum(v[1] for v in stats.values())}")
    for g, (n, k) in stats.items():
        print(f"  {g:24s} written {n:4d}  kept {k:4d}")


if __name__ == "__main__":
    main()
