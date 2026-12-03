# Study reading: 60-question stage-one 0.5 pilot

**Current status:** [Teacher labelling and structural-reader work are paused](STATUS.md) after the 60-question kept-label gate and 24-question structural feasibility gate both failed. The deployed goal reader and user-confirmed replicate panel continue.

**Owner decision after the pilot:** Biodes `explain_replication()` and the BioCore
replicate panel provide a user-confirmed unit and replicate count. The full
structural reader and Biodes unit resolver in the reassessment are deferred.
A [test-only structural extraction feasibility run](unit_structure_feasibility/README.md)
is prepared on 24 fresh development questions. Its GPU job is **not approved or
submitted**. It changes no live behavior or frozen reading contract.

**Current result:** Pilot `2243813` kept 50/60 final answers after validation,
but the delegated AI review accepted only 11/15 sampled meanings, below the
predeclared 12/15 gate. Bulk labelling and student training are stopped. See
the [unit-structure reassessment](UNIT_STRUCTURE_REASSESSMENT.md) for the
proposal and its fresh-development test plan. No new GPU run is authorized.

**Pilot record:** [60-question pilot](pilot_stage1_v015/README.md) used the frozen stage-one 0.5 contract and one-retry protocol on 40 `dev` and 20 `dev2` questions. Its review and outputs remain unchanged.

**Prior stage-one 0.5:** [contract and fresh-run preparation](stage1_v015/README.md) added fixed feedback guidance and numeric ranges. Its schema, prompt and validator are unchanged for the pilot.

**Prior stage-one 0.4:** [stage-one 0.4](stage1_v014/README.md) added a hard experimental-inside-observation unit check. The [saved-run audit](stage1_v014/AUDIT_2229171_2229724.json) counted affected prior attempts without changing their scores.

**Prior stage-one 0.3:** [feedback protocol and saved selection](stage1_v013/README.md).
The first pass and one feedback attempt were reported separately; the fresh
run missed its meaning bar.

**Prior stage-one 0.2:** [commands and saved contract](stage1_v012/README.md).
Job 2228196 missed its 4/6 hard-error-free bar (2/6); its outputs are frozen.

**Historical prep4:** [prep4 commands and files](pilot_prep4/README.md).
The [0.1.4 contract and offline tools](v014/README.md) provide exact
lexical/numeric evidence resolution, reviewable ambiguous matches, strict
relationships and full-error preflight. Older contracts, validators and run
outputs are unchanged. This candidate has no teacher/decoder run or deployment.

The [prep4 stop rule](PILOT_PLAN.md) is recorded before running: six fresh dev
questions, at least 4/6 canonical passes AND 4/6 human semantic acceptances. If
either threshold is missed, stop prompt tuning and compare the three substantive
alternatives. Prep4 job 2193493 missed the 4/6 canonical bar (0/6). Prompt tuning stops.
The [reduced first-stage preparation](stage1/README.md) implements the
approved contract and pins the next six dev questions; the 60-question pilot remains blocked. The [committed audit](audits/README.md) preserves prep2/prep3's
original failed results without repairs or re-scoring.

Historical prep3 instructions are in [pilot_prep3/README.md](pilot_prep3/README.md).

The following describes the preserved prep2 implementation:

Use [pilot_v013/prepare.slurm](pilot_v013/prepare.slurm) for the current dry run;
[pilot_v013/README.md](pilot_v013/README.md) has the exact commands. Version 0.1.3
fixes decoder path matching and witness ordering and adds an explicit XGrammar
projection. The current **xgrammar-r2** decoder narrows only generated missing-field
paths to the documented ASCII character set; canonical 0.1.3 and r1 are unchanged.
Have the reviewer rerun the local decoder check before a GPU job. Duplicate
alternatives remain a canonical validation error; only
that check is deferred until after generation. Historical 0.1.2 files and the
original `pilot/` scripts are preserved.

A compact model-facing format expands deterministically into a full canonical
reading, which is checked by the validator. The accepted study semantics
are preserved. Version 0.1.2 rejects explicit numbers without numeric evidence
and adds comma-grouped thousands with arithmetic provenance. Version 0.1.1
schemas, rules, conventions, examples and token reports remain unchanged, and
historical 0.1.0/0.1.1 validation is retained. These are isolated contract tools: no existing
Biodes behavior, intent model, app, or simulator is changed.

