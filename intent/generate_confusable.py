#!/usr/bin/env python3
"""Round 3: confusable questions. The same cue word ("best", "consistent", "predict", "a new gene", "how fast", ...)
asks for different goals depending on what is compared; the student keyed on the word (r2 errors on hand-written
v1/v2 and in the app). For each cue the teacher writes one question per reading from the SAME paper-question context
(organism, assay, setting), so the readings form a group that differs in meaning, not in topic. Every question is
labelled blind (no goal shown) and kept only if the blind label passes common.check, has that reading's goal, and,
for readings with an applied factor, names it as a treatment (with the levels copied when the question names them).

    python intent/generate_confusable.py --source train --role train --per-cue 60 --out intent/generated   (cluster, GPU)
    python intent/generate_confusable.py --source dev   --role dev   --per-cue 8  --out intent/generated
    python intent/generate_confusable.py --backend fake --source dev --role dev --per-cue 1 --out /tmp/c    (pipeline test)

Output intent/generated/confusable_<role>_<source>_<run>.jsonl (row format of generate_variants.py; never overwritten).
"""
import argparse, json, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
HERE = os.path.dirname(os.path.abspath(__file__))
from generate_variants import STYLES, SPLITS, Fake, Teacher, clean  # noqa: E402

SHORT = "a very short note of 6 to 14 words naming only the organism, what is tested and the trait, no question mark needed"

# cue -> readings: (goal, what the question asks, needs a treatment term, levels named)
CUES = {
    "gene": [
        ("treatment_effect", "whether a mutant, knockout, edited or transgenic line differs from wild type in a trait "
                             "(testing what one gene does); you may call it 'a new gene' or name the line", True),
        ("association", "which genes or markers are linked to a trait across a diversity panel of many lines or individuals", False),
        ("qtl_mapping", "where the gene(s) controlling a trait sit, using a cross (F2, RILs, backcross) between two parents", False),
    ],
    "best": [
        ("ranking", "which of many lines, varieties, hybrids or strains is best (ranks highest) for a trait", False),
        ("treatment_effect", "which of a few applied treatments (named, not numeric) gives the best outcome", True),
        ("trend", "which rate or dose of an applied treatment (numeric levels with units) gives the best outcome", True),
        ("biomarker_classification", "which measured features best tell two groups apart", False),
    ],
    "consistent": [
        ("interaction", "whether the effect of an applied treatment is consistent (the same) across genotypes, sites or seasons", True),
        ("agreement", "whether two methods, instruments or raters give consistent values on the same samples", False),
        ("variance_components", "whether the same individuals or lines give consistent values across years or repeated "
                                "measurements (repeatability, how much is genetic)", False),
    ],
    "predict": [
        ("genomic_prediction", "predicting the trait of untested lines or animals from their markers", False),
        ("biomarker_classification", "which measured features predict the group or disease status of a sample", False),
        ("regression", "whether a measured continuous variable (not applied by the researcher) predicts the outcome", False),
    ],
    "fast": [
        ("survival", "how long until an event happens (death, wilting, germination, flowering, bolting) in treated vs control units", True),
        ("time_course", "how a measured value changes over a series of days or weeks", False),
        ("treatment_effect", "whether a treatment makes something grow or develop faster or slower, measured once at the end", True),
    ],
    "change": [
        ("interaction", "whether a genotype or second factor changes how units respond to an applied treatment", True),
        ("treatment_effect", "how an applied treatment changes the outcome (one factor)", True),
        ("time_course", "how the outcome changes over time, with no comparison between treatments", False),
    ],
    "only": [
        ("interaction", "whether a treatment works only in one genotype, sex or site and not the other", True),
        ("treatment_effect", "whether a treatment works, in a study that uses only one genotype or sex", True),
    ],
    # round 4: finding a gene (mapping; the trait is measured, it is the response) against testing one
    "find": [
        ("qtl_mapping", "how to find the gene(s) behind a trait by crossing two parents that differ in it and measuring the "
                        "trait in the progeny (the trait is measured in every individual, not applied)", False),
        ("association", "how to find the gene(s) behind a trait by randomly mating or open-pollinating a group of founder plants "
                        "or animals and measuring the trait in their offspring (the trait is measured, not applied)", False),
        ("association", "how to find which genes are behind differences in a trait among many unrelated lines, accessions or "
                        "individuals", False),
        ("treatment_effect", "whether a gene that is already known changes a trait, by comparing a knockout, edited or transgenic "
                             "line with wild type", True),
    ],
    "related": [
        ("correlation", "whether two traits measured on the same units are related", False),
        ("regression", "how an outcome changes with a measured continuous predictor, adjusting for another", False),
        ("association", "which markers are related to a trait in a panel", False),
    ],
    "smaller": [
        ("treatment_effect", "whether a trait is smaller (or lower) in transgenic, treated or mutant units than in controls", True),
        ("interaction", "whether the drop caused by a stress is smaller in one genotype than in another", True),
    ],
    "enriched": [
        ("unsupported", "which pathways or GO terms are enriched among responsive genes", False),
        ("differential_abundance", "which microbial taxa are enriched in one group of samples compared with another", False),
        ("treatment_effect", "which genes are up- or down-regulated by a treatment", True),
    ],
    # round 5. A fourth element names what the blind label must also have: "population" (a population block with
    # founders or individuals read from the question), "second_factor" (an interaction with one named factor).
    "population": [
        ("qtl_mapping", "how to map the gene(s) behind a trait in a population they will make by crossing parents; say how "
                        "many parents, the kind of cross (F2, backcross, RILs or doubled haploids), how many generations "
                        "if any, and how many progeny they will grow", False, "population"),
        ("association", "how to find the gene(s) behind a trait by randomly mating or open-pollinating a stated number of "
                        "founder plants or animals and measuring a stated number of their offspring", False, "population"),
        ("association", "how to find the gene(s) behind a trait in a stated number of existing lines, accessions or "
                        "individuals that they will genotype", False, "population"),
        ("genomic_prediction", "how to predict a trait of untested lines from markers, training on a stated number of "
                                "genotyped and phenotyped lines", False, "population"),
    ],
    "interacting": [
        ("interaction", "about the interacting effects of one named gene, treatment or genotype, without saying what it "
                        "interacts with", False, "second_factor"),
        ("interaction", "whether the effect of one named treatment differs between two named genotypes", True),
    ],
    "ancestry": [
        ("unsupported", "how populations, breeds or varieties from different countries or regions differ genetically "
                        "(their population structure or ancestry), not about any trait", False),
        ("association", "which genetic markers are linked to a trait in individuals sampled from different countries or "
                        "regions", False),
    ],
}


