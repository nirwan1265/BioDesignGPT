# Study reading: proposal 0.1.0

This folder proposes the structured reading that could replace word-rule
extraction in Biodes. It contains a contract, validator and hand-authored software
fixtures only. Nothing here is called by `studyforge_ask()`, the intent model,
Simitall, Bioana or BioCore. There is no model, training-data labelling, SLURM
job, StudySpec compiler or deployment change in this work.

The owner is preparing a separate fresh human test set. This folder does not
load it, discover split files, or use it. The examples here are visible development
fixtures authored for this contract; they are not independent model evaluation.

| File | Purpose |
|---|---|
| `schemas/study_reading.v0.1.0.schema.json` | JSON Schema draft 2020-12; closed objects, typed facts and references, one or two complete readings |
| `ANNOTATION.md` | Evidence, roles, count scope, unknowns, normalization and ambiguity conventions |
| `STUDYSPEC_MAPPING.md` | Proposed field-to-StudySpec translation, with existing targets and gaps distinguished; no translation runs yet |
| `examples/*.json` | Eight hand-authored worked readings, including the requested sorghum, mouse and nitrogen cases |
| `examples/README.md` | What each reading means and what must remain unknown |
| `validate.py` | Shape, evidence and internal-consistency checks; explicit input paths, JSON reports to stdout |
| `tests/test_reading.py` | Fixture expectations, deliberate invalid mutations and CLI checks |
| `requirements.txt` | Python JSON Schema validator dependency; no model libraries |
| `.gitignore` | Local virtual environment and Python cache exclusions |

## Run locally

Use Python 3.10 or newer. From the repository root:

```sh
python3 -m venv reading/.venv
reading/.venv/bin/python -m pip install -r reading/requirements.txt
reading/.venv/bin/python -m unittest discover -s reading/tests -v
reading/.venv/bin/python reading/validate.py reading/examples/nitrogen_rate.json
```

Installing dependencies needs access to a package index (or pre-downloaded
wheels). Validation and tests themselves are offline. The schema uses only local
references. No credentials or model downloads are involved.

The validator takes one or more explicit JSON paths. It never searches for
datasets. Reports go to stdout; it does not create or overwrite output files.
If saving a report, use a new name containing the schema version and job ID
(or a unique local run ID), and shell `noclobber`/exclusive creation.

Exit status is 0 for structurally valid documents, 2 for invalid input. With
`--strict`, review flags also give exit 2. A normal exit 0 does **not** mean that
the study is complete, scientifically correct, supported by a simulator, or ready
to execute. Read `review`, `missing_fields` and the annotation conventions.

The report contains:

- `valid`: schema, exact-evidence and implemented consistency checks passed;
- `errors`: stable error codes with JSON Pointer paths;
- `review_required`, `review`: implied readings, ambiguity, unresolved breeding
  semantics, unsupported requests and unverified numeric normalization;
- `missing_fields`: every explicitly unknown fact (not a claim that each one is
  required for every study);
- `evidence_spans`: resolved zero-based, end-exclusive Unicode character offsets.

`missing` inside a study is the annotator's focused clarification list. The
validator checks that these pointers refer to empty/unknown fields. It does not
decide which missing values a design needs.

## What this validation can establish

Checks cover exact quotes and occurrence selection; closed schema/types; unique
entity IDs and reference kinds; unit/stage cycles; named levels and level counts;
count denominators and named group levels; basic goal-term requirements; founder
and line-count consistency; and probability ranges. Numeric verification checks
only standalone numeric literals in the **cited evidence**, not a matching number
elsewhere in the question.

There are deliberately no biological word lists, phrase classifiers or question
extractors. Schema enums are allowed output categories, not lists of words to
search in the prompt. A well-formed but semantically wrong role can pass. Worded
numbers and conversions need review in this first version. Tests document these
boundaries instead of counting them as successful language understanding.

## Review before the next phase

1. Agree on applied/measured/grouping roles, independent units, and the treatment
   of inbreeding with unspecified starting material.
2. Review the eight examples and their unknowns; especially whether the two
   nitrogen readings represent a genuine ambiguity.
3. Review the proposed mapping and fields that currently cannot be represented
   faithfully in StudySpec. No gaps are silently flattened.
4. Agree on numeric normalization and generation conventions before annotation.
5. Pre-register model evaluation criteria on development data. The future fresh
   human test remains separate and unseen. These fixtures only test software.

Version 0.1.0 is a proposal, not an accepted production handoff. Freeze the schema
and conventions together before labelling. After that, incompatible changes get
a new schema filename/version; retain old versions. Annotation provenance and
future model/prompt/run versions belong in a separate run manifest, not invented
facts in the study reading. Final formulas, layouts, defaults and calculations
remain responsibilities of deterministic Biodes code.
