# Reduced study reading: stage-one design proposal

Status: proposal after prep4 job 2193493. No model training, new GPU run, StudySpec compiler, app change or pilot authorization. The owner still holds the fresh human test separately. Do not use prep2–prep4 dev answers as labels or prompt examples.

> **Approved refinements (stage-one 0.1):** The implemented preparation is in
> [stage1/README.md](stage1/README.md). Exact evidence is required for copied
> names, levels, count amounts and requests. Quotes for roles, completeness,
> relationship targets, count what/per and missing questions are optional; an
> omitted quote is explicitly `interpreted` and flagged for review. Link targets
> must reuse the declared name string exactly. Each unlinked name gets its own
> diagnostic with suggested nearby declared names, never an automatic repair.
> Genuine competing meanings produce an unresolved ambiguity question at
> this stage; complete alternative StudySpecs require a later stage or review.
> The earlier illustrative shape below is a design sketch; the versioned schema
> and validated synthetic examples in stage1/ are authoritative.

## Why change the contract

Prep4 generated six schema-valid answers, but zero canonically passed. Its minified output size passed (largest and nearest-rank p95 519 r3 tokens). The saved validation reports contain 21 hard errors: seven invalid/wrong-kind references, four duplicate IDs, five invalid/filled `missing` pointers and five absent quotes. This is a diagnostic census, not a counterfactual score: removing model-supplied IDs may eliminate those specific ID-writing opportunities, but it cannot prove the extracted relationships or meaning are correct. The review template has no submitted human decisions. The 4/6 canonical bar was missed, so stop prompt tuning under the predeclared rule.

## Proposed stage-one model output

Version this as a new contract, separate from frozen reading 0.1.4. The model writes **no IDs, JSON pointers, StudySpec field names or references to generated objects**. It writes names, exact source quotes, typed relationship phrases and quantities. Unknown fields are omitted. Keep exact evidence and the numeric boundary policy from 0.1.4. Genuine competing meanings remain alternatives; missing information is a question, not an alternative.

Source: “Human cells within individual wells; wells receive vehicle or drug. Measure cell viability; 3 wells per condition. How many wells per condition?”

```json
{
  "v": "stage1.0.1",
  "request": {"name": "sample size", "e": "How many wells per condition?"},
  "organisms": [{"name": "human", "e": "Human cells"}],
  "factors": [{
    "name": "treatment", "e": "vehicle or drug",
    "role": "applied", "role_e": "wells receive vehicle or drug",
    "levels": [{"name": "vehicle", "e": "vehicle"}, {"name": "drug", "e": "drug"}],
    "levels_complete": true, "levels_complete_e": "vehicle or drug",
    "assigned_to": {"name": "wells", "e": "wells receive vehicle or drug"}
  }],
  "units": [
    {"name": "wells", "e": "individual wells", "role": "experimental",
     "role_e": "wells receive vehicle or drug"},
    {"name": "cells", "e": "Human cells", "role": "observation",
     "inside": {"name": "wells", "e": "cells within individual wells"}}
  ],
  "responses": [{"name": "cell viability", "e": "cell viability"}],
  "counts": [{"amount": 3, "e": "3 wells per condition", "what": "wells",
              "what_e": "3 wells", "per": "condition", "per_e": "3 wells per condition"}],
  "missing": []
}
```

This is an illustrative shape, **not a teaching example or a validated label**. Before freezing it, make every factual field's evidence convention explicit. An unanswered question can be recorded from the user's request without fabricating a quote for its answer. Use `implied` only for supported interpretation. Counts require an exact numeric expression or the existing number-word normalization. No model-supplied slug, implicit ID, index, pointer, formula or dictionary lookup is accepted. Units have experimental/observation/sampling roles; factor roles remain applied/measured/blocking/grouping. Responses stay separate from factors.

The model may name a relationship target in ordinary words (`assigned_to.name`, `inside.name`, or a grouping `observed_on.name`), but it does not invent a machine ID. This is still a semantic assertion, so human review remains required.

## Deterministic expansion and checks

