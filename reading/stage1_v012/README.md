# Stage-one reading 0.2: fresh 72B check

This version follows the stage-one 32B run `2200530` and the matched 72B run
`2226170`. Both earlier contracts, prompts, outputs and scores remain frozen.
The 72B model loaded and generated six answers on one RTX PRO 6000, but its
saved canonical result was 0/6. The new contract handles two specific gaps
without treating the old answers as successes. The 60-question pilot, student
training, StudySpec generation and live app integration remain blocked.

## Contract and annotation

`schema.stage1.0.2.json` and `contract.py` define the compact answer. It keeps
stage-one scope: request, organisms, factors, units, responses, counts and
free-text missing/ambiguity. It contains no model-managed IDs or JSON paths.

- `factors[].n_levels` is `{ "amount": integer, "e": exact numeric quote }`.
  It records a known total even if no level names are given. Named levels
  remain a separate list. The validator verifies the number against its own
  quote and rejects a total smaller than the named list. When no names are
  stated and the numeric evidence resolves, their absence is complete as a
  reading and creates no pending item. A partly named list with fewer names
  than the stated total is pending review. `levels_complete: true` may mean
  the total is known; the
  expanded `level_names_complete` is **false** until all names are present.
  A count alone cannot create a layout or named treatment levels.
- `counts[].what` and optional `counts[].per` are literal exact substrings of
  the question. They no longer have separate `_e` fields. The validator
  checks those quotes, links only when a literal equals exactly one declared
  factor or unit name, and flags each unmatched or duplicate name as
  `count_name_unresolved`. It keeps the text and suggestions but does not
  pluralize, infer a denominator, or create a link. An absent or invented
  quote remains a hard `evidence_not_found` error. A numeric amount without
  a supported number in its own quote remains a hard error.
- `assigned_to`, `observed_on` and `inside` still require an exact, typed link.
  Wrong relationship roles, cycles, and unlinked structural targets remain
  hard errors. The model must not write an unknown sample size as zero.

An unresolved count name or partly named level list gives `valid: true` only
if there are no hard errors, but still blocks `canonical_pass`. A fully
resolved reading may have no named level identities if the question gave only
their total; it cannot become a layout on that basis. All `interpreted` and
ambiguous evidence flags still need owner review. No reading is training
eligible or semantically accepted without human sign-off.

The partial StudySpec mapping is the same as [stage-one 0.1](../stage1/README.md):
request and organisms are tentative context; factors and units can be mapped
only after their roles and links are reviewed; counts can become replication
or subsampling only when their denominator and independence are established.
`n_levels` supplies a number, never unnamed level labels. Setting, assays,
population/mating, timing, analysis goals, power, layout and simulation remain
later work.

## Saved 72B audit

`AUDIT_2226170.json` reads the original 0.1.1 result files, with SHA-256 hashes.
Of 12 hard errors, six exact count-name link errors affect four records and
two unnamed-level errors affect two records. Their union affects five records.
The other four errors remain. These are **affected-record counts only**; no
old answer is repaired or rescored. The saved file census differs from the
seven count-link errors in the review note: the six result JSON files contain
six `unlinked_name` errors, all under `counts`.

## Fresh six-case check

`dev_questions.stage1.0.2.json` fixes six questions from distinct papers in
`training/paper_questions/splits/dev.jsonl`: `pq_0260`, `pq_1251`, `pq_1446`,
`pq_1532`, `pq_0318`, `pq_0261`. Before any new generation, the selection
excluded IDs used in committed `reading/**/dev_questions*.json`, ranked the
remaining `dev` rows by SHA-256 of the documented salt plus question ID, and
took the first six from distinct papers. It stores prompt, source-line and
source-file hashes. No test split or owner's fresh human test set was read.
This development sample tests the new contract; it is not an independent test.
No replacement, answer repair, retry or prompt tuning on these six is allowed.

The predeclared bars, corrected before this fresh GPU run, are **at least 4/6
hard-error-free** and **at least 4/6 owner semantic acceptances**, with all six
in each denominator and the overlap reported. Hard-error-free means raw and
schema valid, no validator hard errors, and a clean stop; pending review items
do not fail this bar. The report separately gives the hard-error-free count,
pending items by type, and fully resolved count (`canonical_pass`: no pending
items). It also counts all review flags by type, including interpreted
judgements, for workload. The size gate remains <=700 r3 tokens per minified
answer and p95 <=640. If the fresh run misses, stop and reassess the reader;
do not tune the prompt on these six. Passing does not authorize the
60-question pilot. [The pilot plan](../PILOT_PLAN.md) records this scoped bar.

## Files

- `contract.py`, `schema.stage1.0.2.json`: versioned model-facing schema.
- `stage1_validate.py`: exact evidence, arithmetic, named-level and typed-link
  validation; unresolved count labels are review records.
- `PROMPT.stage1.0.2.txt`: general annotation instructions. It teaches
  `n_levels`, literal count labels and not inventing an unknown number.
- `examples/`: six synthetic source/compact/expanded triples; the unnamed
  level-count example is a complete reading of a stated total, not a layout.
- `dev_questions.stage1.0.2.json`, `INPUTS.stage1.0.2.json`: frozen selection
  and input hashes.
- `measure_tokens.py`: offline r3 token gate before any GPU generation.
- `dry_run.py`: pinned 72B AWQ, vLLM 0.33 XGrammar enforcement and one-pass
  generation with exclusive version/job output names. It records a load smoke.
- `review.py`: separate owner semantic decisions and both-bar report.
- `prepare.slurm`: owner-submitted, offline one-GPU batch job.
- `AUDIT_2226170.json`: old-run affected-record counts without rescoring.
- `SEMANTIC_ASSESSMENT_2226170.md`: independent technical spot-check; owner
  human decisions remain pending.
- `TEACHER_LICENSE.md`: pinned Qwen candidate and license notice.
- `tests/test_stage1_v012.py`: local contract, provenance and score checks.

## Run on the cluster

From the BioDesignGPT root on the login node:

```bash
git pull --ff-only
mkdir -p logs
sbatch reading/stage1_v012/prepare.slurm
```

The batch job uses the cached `Qwen/Qwen2.5-72B-Instruct-AWQ` revision
`698703eae6604af048a3d2f509995dc302088217`, one `rtx_6000_pro`, 96 GB
host memory, `gpu_partners` / `short_gpu`, 01:55:00, and the existing offline
conda environment. It first measures prompt and fixture tokens using the
pinned r3 tokenizer; if more than one r3 package matches, set
`R3_TOKENIZER_DIR` to its exact `.../hf` directory. Decoder compile/probe and
GPU load smoke must pass before any answer is generated. Every output and log
name includes `stage1_0.2` and the SLURM job ID; existing outputs are never
overwritten.

Return the whole `reading_stage1_0.2_JOBID/` directory and both
`logs/reading-stage1_0.2_JOBID` logs, even if the job fails. The owner then
fills a copy of `human_review_template_stage1_0.2_JOBID.json` and runs:

```bash
python reading/stage1_v012/review.py --run-dir PATH_TO_RUN_FOLDER --job-id JOBID \
  --decisions PATH_TO_FILLED_REVIEW.json --review-id owner1
```

The local tests do not prove decoder compatibility or teacher accuracy. Those
are measured by the cluster run and owner review, respectively.
