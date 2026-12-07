# Future work

Open items, newest first. Remove an item when it is done.

## Corpus

- **Retry 11 searches that Europe PMC refused (2026-12-06).** Its search service returned
  `500 Internal Server Error` all afternoon (their server). Not downloaded yet: maternal_infant_dyad,
  fetal_growth, nicu_randomized, preterm_infant_cohort, oncology_phase_ii, oncology_phase_iii,
  tumor_organoid_drug, vaccine_trial, surgical_comparison, adaptive_trial, behavioral_rct. Re-run the
  missing-targets command (login node, tmux); finished searches skip in seconds:
  ```bash
  BASE=/gpfs_common/share01/maize/ntanduk; S=$BASE/design/evidence_search_v2; R=$(which Rscript)
  cd data-raw/evidence
  cat $BASE/missing_targets.txt | xargs -P 4 -I{} sh -c "$R search_papers.R --target {} --out $S --have $BASE/design/evidence --have-list $BASE/have_corpus_v1.txt >> $S/_logs/{}.log 2>&1"
  ```
  Papers from these join the second batch (`corpus_v2b`, excluding have_corpus_v1 and have_corpus_v2).

- **Observational studies are screened out.** The relevance screen keeps designed experiments, so the second
  batch kept few observational papers: retrospective cohort 1 of 79, matched cohort 11 of 138, cross-sectional
  21 of 130, interrupted time series 14 of 130, case-control 93 of 266 (clinical trials passed: crossover 344,
  factorial 325, stepped wedge 167). To use observational designs, screen them with a prompt that accepts a
  planned observational study (stated sampling, groups and follow-up), together with intent round 6.

## Cards and answers

- **Answers v4.** The main topic must show in the title, abstract, topic or result, not a methods step
  ("liquid nitrogen" is not nitrogen); one short plan per route (approach group) instead of one mixed plan;
  every plan step carries a concrete value from its cited study; questions asking for a number get a direct
  line of the numbers the studies report, with quotes.
- **Organism names and nearest relative.** Normalise names with NCBI taxonomy ("Oryza sativa L." =
  "Oryza sativa"); when no card matches the question's organism, fall back to the nearest relative with
  cards (e.g. poplar -> other Salicaceae).
- **Gene IDs and GO terms.** Look up card genes in Ensembl Plants / Gramene / UniProt; keep unmatched names
  as "not matched"; group genes by GO terms the same way traits.py groups outcomes.

## Suite

- **Simitall schemes missing for cards:** testcross / line x tester / diallel, and recurrent selection
  (techniques.tsv has no Simitall link for them).

## Intent model

- Review round 5 (1.5B and 7B r5) against r4; replace r4 in the Space only if r5 is better.
- Round 6: observational and human study settings (cohorts, case-control, clinical trials).
