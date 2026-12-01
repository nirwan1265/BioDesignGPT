# Prep4: six fresh dev questions, one pass each

This preparation is authorized; only Nirwan submits the job. The 60-question
pilot, training and deployment remain blocked. No prep4 model output exists yet.
Read [the predeclared stop rule](../PILOT_PLAN.md) before submission.

## Contract, boundaries and decoder

The compact schema remains 0.1.3's shape with version 0.1.4. The versioned
`../schemas/study_reading.decoder.v0.1.4.xgrammar-r1.schema.json` is derived from
it using the frozen 0.1.3 r2 transformations: proven disjoint unions, mandatory
post-generation duplicate rejection, ASCII missing-path narrowing and properties
order. No new decoder relaxation is introduced. The policy and both hashes are
in `../DECODER.v0.1.4.xgrammar-r1.json`.

The owner reported that XGrammar 0.2.8 accepts all five new compact fixtures
with r2's version changed to 0.1.4. That confirms shape compatibility, not the
meaning of those examples: one deliberately has five canonical errors and one
is unresolved. The cluster job independently requires 622 probes (615 decoder
checks and seven documented narrowings), three token-mask probes, both mandatory
duplicate-rejection checks, and a false unsupported-features flag before generation.

The [annotation table](../ANNOTATION.v0.1.4.md) now defines both numeric edges.
Signs, percentages and digit-to-digit ranges belong to the arithmetic core;
unit symbols and word connectors do not. Thus `10` in `10%` and `1` in `1-2`
are ineligible; `25` in `25°C`, `14` in `day-14` and `5` in `5-fold` remain
eligible. Alphanumeric words cannot be split. The teacher is asked to quote the
whole expression, preferably with context. Two implementation edges are tightened:
`10` cannot cite `10%loss`, and `-14` cannot cite the connector in `day-14`.
Arithmetic v2 itself is unchanged. The candidate 0.1.4 hashes are refreshed;
0.1.0–0.1.3, prior scripts, generated results and live behavior are unchanged.

## Pinned selection and teaching context

Only the explicit `training/paper_questions/splits/dev.jsonl` file was read.
Source SHA256: `4625d9d9b48e1010dc211a772af32ac576abff1a0d8e75dea920de1e721e8232`.
Each selection has a paper ID, source-line number/hash, prompt hash and reason.
No methods, teacher labels, protected split or private human test was read.

| ID | Structure |
|---|---|
| pq_0849 | Observational fertility-duration groups after insemination |
| pq_1047 | GWAS with resolvable incomplete blocks and unknown environments |
| pq_1086 | Replicated bidirectional selection lines and sex-balanced genomic sampling |
| pq_1089 | Augmented mapping screen with repeated checks and unknown cuttings |
| pq_1096 | Developmental-stage profiling, an embryo age interval and unknown replication |
| pq_1142 | Randomized genotype/intervention study, infarct outcome and animal-number request |

All six are main cases, from different papers, excluding every prep2/prep3 ID
and paper. Manual structural screening excluded near-twins of prior questions
and teaching examples; the selection file records the judgement. This is a
purposive diagnostic, not a random/generalization estimate or proof that the
pretrained teacher has never seen the material. Fresh means unused in this
whole-study preparation. Do not replace failures or tune the prompt after seeing
these answers and still call them fresh.

The teacher sees the shorter general prompt, the existing synthetic tank and
material/assay examples, the new typed-relationships example, and only the
current question. Fixture projection to 0.1.4 never rewrites evidence or
occurrences; every teaching projection must canonically pass before use. Other
evaluation questions, answers and prior raw outputs never enter its context.
The student token budget is measured without the teacher's examples.

## Scoring and stop rule

There is exactly one completion per pinned question, temperature 0, seed 1265,
1,536 teacher output tokens, 8,192 context tokens, and no repairs or retries.
Whitespace settings remain unchanged. Original text and teacher token IDs are
saved before scoring. Minification retains key order and string contents.

The denominator is always six. Require **at least 4/6 canonical passes AND at
least 4/6 human semantic acceptances**. A clean stop is required for a generated
canonical pass. Well-formed unresolved records do not count. The software
records all preflight diagnostics; `valid` alone is insufficient. Nirwan reviews
all six original answers, including mechanically invalid ones. Corrections and
pending decisions do not count as acceptances. Report the intersection separately;
it is not a replacement for either threshold.

The token gate is separate: every minified output <=700 r3 tokens and nearest-rank
p95 <=640. With six answers this p95 equals the maximum, not an estimated population
percentile. Missing sizes do not pass the distribution gate. Target minified size
does not prove the student's live 700-raw-token budget or serving-mode validity.

`technical_pass` means the canonical bar AND size gate passed; semantic review
remains pending. `human_review_template` starts with six pending decisions.
`review_prep4.py` combines explicitly supplied human decisions with saved results,
reports both counts and the intersection, and never edits or approves labels.
Any review flag needs human sign-off; even an empty flag list does not prove meaning.

