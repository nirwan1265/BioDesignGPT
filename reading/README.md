# Study reading: frozen contract 0.1.1

A compact model-facing format expands deterministically into a full canonical
reading, which is checked by the validator. The accepted 0.1.0 study semantics
are preserved. Version 0.1.1 adds an arithmetic-normalization ledger and retains
0.1.0 schema/validation support. These are isolated contract tools: no existing
Biodes behavior, intent model, app, or simulator is changed.

No questions have been labelled, no model inference has run, and no SLURM jobs
have been written. The owner’s separately held fresh human test has not been
accessed. The eight worked examples are public development fixtures, not an
independent model test.

| File | Purpose |
|---|---|
| `schemas/study_reading.compact.v0.1.1.schema.json` | Sparse model output; short fact keys, plain quotes, no unknown-field scaffolding |
| `schemas/study_reading.v0.1.1.schema.json` | Full canonical record with normalization provenance |
| `schemas/study_reading.v0.1.0.schema.json` | Retained original schema, unchanged |
| `codec.py` | Compact/full conversion; restores unknowns, resolves quotes, normalizes numbers, then validates |
| `normalization.py`, `number_rules.v1.json` | Arithmetic on cited expressions; number words, dozen multiples, typed probability conversions |
| `validate.py` | Full-record evidence, structural and consistency checks; independently verifies the 0.1.1 normalization ledger |
| `ANNOTATION.v0.1.1.md` | Frozen compact/evidence/arithmetic conventions, overriding the relevant old restrictions |
| `ANNOTATION.md` | Historical 0.1.0 conventions retained unchanged |
| `STUDYSPEC_MAPPING.md` | Existing destinations and integration gaps; no StudySpec compiler is implemented |
| `CONTRACT.v0.1.1.json` | Hashes of frozen schemas, numeric grammar and conventions |
| `examples/*.json`, `examples/README.md` | Original eight full 0.1.0 worked examples, unchanged |
| `examples/compact/*.json` | Equivalent minified 0.1.1 model outputs; source text stays with the caller |
| `tests/test_reading.py` | Original 50 contract tests |
| `tests/test_compact.py` | Round trips, ambiguity, arithmetic, provenance tampering and freeze checks |
| `measure_tokens.py` | Offline exact token measurement using an explicitly supplied tokenizer; exclusive output creation |
| `TOKEN_COUNTS.md`, `reports/` | Measured counts, pinned tokenizer provenance, and version/run-labelled JSON/CSV source data |
| `PROMPT_PROPOSAL.txt` | Short instruction proposal for the pilot; not installed in any model or app |
| `PILOT_PLAN.md` | Plan for 60 dev/dev2 questions, two teacher passes, human review and token gates; no execution |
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
```

`--source` accepts either `{id,text}` or an original full example containing that
source object. Expansion never asks the model to echo the input. All operations
are offline once dependencies are installed. Tools accept explicit paths; no
training/test split discovery is performed.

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

## Measured result and next decision

Across the eight fixtures, compact outputs are **145–509 tokens**, versus
**621–1,318 tokens** for expanded 0.1.1 records. The aggregate output is **66.5%
smaller**, measured using the served r3 model’s pinned tokenizer and minified JSON
on both sides. The proposed instruction text is **434 tokens**. See the full
per-example table and measurement limitations in `TOKEN_COUNTS.md`.

The next proposed step is the development-only labelling pilot in `PILOT_PLAN.md`.
The formats and arithmetic rules are frozen at 0.1.1; changing their semantics
requires a new version. The pilot, training, serving-budget changes and deployment
remain plans. No claim of 1.5B model accuracy or serving latency follows from these
fixture sizes or software tests.