def write_msgs(context, cue, ask, style, name_levels):
    lv = (" Name the levels of the treatment or genotype explicitly in the question (e.g. 'wild type and knockout', "
          "'low and high nitrogen').") if name_levels else ""
    return [{"role": "system", "content": "You write the question a researcher would type into an experimental-design "
                                          "assistant. Write only the question text, nothing else."},
            {"role": "user", "content": f"Context study: {context}\n\nWrite a new question from a researcher who works with the same "
                                        f"organism (and the same assay if it fits). The question must use the word or idea '{cue}' and "
                                        f"ask {ask}. Change the design as needed so the question makes sense.{lv} Style: {style}. Do not "
                                        f"name the statistical method or the type of goal. Write only the question."}]


def keep(lb, q, goal, needs_treatment, name_levels, needs=None):
    probs = common.check(lb, q) if q else ["empty question"]
    if probs:
        return False, "; ".join(probs)
    if lb.get("analysis_goal") != goal:
        return False, f"blind goal {lb.get('analysis_goal')} != {goal}"
    if needs == "population":
        pop = lb.get("population") or {}
        if not (pop.get("founders") or pop.get("individuals")):
            return False, "no population size read from the question"
    if needs == "second_factor" and "second_factor" not in (lb.get("missing") or []):
        return False, "one-factor interaction without second_factor in missing"
    if goal in common.MAPPING_GOALS:
        if not lb.get("response"):
            return False, "mapping question without a measured trait in the blind label"
        if common.trait_as_factor(lb):
            return False, "the blind label lists the measured trait as a factor"
    if needs_treatment:
        tr = [t for t in lb.get("goal_terms") or [] if isinstance(t, dict) and t.get("role") in ("treatment", "dose", "time")]
        if not tr:
            return False, "no treatment term in the blind label"
        if name_levels:
            ql = q.lower()
            if not any(len(t.get("levels") or []) >= 2 and all(str(l).lower() in ql for l in t["levels"]) for t in tr):
                return False, "the question names levels but the blind label did not copy them"
    return True, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--role", required=True, choices=["train", "dev"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--per-cue", type=int, default=60, help="contexts per cue; one question per reading in each")
    ap.add_argument("--cues", nargs="*", default=list(CUES))
    ap.add_argument("--backend", default="vllm", choices=["vllm", "fake"])
    ap.add_argument("--model", default=os.environ.get("TEACHER", "Qwen/Qwen2.5-32B-Instruct"))
    ap.add_argument("--tp", type=int, default=1)
    ap.add_argument("--seed", type=int, default=17)
    ap.add_argument("--tag", default=None)
    ap.add_argument("--prefix", default="confusable", help="output file stem (round 4: confusable4)")
    a = ap.parse_args()
    if a.source.startswith("test"):
        sys.exit("questions are never written from test splits")
    tag = a.tag or common.run_tag()
    rng = random.Random(a.seed)
    # --source corpus: contexts from the screened paper corpus (corpus_contexts/<role>.jsonl, build_corpus_contexts.py)
    path = (os.path.join(HERE, "corpus_contexts", f"{a.role}.jsonl") if a.source == "corpus"
            else os.path.join(SPLITS, f"{a.source}.jsonl"))
    src = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    styles = STYLES + [SHORT, SHORT]
    jobs = []
    for cue in a.cues:
        for i in range(a.per_cue):
            ctx = rng.choice(src)
            for goal, ask, needs_tr, *extra in CUES[cue]:
                name_levels = needs_tr and rng.random() < 0.5
                jobs.append(dict(cue=cue, i=i, ctx=ctx, goal=goal, ask=ask, needs_tr=needs_tr, name_levels=name_levels,
                                 needs=extra[0] if extra else None,
                                 style=rng.choice(styles)))
    be = Fake() if a.backend == "fake" else Teacher(a.model, a.tp)
    qs = [clean(x) for x in be.write([write_msgs(j["ctx"]["prompt"], j["cue"], j["ask"], j["style"], j["name_levels"]) for j in jobs])]
    blind = [common.parse(x) for x in be.label(qs)]
    out = os.path.join(a.out, f"{a.prefix}_{a.role}_{a.source}_{tag}.jsonl")
    stats = {}
    with common.new_file(out) as fh:
        for n, (j, q, lb) in enumerate(zip(jobs, qs, blind)):
            ok, why = keep(lb, q, j["goal"], j["needs_tr"], j["name_levels"], j["needs"]) if isinstance(lb, dict) else (False, "no label")
            s = stats.setdefault((j["cue"], j["goal"]), [0, 0]); s[0] += 1; s[1] += ok
            pid = f"{a.role}_conf_{j['cue']}_{j['i']:04d}"
            fh.write(json.dumps({"id": f"{pid}_{j['goal']}_{n:05d}", "source_id": j["ctx"]["id"], "role": a.role, "pair_id": pid,
                                 "target_goal": j["goal"], "intent_key": f"cue_{j['cue']}", "style": j["style"],
                                 "levels_named": j["name_levels"], "question": q, "target": {"goal": j["goal"], "terms": []},
                                 "label": lb, "kept": ok, "why": why}, ensure_ascii=False) + "\n")
    print(f"{a.source} -> {out}: {len(jobs)} questions, kept {sum(v[1] for v in stats.values())}")
    for (cue, g), (n, k) in sorted(stats.items()):
        print(f"  {cue:12s} {g:26s} written {n:4d}  kept {k:4d}")


if __name__ == "__main__":
    main()
