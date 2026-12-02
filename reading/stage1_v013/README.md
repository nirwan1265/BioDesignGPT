# Stage-one 0.3: one validator-feedback attempt

Stage-one 0.2 has already run as job `2228196`. Its files, scores, schema and
prompt stay unchanged. Commit `4557383` adds a clearly attributed delegated
AI meaning review: 4/6 accepted, with only `pq_0261` and `pq_1446` both
meaning-accepted and hard-error-free. Owner sign-off remains separate. The [saved-run audit](AUDIT_2228196.json) confirms 2/6
hard-error-free, 0/6 fully resolved, nine pending items (five ambiguous quotes,
four unresolved count names), and a 279-token p95. There were seven hard-error
items: two absent quotes, two unsupported numbers, two duplicate-name reports
for one duplicated factor, and one unlinked structural name. The old
`review_items_by_type` summary is empty because it aggregated shortened rows;
the per-question files have 29 interpreted items plus nine pending items.
Stage-one 0.3 fixes that report without changing any saved 0.2 answer.

## Two separate uses

**First-pass measurement:** Every question gets one unmodified 72B completion
under the stage-one 0.3 schema. Its raw answer, full validation result,
hard-error-free status, pending load and size are saved before any feedback.
That first-pass rate is always reported and never replaced by the later rate.
The same six questions from job `2228196` are used only as a protocol check;
they have been seen and cannot establish generalization.

**Label-production protocol check:** If the first completion has a hard error,
raw/JSON/schema failure or does not stop cleanly, the teacher receives the
original question, its own raw answer, and its own validator error list. It may
produce **one** complete replacement answer. Code never edits either answer,
never chooses the better of two answers, and never retries a third time. The
second answer, even if worse, is the final answer for that question. Pending
review items alone do not trigger feedback. All attempts, errors, feedback
messages and scores remain in version-and-job-named output files.

`counts[].amount` now has JSON Schema minimum **1**. The decoder gate checks
that an amount of zero is rejected before loading the model. A requested but
unstated count belongs in `request` or `missing`. The schema, examples, prompt,
fixed questions and scripts are hashed in `INPUTS.stage1.0.3.json`; the model
remains Qwen2.5-72B-Instruct-AWQ at revision
`698703eae6604af048a3d2f509995dc302088217`. The [license notice](../stage1_v012/TEACHER_LICENSE.md)
applies.

A final answer without hard errors is only a **candidate for review**. Its
pending items, including ambiguous evidence and unresolved count labels, must
be resolved or explicitly signed off before training. `valid: true` is not a
meaning endorsement. All six answers in each evaluation set need a named
meaning review with reviewer type recorded. A later bulk label-production plan may use a fixed random audit sample
of otherwise eligible labels, with all pending items reviewed separately; its
sample size and sampling seed must be approved before bulk labelling. No bulk
labelling, student training, StudySpec generation or app change is authorized.

## Fixed question sets and bars

`protocol_questions.stage1.0.3.json` copies the six stage-one 0.2 dev
questions in their prior order. This is a protocol check and has **no success
bar** that can authorize labels. Check that the decoder rejects zero, all six
first and final answers are preserved, no case has more than one feedback
attempt, and first-pass and after-feedback rates are both reported.

`dev_questions.stage1.0.3.fresh.json` fixes six previously unused `dev`
questions from distinct papers. Before generation, IDs in all committed
`reading/**/dev_questions*.json` through stage-one 0.2 were excluded; remaining
rows were ranked by SHA-256 of the recorded salt plus ID, then the first six
distinct papers were taken. The IDs are `pq_0020`, `pq_0757`, `pq_1590`,
`pq_1112`, `pq_0814`, `pq_1617`. Source file, line and prompt hashes are stored.
No protected test or owner's hidden human test was read. These are development
questions, not independent test evidence.

The [pilot plan](../PILOT_PLAN.md) predeclares the fresh-run bars: report the
first-pass hard-error-free rate; after at most one feedback attempt, require
**at least 5/6 hard-error-free** and **at least 4/6 meanings accepted by a named reviewer**.
A delegated AI reviewer must be identified as such; this is not owner sign-off.
Report the intersection, pending items by type, all review items by type, and
fully resolved count. The existing size gate remains <=700 r3 tokens per
minified final answer and p95 <=640. The named reviewer assesses all six final answers, including invalid ones. No answer is repaired or replaced, and no prompt is
tuned on these six. Missing either bar stops the protocol; meeting them does
not authorize the 60-question pilot or model training.

## Files

- `contract.py`, `schema.stage1.0.3.json`: versioned schema with count minimum 1.
- `stage1_validate.py`: same evidence and relationship checks as stage-one 0.2,
  using the new versioned schema.
- `PROMPT.stage1.0.3.txt`: versioned general instructions; no question-specific
  examples or rules added.
- `examples/`: six source/compact/expanded synthetic triples, versioned 0.3.
- `protocol_questions.stage1.0.3.json` and `dev_questions.stage1.0.3.fresh.json`: the two fixed dev sets.
- `INPUTS.stage1.0.3.json`: hashes of schema, prompt, code, selection and
  synthetic inputs.
- `measure_tokens.py`: offline r3 tokenizer and framing gates for the selected
  set before the GPU run.
- `dry_run.py`: XGrammar compile/probe, pinned one-GPU load, first pass, one
  feedback attempt after a hard failure, and separate summaries.
- `review.py`: six named-reviewer decisions and the fresh-run 5/6 plus 4/6 bar.
- `prepare.slurm`: owner-submitted offline job; `STAGE1_SET` selects protocol
  or fresh. It does not run one set automatically after the other.
- `AUDIT_2228196.json`: read-only old-run census; no rescoring.
- `SEMANTIC_SPOTCHECK_2228196.md`: independent technical concerns alongside
  the delegated AI review; owner spot-check remains a later step.
- `tests/test_stage1_v013.py`: schema, selection, feedback and score checks.

## Cluster commands

Run **protocol first** from the BioDesignGPT root on the login node:

```bash
git pull --ff-only
mkdir -p logs
sbatch --export=ALL,STAGE1_SET=protocol reading/stage1_v013/prepare.slurm
```

Return the whole `reading_stage1_0.3_protocol_JOBID/` directory and both
`logs/reading-stage1_0.3_JOBID` logs, even on failure. Inspect the schema
zero-count probe, all six first/final scores, and the exact feedback inputs.
The protocol run is diagnostic; do not submit the fresh job until that report
has been reviewed. Then the owner can submit:

```bash
sbatch --export=ALL,STAGE1_SET=fresh reading/stage1_v013/prepare.slurm
```

Return `reading_stage1_0.3_fresh_JOBID/` and both logs. For either set, copy
and fill the generated `human_review_template_stage1_0.3_SET_JOBID.json`,
including `reviewer_type` (`owner_human` or `delegated_ai`). For a delegated
AI review, fill `delegated_by` and keep `owner_review: false` in the resulting
report. Then run:

```bash
python reading/stage1_v013/review.py --run-dir PATH_TO_RUN_FOLDER \
  --job-id JOBID --set SET --decisions PATH_TO_FILLED_REVIEW.json --review-id review1
```

The SLURM settings match the proven 72B run: `gpu_partners` / `short_gpu`, one
`rtx_6000_pro`, 96 GB host memory, 8 CPUs, 01:55:00, the offline conda
`biodes-gpu` environment and HF cache. Set `R3_TOKENIZER_DIR` if multiple
pinned r3 package directories match. Every output name includes version, set
and job ID; writes are exclusive.