1. Validate the new small JSON schema and exact evidence spans against the source. A missing quote is a hard error; multiple eligible occurrences remain unresolved for review. Do not repair plurals, spelling or case.
2. Assign stable typed IDs in source order (`factor_1`, `unit_1`, `response_1`, `count_1`). Never use the same namespace for two kinds. IDs are compiler output, not model output.
3. Resolve `assigned_to` and `inside` against **unit names only**; resolve `observed_on` against the declared type. First require an exact normalized name match (Unicode normalization and whitespace normalization only, recorded as derived operations), and require the target's own evidence to be an exact source quote. If a name has zero or multiple same-kind candidates, retain the literal relationship and report `unlinkable` or `ambiguous_link`. Never choose the first or use a synonym/stemming list. A quoted source span can disambiguate only when it uniquely identifies the declared target under a separately specified overlap rule.
4. Link count `what`/`per` only when the denominator's entity kind is explicit and unique. A phrase such as `per treatment` with two applied factors remains unresolved. Do not turn total animals into replicates or infer per-factor scope. Retain the literal denominator and ask.
5. Detect duplicate **entity meaning** (same kind/name with conflicting declarations), unit cycles, role conflicts, invalid level completeness, unsupported counts and unanswered clarifications. Never silently merge two units that merely share a name.
6. Produce a canonical expanded record with source spans, derived IDs, successful typed links, unresolved literal links and diagnostics. No reading with unresolved required links or evidence can become a StudySpec or training label. `valid` remains mechanical only; semantic review of every value is separate.

This moves ID bookkeeping to code, not scientific interpretation. Exact matching is deliberately conservative; its unresolved rate must be reported along with canonical accuracy.

## Mapping to existing StudySpec contract

The current [field mapping](STUDYSPEC_MAPPING.md) remains the destination guide; it is not an implemented compiler. Stage one is a **partial** StudySpec candidate only:

| Stage-one field | Existing reading / StudySpec destination | Gate |
|---|---|---|
| request | `study.request` -> `goal`, and sample-size request -> `power.solve_for` | Translate request category deliberately; preserve original wording |
| organisms | `study.organisms` -> `organism` / `organisms` | Choose primary only when stated or reviewed |
| factors, roles, levels, completeness | `study.factors` -> `factors`, `blocking_factors`, covariates/grouping | Complete level lists only; role-specific mapping, no copied role ID |
| assigned_to / observed_on | `factor.applied_to` / `observed_on` -> allocation/observation metadata | Required links resolve to a declared unit; current StudySpec may need an extension |
| units, inside | `study.units`, parent -> `experimental_unit`, `measurement_unit`, nesting metadata | Flatten only when unique and scientifically sound; preserve hierarchy |
| responses | `study.responses` -> `primary_outcome`, `secondary_outcomes` | Primary cannot be chosen by list order without policy/review |
| counts and literal denominator | `study.counts` -> `design.reps`, `subsamples_per_unit`, location/block counts only when scope is known | Do not turn total counts into reps or average unequal counts |
| missing questions | Clarification list, not JSON pointer or default | No automatic StudySpec field fill |

A later reading stage must cover **setting, study type, assays, sampling times and stages, mating/population schemes, analysis goal/terms, power inputs, constraints and unsupported capabilities**. It must use the same source and preserve stage-one provenance. The first-stage output must not trigger layout, power, simulation or app delivery until required later-stage fields are resolved and the joined StudySpec passes its full checks. In particular, no unspecified inbreeding becomes an F1/selfing route.

## Size and evaluation proposal

The illustrative JSON above is **224 r3 output tokens** when minified with the pinned r3 tokenizer. Planning estimate for typical one-to-three sentence questions: roughly **180–350 r3 output tokens**, with complicated units/counts potentially exceeding 500. The range is a hypothesis, not a measured distribution. Measure all reannotated existing synthetic examples plus chat framing with the pinned r3 tokenizer before any GPU job; retain the 700 output ceiling and report raw and minified counts. Stage two adds tokens and review time, so report whole-study cost separately.

Reannotate existing *synthetic* reading examples under this new schema and review them; exclude all prep2, prep3 and prep4 dev prompts and raw answers from prompt examples and training. Select six **new** dev questions from distinct papers, with hashes and a selection rule fixed before generation. Exclude every previously used ID/paper and structural near-twins of teaching examples. One pass each, no repair, no retry or replacement. Keep the predeclared **4/6 canonical AND 4/6 human semantic** bar, with all six reviewed and the intersection reported; also report ID-link resolution and omissions of later-stage information. A canonical stage-one pass does not certify the whole study. If the reduced reader misses the meaning bar, investigate a larger free/open teacher that fits the one 96 GB GPU; do not resume prompt tuning. The 60-question pilot remains blocked.