The two preparation dry runs generated eight teacher answers, all rejected;
no bulk labelling or training has run. Following acceptance of 0.1.2,
the owner authorized preparation scripts for token measurement and a two-dev-question
decoder dry run; see [pilot/README.md](pilot/README.md). The 60-question pilot has
not started. The owner’s separately held fresh human test has not been
accessed. The original eight and four new worked examples are public development
fixtures, not an independent model test.

| File | Purpose |
|---|---|
| `schemas/study_reading{,.compact}.v0.1.3.schema.json` | Current canonical contracts, retaining strict unions and alternative uniqueness |
| `schemas/study_reading.decoder.v0.1.3.xgrammar-r2.schema.json`, `DECODER.v0.1.3.xgrammar-r2.json` | Current decoder projection, hashes and explicit path narrowing; frozen r1 retained |
| `ANNOTATION.v0.1.3.md`, `CONTRACT.v0.1.3.json` | Current frozen conventions and hashes |
| `pilot_v013/`, `tests/test_v013.py`, `tests/test_decoder_r2.py` | Current run path and tests for projection, ordering, compatibility and mandatory rejection |
| `schemas/study_reading.compact.v0.1.2.schema.json` | Retained 0.1.2 sparse model output |
| `schemas/study_reading.v0.1.2.schema.json` | Full canonical record with rule-version-2 normalization provenance |
| `schemas/*v0.1.1.schema.json` | Retained original compact/full schemas, unchanged |
| `schemas/study_reading.v0.1.0.schema.json` | Retained original schema, unchanged |
| `codec.py` | Compact/full conversion; restores unknowns, resolves quotes, normalizes numbers, then validates |
| `normalization.py`, `number_rules.v1.json` | Arithmetic on cited expressions; number words, dozen multiples, typed probability conversions |
| `normalization_v2.py`, `number_rules.v2.json` | Current arithmetic, adding checked thousands grouping and numeric-evidence presence checks |
| `validate.py` | Full-record evidence, structural and consistency checks; independently verifies the version's normalization ledger |
| `ANNOTATION.v0.1.2.md` | New explicit-number requirement, thousands grammar, provenance and version selection |
| `ANNOTATION.v0.1.1.md` | Frozen compact/evidence/arithmetic conventions, overriding the relevant old restrictions |
| `ANNOTATION.md` | Historical 0.1.0 conventions retained unchanged |
| `STUDYSPEC_MAPPING.md` | Existing destinations and integration gaps; no StudySpec compiler is implemented |
| `CONTRACT.v0.1.1.json` | Hashes of frozen schemas, numeric grammar and conventions |
| `CONTRACT.v0.1.2.json` | Hashes of the new frozen contract, inheriting 0.1.1 conventions |
| `examples/*.json`, `examples/README.md` | Original eight full 0.1.0 worked examples, unchanged |
| `examples/compact/*.json` | Equivalent minified 0.1.1 model outputs; source text stays with the caller |
| `examples/v0.1.2/` | Four source/compact/full example triplets: power percentages, dozen, thousands and an implied number; README explains each |
| `tests/test_reading.py` | Original 50 contract tests |
| `tests/test_compact.py` | Round trips, ambiguity, arithmetic, provenance tampering and freeze checks |
| `tests/test_v012.py` | New evidence regressions, grouped-number boundaries/provenance, stored examples, version compatibility and CLI checks |
| `measure_tokens.py` | Offline exact token measurement using an explicitly supplied tokenizer; exclusive output creation |
| `TOKEN_COUNTS.md`, `reports/` | Measured counts, pinned tokenizer provenance, and version/run-labelled JSON/CSV source data |
| `PROMPT_PROPOSAL.txt`, `PROMPT_PROPOSAL.v0.1.2.txt` | Historical and current short instruction proposals; neither installed in any model or app |
| `PILOT_PLAN.md` | Two-question decoder gate, 60-question pilot, review workload/assignments, token gates and paired serving-mode evaluation; plan only |
| `pilot/` | Authorized steps 1 and 2: offline token measurement, schema enforcement probes, conditional two-question dry run, one SLURM script, selected dev questions and exact run/return instructions |
| `tests/test_pilot_preparation.py` | Gate failures, probe expectations, framing, overwrite protection and pending human review; no model calls |
| `requirements.txt`, `requirements-token-counts.txt` | Validator dependency; optional separate tokenizer-measurement dependency |
| `.gitignore` | Local environment/cache exclusions |