If either 4/6 bar is missed, **stop prompt tuning**. The agreed first fallback
is a reduced first-stage reading. Compare its coverage and human cost with the
larger-teacher and agreement-filter options in PILOT_PLAN before bulk labelling.
A generation exception stops further calls, preserves partial output and does
not trigger an automatic retry. Infrastructure failure is incomplete, not a
successful teacher evaluation. Passing both bars still leaves the pilot blocked.

## Files

| File | Purpose |
|---|---|
| `PROMPT.v0.1.4.prep4.txt` | General exact-evidence, numeric-core, typed-relationship and missing-field instructions |
| `dev_questions.v0.1.4.prep4.json` | Six pinned dev records, prior exclusions, selection rule and source hashes |
| `INPUTS.v0.1.4.prep4.json` | Hashes of scripts, prompt, selection and decoder artifacts |
| `decoder_profile_v014.py` | Reproducible versioned projection through frozen r2 transformations |
| `support_prep4.py` | Frozen dependencies, explicit dev provenance, synthetic fixtures, messages and output naming |
| `schema_probes_prep4.py` | Existing enforcement/narrowing probes plus five new compact fixtures |
| `verify_selection.py` | Verify six selected records against only the explicit dev file |
| `measure_tokens_prep4.py` | Offline r3 measurement: 17 diagnostics plus three teaching examples, prompt/chat/training framing and dev inputs |
| `dry_run_prep4.py` | Gate decoder first, generate at most six answers once each, then full-error scoring |
| `review_prep4.py` | Explicit human-decision aggregation with fixed denominators and stop rule |
| `prepare.slurm` | Owner-submitted offline GPU preparation job |
| `../tests/test_prep4.py` | Boundary table, decoder, provenance, scoring, non-retry and stop-rule tests |

The diagnostic token rows include an intentionally invalid record and an unresolved
record. Counting their size never makes them labels or teaching examples. The
three teaching examples are separately validated; typed_relationships appears in
both lists and is identified by name. All 20 measurement rows retain that identity.

## Local verification

**218 reading tests passed**, including 19 new prep4 tests, with no skips.
`bash -n` passed for the SLURM script. The selected six rows were verified
against the pinned dev source. The pinned r3 tokenizer measured 417 prompt
tokens; across the 20 diagnostic/teaching rows, compact output p95 was 509,
maximum was 615, and maximum training sequence was 1,091 tokens. All local
token gates passed. See the [saved JSON report](../reports/tokens_v0.1.4_prep4_local_znjx5c6j_final.json).
These checks do not include vLLM generation or teacher semantic review.

## Exact cluster commands

On the login node, from your BioDesignGPT checkout:

```bash
git pull --ff-only
conda activate /usr/local/usrapps/maize/ntanduk/biodes-gpu
python reading/pilot_prep4/verify_selection.py
mkdir -p logs
sbatch reading/pilot_prep4/prepare.slurm
```

The provenance command must show `verified: true`, `questions: 6`. Record the
job ID printed by sbatch. The script uses gpu_partners / short_gpu /
rtx_6000_pro:1, 96G, 8 CPUs, 01:55:00, Python from the conda environment above,
Qwen/Qwen2.5-32B-Instruct, vLLM 0.33.x and the offline cache
`/gpfs_common/share01/maize/ntanduk/hf`. It performs no downloads or git operations.

The r3 tokenizer is discovered under
`/gpfs_common/share01/maize/ntanduk/intent_pack/biodes-intent-1.5b-r3_*/hf` and
checked against the pinned tokenizer/config/template hashes. If more than one
matches, select one explicitly with `R3_TOKENIZER_DIR`; a mismatch stops the job.
`READING_OUT_ROOT` can override the default output root. Outputs use exclusive
creation, include version/preparation/job ID, and cannot resume or overwrite a
previous run. SLURM logs use the same identifiers and append rather than truncate.

## What to return

Copy the complete folder and both logs to the Mac, including on failure:

```text
/gpfs_common/share01/maize/ntanduk/reading_runs/reading_prep_v0.1.4_prep4_JOBID/
logs/reading-prep_v0.1.4_prep4_JOBID.out
logs/reading-prep_v0.1.4_prep4_JOBID.err
```

Expected setup: tokens and enforcement have `passed: true`; generation produces
six raw/result pairs and a dryrun summary with `groups.main.expected: 6`.
Then inspect `canonical_valid`, `canonical_bar_met`, `compact_size_gate` and
all diagnostics. OOM, timeout, missing final report or unattempted questions are
not passes. Do not rerun automatically after a failed gate or answer.

For human review, copy the generated `human_review_template_v0.1.4_prep4_JOBID.json`
to a **new** version/job-named decisions file (keep the original template), and
fill each decision with accepted/rejected plus a reason. Leave unresolved work
pending. Keep the run ID and reviewer. On the Mac or cluster, with dependencies:

```bash
python reading/pilot_prep4/review_prep4.py \
  --run-dir PATH_TO_RUN_FOLDER --run-id JOBID \
  --decisions PATH_TO_NEW_DECISIONS_FILE --review-id review1
```

The summary is written once as `human_review_review1_v0.1.4_prep4_JOBID.json`.
A later review requires a new review ID. Exit 0 means both bars and the separate
size gate passed; it never authorizes the pilot. Review decisions are supplied
by the named human, not inferred by this script.
