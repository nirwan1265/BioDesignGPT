# Stage-one 0.5: explained feedback, numeric ranges, 12 fresh questions

Stage-one 0.4 job `2234088` had 2/6 first-pass and 2/6 after-feedback hard-error-free, below its 5/6 validation bar. A delegated AI review accepted 4/6 meanings, meeting its 4/6 meaning bar; this was not owner sign-off. Its four feedback attempts fixed no hard failures. These saved results and all earlier contracts remain unchanged. The [read-only audit](AUDIT_SAVED_RUNS.stage1.0.5.json) counts where the new protocol would apply without recalculating any prior score.

## Contract and feedback

A count or `n_levels` now has **one of two shapes**:

- Exact: `{ "amount": 4, "e": "4 wells" }`.
- Range: `{ "amount_min": 3, "amount_max": 5, "e": "3–5 wells" }`.

`counts` also has the existing `what` and optional `per` strings. Both bounds are positive integers, and the minimum must be less than the maximum. One exact cited quote must contain the complete range in order: `3-5`, `3–5`, `3—5`, `3 to 5`, or `between 3 and 5`. Comma-grouped thousands are allowed. A range cannot be represented by two exact counts. The validator rejects unsupported, reversed, truncated or percent ranges. It preserves the exact source span and expanded bounds. Names and link rules, the unit-nesting invariant, cycle checks, the 72B teacher and decoder settings remain as in 0.4.

The [guidance table](feedback_guidance.py) has fixed, question-independent text for every current hard error code. On a hard first-pass failure, the model receives its original question, unchanged raw answer, error code/path, offending quote or value when available, and the explanation. It gets at most **one** complete replacement. Code never repairs the answer or picks the better attempt. Pending review items alone never trigger feedback. The first-pass and final rates are reported separately.

The prompt only adds the range shape and asks for one cited range instead of two endpoint counts. A synthetic range example demonstrates both count and level-count ranges. Neither prompt nor example contains a saved or selected development question.

## Fixed fresh check and bars

Twelve previously unused `dev` questions from distinct papers were fixed before generation in [the selection file](dev_questions.stage1.0.5.fresh.json). Its SHA-256 salt, source hash, prompt and line hashes, and ranking rule are recorded. All committed development IDs through 0.4 were excluded. No protected test split or hidden owner test was opened. These are development questions, not independent test evidence.

The predeclared bars are **at least 10/12 final hard-error-free after at most one feedback attempt** and **at least 8/12 meanings accepted by a named reviewer**, plus the existing size gate (each minified final answer at most 700 r3 tokens, p95 at most 640). Report the first-pass rate, both final counts and their intersection, pending items and review items by type, fully resolved count, and each answer's exact feedback history. Review all 12 final answers, including hard failures. A delegated AI review must be labelled as AI and does not count as owner sign-off. `valid: true` only means no hard validation error; all pending items need explicit sign-off before training. Passing the bars would call for review of this run and a separate pilot decision. **The 60-question pilot remains blocked.**

## Files

- `contract.py`, `schema.stage1.0.5.json`: exact-or-range versioned compact schema.
- `stage1_validate.py`: exact evidence, arithmetic range support, named relationships and structural checks.
- `feedback_guidance.py`: code-keyed, versioned repair explanations.
- `PROMPT.stage1.0.5.txt`, `examples/`: general instructions and seven synthetic source/compact/expanded triples.
- `dev_questions.stage1.0.5.fresh.json`: 12-case selection pinned before inference.
- `tests/test_stage1_v015.py`: synthetic contract, feedback, structure, selection and bar checks.
- `AUDIT_SAVED_RUNS.stage1.0.5.json`: affected counts from committed dev runs only, without rescoring.
- `INPUTS.stage1.0.5.json`: SHA-256 manifest for schema, code, prompt, examples, selection and tests.
- `measure_tokens.py`: offline r3 token and framing gate.
- `dry_run.py`: XGrammar enforcement, pinned one-GPU 72B teacher, saved first pass and one optional feedback attempt.
- `review.py`: 12 attributed meaning decisions and both thresholds.
- `prepare.slurm`: owner-submitted offline job with version/job-named exclusive outputs.

## Cluster run

From the BioDesignGPT root on the login node:

```bash
git pull --ff-only
mkdir -p logs
sbatch reading/stage1_v015/prepare.slurm
```

The job uses `gpu_partners` / `short_gpu`, one `rtx_6000_pro`, 96 GB host memory, 01:55:00, the offline `biodes-gpu` environment, cached `Qwen/Qwen2.5-72B-Instruct-AWQ` revision `698703eae6604af048a3d2f509995dc302088217`, and the pinned r3 tokenizer. The [teacher licence notice](../stage1_v012/TEACHER_LICENSE.md) applies. If several r3 tokenizer package directories match, set `R3_TOKENIZER_DIR` to the intended `hf/` directory via `sbatch --export=ALL,R3_TOKENIZER_DIR=... reading/stage1_v015/prepare.slurm`.

Return the complete `$BASE/reading_runs/reading_stage1_0.5_fresh_JOBID/` directory and both `logs/reading-stage1_0.5_JOBID` logs, including on failure. Fill the generated review template with a named reviewer and 12 decisions. To score it:

```bash
python reading/stage1_v015/review.py --run-dir PATH_TO_RUN_FOLDER --job-id JOBID --set fresh --decisions PATH_TO_FILLED_REVIEW.json --review-id review1
```

The decoder gate must accept all seven examples and reject malformed range shapes before model load. A nonzero job or review exit code means a gate failed; it does not start the pilot.
