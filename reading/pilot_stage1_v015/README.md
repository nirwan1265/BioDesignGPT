# Stage-one 0.5: 60-question teacher pilot

The stage-one 0.5 fresh run (`2234353`) finished with 8/12 validator-passing final answers and 6/12 meanings accepted in a named delegated AI review. The owner predeclared that meaning >=6/12 proceeds to a 60-question pilot. The [pilot plan](../PILOT_PLAN.md) now records an additional kept-label gate before this pilot runs: at least **12 of 15 sampled candidate labels** must be meaning-correct before large-scale paper labelling is considered. The 60-question pilot itself never approves bulk labelling or student training.

## Frozen protocol

This folder imports the versioned [stage-one 0.5 reader](../stage1_v015/README.md) directly. Its schema, prompt, seven synthetic examples, evidence validator, XGrammar decoder projection, teacher model/revision, and one-feedback-attempt rule are unchanged. The pilot verifies the frozen 0.5 input manifest before model load. Every question gets one first completion; a hard failure gets its own raw answer and error list with the same fixed guidance, followed by at most one complete replacement. The second completion is final even if worse. All raw attempts, token IDs, validation results and feedback inputs are saved separately. No code edits model answers.

The [selection](pilot_questions.stage1.0.5.json) fixes 40 `dev` and 20 `dev2` questions, each from a distinct paper. It excludes every ID in earlier committed development selections through stage-one 0.5. A recorded SHA-256 salt and source/line/prompt hashes make it reproducible. Teacher input contains only each selected question, never surrounding methods text or its metadata. No test split or hidden owner test is used. These 60 questions are development material, not an independent held-out test.

## Kept-label review

A candidate kept label must be a final answer with no hard validation error, a clean stop and at most 700 minified r3 tokens. Candidate status is not semantic acceptance. An answer with pending evidence or count-label flags cannot train a student until each flag receives explicit sign-off, whether or not it is sampled.

The [sample code](pilot_support.py) selects up to 15 candidate labels. It stratifies by whether any pending item remains, allocates places proportionally with the predeclared largest-remainder rule (ties by ascending stratum name), and ranks within each stratum by SHA-256 of `stage1.0.5/pilot60/review15/` plus question ID. The [review bundle](sample_review.py) gives the original question, a deterministic plain-language rendering of the model reading, pending flags and the raw file for each selection. A named reviewer marks accepted or rejected with a reason. The [score script](score_review.py) reports the sample's meaning rate and descriptive 95% Wilson interval, plus a candidate-label rate weighted by stratum size and a conservative 95% interval from Bonferroni-adjusted stratum Wilson bounds. It reports the population and sample size of each stratum. **At least 12/15 meaning-correct** is necessary to consider larger labelling. If fewer than 15 candidates exist, review all and mark the 12/15 gate unmet. A delegated AI review is labelled as such; it is not owner sign-off.

## Files

- `pilot_questions.stage1.0.5.json`: frozen 60-question selection and source hashes.
- `pilot_support.py`: source verification, exclusive version/job-named artifacts, sample selection and Wilson interval.
- `pilot_tokens.py`: offline r3 tokenizer and 60-chat framing gate.
- `pilot_run.py`: one GPU teacher run, decoder enforcement and first/final results using frozen 0.5 functions.
- `sample_review.py`: deterministic 15-answer manifest, plain-language table and blank review template.
- `score_review.py`: named review decisions, 12/15 gate and descriptive 95% interval.
- `INPUTS.pilot_stage1.0.5.json`: SHA-256 of all pilot inputs and the frozen 0.5 manifest.
- `tests/test_pilot_stage1_v015.py`: synthetic runner, selection, sample and scoring checks.
- `prepare.slurm`: offline owner-submitted job with exclusive outputs.

## Cluster run

From the BioDesignGPT root on the login node:

```bash
git pull --ff-only
mkdir -p logs
sbatch --exclude=gpu42 reading/pilot_stage1_v015/prepare.slurm
```

The script uses `gpu_partners` / `short_gpu`, one `rtx_6000_pro`, 96 GB host memory, 01:55:00 and the offline `biodes-gpu` environment. The teacher is cached `Qwen/Qwen2.5-72B-Instruct-AWQ` at revision `698703eae6604af048a3d2f509995dc302088217`; the [licence notice](../stage1_v012/TEACHER_LICENSE.md) applies. If multiple pinned r3 tokenizer directories match, set `R3_TOKENIZER_DIR` using `sbatch --export=ALL,R3_TOKENIZER_DIR=... reading/pilot_stage1_v015/prepare.slurm`.

Return the complete `$BASE/reading_runs/reading_pilot_stage1_0.5_JOBID/` directory and both `logs/reading-pilot-stage1_0.5_JOBID` logs, even on a failed gate. The run creates `review_table_stage1_0.5_pilot60_JOBID.md` and `review_template_stage1_0.5_pilot60_JOBID.json` if all 60 outputs complete. Fill the template, preserving its fixed IDs and order, then score it with:

```bash
python reading/pilot_stage1_v015/score_review.py --run-dir PATH_TO_RUN_FOLDER \
  --job-id JOBID --decisions PATH_TO_FILLED_REVIEW.json --review-id review1
```

A nonzero review exit means the 12/15 gate was not met. The score never authorizes bulk labelling automatically. Report all 60 first/final validity rates, candidate count, pending load, sample meaning rate and interval, and reviewer provenance before deciding whether to scale.