## Run locally

Python 3.10 or newer; from the repository root:

```sh
python3 -m venv reading/.venv
reading/.venv/bin/python -m pip install -r reading/requirements.txt
reading/.venv/bin/python -m unittest discover -s reading/tests -v
reading/.venv/bin/python reading/validate.py reading/examples/nitrogen_rate.json
reading/.venv/bin/python reading/codec.py compact reading/examples/nitrogen_rate.json
reading/.venv/bin/python reading/codec.py expand reading/examples/compact/nitrogen_rate.json --source reading/examples/nitrogen_rate.json
reading/.venv/bin/python reading/codec.py compact reading/examples/nitrogen_rate.json --version 0.1.2
reading/.venv/bin/python reading/codec.py compact reading/examples/nitrogen_rate.json --version 0.1.3
reading/.venv/bin/python reading/codec.py expand reading/examples/v0.1.2/thousands_lines_cells.compact.json --source reading/examples/v0.1.2/thousands_lines_cells.source.json
```

`--source` accepts either `{id,text}` or an original full example containing that
source object. Expansion never asks the model to echo the input. All operations
are offline once dependencies are installed. Tools accept explicit paths; no
training/test split discovery is performed.

Expansion reads the document's version. Compaction preserves 0.1.1, 0.1.2 or 0.1.3;
0.1.0 inputs still default to 0.1.1 for compatibility. An explicit upgrade to
0.1.2 runs the stricter validation before returning output. No saved records
are migrated automatically.

Conversion and validation print JSON to stdout and do not write files. If saving
an expanded record, use exclusive creation or shell `noclobber`, and a filename
containing version and job ID (or a unique local run ID). Token measurement writes
its own version/run-labelled files with exclusive creation; it refuses reuse.

## Validation is not scientific approval

`validate.py` exits 0 for a structurally valid record, 2 for invalid input.
`--strict` also exits 2 for review flags. A valid incomplete reading is still
incomplete. Read `errors`, `review`, `missing_fields`, and `evidence_spans`.
The focused `study.missing` list is the annotator’s clarification list, not a
mechanism to fill defaults.

Checks cover exact quotes/occurrences; closed schema/types; references and IDs;
unit/stage cycles; levels/counts; count denominators; basic goal terms; population
count consistency; probability ranges; and arithmetic provenance. A plausible
but wrong biological interpretation may pass structural checks. The test suite
explicitly documents that limit.

The compactor/expander uses structural rules only. The arithmetic vocabulary is
numerical, not domain vocabulary. Fractions, unsupported compound numbers and
filial notation remain reviewable; percentages become proportions only in the
specified fields. The 0.1.0 validator retains its original numeric-review behavior.
Under 0.1.2, an explicit number supported only by “randomized plots” is an error.
A genuinely implied count such as two from “a pair of plots” needs `s:"implied"`
and human review. Unsupported numeric notation remains reviewable, and a numeric
contradiction is an error even when marked implied.

## Measured result and next decision

The retained **0.1.1** measurement across the original eight fixtures gives
compact outputs of **145–509 tokens**, versus
**621–1,318 tokens** for expanded 0.1.1 records. The aggregate output is **66.5%
smaller**, measured using the served r3 model’s pinned tokenizer and minified JSON
on both sides. The proposed instruction text is **434 tokens**. See the full
per-example table and measurement limitations in `TOKEN_COUNTS.md`. These are
historical measurements. The authorized preparation script measures all twelve
fixtures and actual chat framing; see `pilot/README.md` for cluster instructions
and the new version/run-labelled reports for local smoke-test measurements.

The next proposed step is the development-only labelling pilot in `PILOT_PLAN.md`.
The current formats are frozen at 0.1.3 with arithmetic rule version 2; changing their semantics
requires a new version. Preparation steps 1 and 2 have scripts; the full pilot,
training, serving-budget changes and deployment remain plans. No claim of 1.5B model accuracy or serving latency follows from these
fixture sizes or software tests.
