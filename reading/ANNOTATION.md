# Annotation conventions for study reading 0.1.0

Read only `source.text`. Do not use a paper, species knowledge, a default, another
question, or a presumed simulator requirement to fill an unstated fact. This is
a proposal for future annotation; the worked examples are hand-authored fixtures.

## Facts and evidence

Every substantive field uses `{value, status, evidence}`. IDs, array ordering,
clarification questions and reading labels are structural metadata. Labels and
questions must not add executable facts.

```json
{
  "value": 5,
  "status": "explicit",
  "evidence": [{"quote": "5 generations", "occurrence": 1}]
}
```

- `explicit`: the text states the fact, including an unambiguous category
  normalization such as “single seed descent” to `single_seed_descent`.
- `implied`: an interpretation supported by the text but not explicitly stated.
  Always requires review; it is not an accepted default.
- `not_stated`: `value: null`, `evidence: []`. Unknown is different from false,
  zero, or an empty string. Do not use `implied` to guess a missing quantity.

Evidence is copied exactly, including case, punctuation and Unicode characters.
Each fragment is separate. `occurrence` is 1-based among overlapping exact matches
in the original text, resolving duplicate phrases unambiguously. The validator
computes zero-based, end-exclusive **Unicode character** offsets (not byte or
JavaScript UTF-16 offsets). No lowercasing or whitespace normalization is applied.

Evidence for a relationship must cover the relationship, not just its entities:
“4 plots per rate” supports a count and its denominator. A numeral somewhere else
in the text does not support that count. Evidence existence cannot establish
semantic entailment; human annotation/review and future evaluation must check it.

Copy named factor levels literally; discontiguous fragments can be joined with a
single space, with each fragment cited. “low and high phosphorus” may give “low
phosphorus” with fragments “low”, “phosphorus”. Do not invent “control”, “wild type”,
reference order, or numbered placeholders when they are unstated. Preserve source
order; it does not automatically assert the statistical reference level.

An empty entity list means no entities were extracted, not confirmed absence.
Use `missing` for consequential unknowns. A known factor with an unstated level
count has `n_levels: not_stated`; “three genotypes” has a count but no named levels.
`levels_complete` says whether the supplied names exhaust the stated set. Do not
put null entries in `levels`.

The validator verifies decimal/scientific numeric literals inside cited spans.
`three` -> 3, `F5` -> filial generation 5, comma-separated numbers and conversions
are valid annotation proposals but require numeric review. `80%` must not be
silently accepted as a probability of 80 or 0.8: normalized conversions are not
automatically validated yet. Leave a normalized field unknown and ask, or record
the conversion as an unsupported request until that contract is agreed. Likewise
do not derive `n_levels=2` from two names in extraction: the future compiler can
count names and record the result as derived. No numeric word dictionary is used.

## Entities and relationships

IDs are unique within one reading across all entity kinds. They identify records,
not semantic names. Goal terms reference factor IDs. Unit references, stages and
counts are likewise typed; do not rematch them through vocabulary.

- `applied` factor: deliberately varied treatment. `applied_to` identifies its
  allocation unit. If that unit is unknown, leave the reference unknown.
- `measured` factor: observed predictor or sampling occasion, not the response.
- `blocking` factor: blocking or nuisance grouping in the design.
- `grouping` factor: categories such as genotype compared across subjects without
  asserting that category membership was randomized.
- `observed_on` identifies the units carrying a measured/grouping/blocking factor.
  `within_unit` distinguishes repetition on the same units from independent
  samples; destructive sampling must not be assumed either way.

Goal roles (`treatment`, `modifier`, `time`, `dose`, `group`, `covariate`,
`adjustment`, `marker`) are separate from study roles. A grouping factor can be
tested. An adjustment factor is not thereby a tested treatment.

Unit `parent` means **containment/nesting**, never a genetic parent. Mating
partners are units with role `parent`, linked as stage `participants`. A female
mouse and its male mate are not nested units. A cage's existence does not prove
it is the experimental unit; treatment allocation and dependence must be known.

Responses have their own records and measurement-unit/stage links. Do not turn a
word inside an outcome into a factor: nitrogen efficiency is a response. Nitrogen
rate is a factor only when the text supports a varied or measured rate. Do not
assert a primary response simply because one response was extracted.

Counts identify kind, amount, unit, stage and scope. `per` references the scope's
denominators: factors for `per_group`/`per_combination`, units for `per_unit`, stages
for `per_stage`. `total` has no denominator. `at_levels` restricts a count to named
levels, allowing unequal group sizes without replacing them by an average. For
example, 8 controls and 6 treated units are two group-specific total records,
each with its own level restriction. A repeated measurement count is not an
independent replicate count. The validator cannot detect a semantically incorrect
scope when both alternatives are structurally possible.

## Breeding and time

Keep population construction separate from treatment and sampling factors.
`stages[].after` records order and `responses[].stage` records measurement timing.
Five breeding cycles do not create five observed time points.

“Inbreeding” alone is `inbreeding_unspecified`, not guaranteed selfing. Selfing
does not imply SSD, two named founders, an F1 starting population, or a count of
lines. Record these separately. `parents` contains only explicitly named founder
labels; an empty list with `n_founders` known is legitimate.

`generations` has an accompanying `generation_basis`: cycles versus filial label.
`self_generations` and `backcross_generations` are operation counts; a filial
label belongs in `filial_generation`. F5 is not five selfing cycles. A conversion
to cycles requires a known starting stage and a documented deterministic
derivation in a future compiler, never a silently modified extraction label.

Simitall currently maps `selfing` to an RIL scheme after an F1. The original
sorghum example does not establish that starting material. Preserve the gap and
ask; do not manufacture a cross merely to activate the simulator.

## Alternatives, missing fields and unsupported requests

Use one reading when the facts are clear but incomplete. Missing information does
not by itself justify inventing two alternatives. Use two complete readings only
for a real ambiguity. Include common facts in both, a grounded `ambiguities`
record naming both reading IDs, and a focused clarification question. No reading
is automatically selected in this contract. An alternative may remain incomplete.

`missing[].path` is a JSON Pointer relative to that reading's `study`, pointing
to an unknown fact, empty entity list, or null population. Questions cannot fill
those values. `unsupported` retains exact evidence for requests that the schema
or suite cannot represent; these cause review, not substitution.

Scope limits for 0.1.0: at most two readings and one population block; detailed
pedigree graphs, multiple linked population schemes, full survival/censoring
protocols and specialized assay parameters are not yet typed. Retain such requests
under `unsupported` and extend the versioned contract before claiming coverage.
An absent unsupported record is not proof that a workflow is supported.

## Annotation and test boundaries

Future labels should retain source-study and question-family lineage outside this
record. A paper and its variants stay in one split. Train only on permitted train
material; dev/dev2 guide development. Protected test material must not enter the
teacher or generation pipeline. The locked split stays unopened. Existing seen
hand-written benchmarks are development data. The owner/labmate's fresh human
test is held separately and is not part of this folder.

Defaults, model formulas, layouts, power results, fabricated line IDs and simulation
parameters never belong in this extraction output. A future compiler must retain
the raw reading, chosen interpretation and user-fix provenance, then distinguish
derived values and explicitly accepted defaults in the StudySpec.
