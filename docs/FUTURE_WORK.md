# Future work

Open items, newest first. Remove an item when it is done.

## Corpus

- **Observational studies are screened out.** The relevance screen keeps designed experiments, so the second
  batch kept few observational papers: retrospective cohort 1 of 79, matched cohort 11 of 138, cross-sectional
  21 of 130, interrupted time series 14 of 130, case-control 93 of 266 (clinical trials passed: crossover 344,
  factorial 325, stepped wedge 167). To use observational designs, screen them with a prompt that accepts a
  planned observational study (stated sampling, groups and follow-up), together with intent round 6.

Cards, answers and the advisor are tracked in BioCore `docs/FUTURE_WORK.md`.

## Intent model

- Review round 5 (1.5B and 7B r5) against r4; replace r4 in the Space only if r5 is better.
- Round 6: observational and human study settings (cohorts, case-control, clinical trials).
