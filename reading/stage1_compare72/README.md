# Stage-one 72B teacher comparison

This is a **development comparison**, not a new labelling pilot. It runs the
same six `dev` questions as stage-one job `2200530` exactly once through
`Qwen/Qwen2.5-72B-Instruct-AWQ` at pinned revision
`698703eae6604af048a3d2f509995dc302088217`. The contract, prompt,
examples, question selection, decoder schema, sampling settings, and canonical
validator are imported from frozen `reading/stage1/`; their hashes and the
saved 32B baseline are checked before the 72B model is loaded. The only model
settings changed are checkpoint, AWQ quantization, and `float16` dtype.
Token counts for completions use the same pinned r3 tokenizer as the 32B run;
the teacher input token count uses each teacher's own tokenizer.

The Qwen AWQ config specifies 4-bit AWQ and `float16`. vLLM 0.33 recommends
`float16` for AWQ. This does **not** prove compatibility or memory fit on the
RTX PRO 6000. The job checks the allocated GPU, compiles decoder probes, and
loads the model as a smoke test before generating any answer. It writes the
load result, GPU memory, effective settings, and vLLM version to a versioned
`load_smoke` file. If loading fails, it stops without generation.

## Files

- `compare_72.py`: checks the pinned baseline and cache, compiles the frozen
  decoder, performs the load smoke test, generates one answer per question,
  validates them, and writes the side-by-side report. It never repairs or
  retries an answer.
- `prepare.slurm`: offline, one-GPU batch job for the owner to submit.
- `review_72.py`: combines the owner's separate semantic review with the
  technical results. It does not change the generated answers.
- `DENOMINATOR_ASSESSMENT.md`: a proposed future handling of literal but
  unresolved count denominators. The stage-one validator remains unchanged.
- `tests/test_compare72.py`: local checks for the fixed inputs, baseline,
  comparison, review bar, and exclusive output names. GPU loading is not
  tested locally.

## Cluster run

From the **BioDesignGPT root** on the cluster, after pulling this commit:

```bash
mkdir -p logs
test -f /gpfs_common/share01/maize/ntanduk/reading_runs/reading_stage1_0.1_2200530/dryrun_stage1_0.1_2200530.json
sbatch reading/stage1_compare72/prepare.slurm
```

The default baseline is the original run under
`/gpfs_common/share01/maize/ntanduk/reading_runs`. If that run is elsewhere,
set `BASELINE_RUN_DIR` in the `sbatch --export` environment to the complete
`reading_stage1_0.1_2200530` folder. The pinned r3 tokenizer recorded by that
run must also be present at its recorded cluster path. The pinned 72B snapshot
must already be under `HF_HOME=/gpfs_common/share01/maize/ntanduk/hf`.
Compute nodes are offline; this script performs no downloads.

All generated files go into a new
`reading_stage1_teacher72_v0.1_<jobid>/` folder. Every file includes the
comparison version and SLURM job ID, and writes are exclusive. The batch log
names also contain both. Return that **whole folder** and both log files. In
particular, inspect `load_smoke`, `enforcement`, `dryrun`, `comparison`, all
six raw and result files, and `human_review_template`.

The run must show `load_smoke.passed=true`, decoder enforcement passed,
six attempted answers, and a side-by-side comparison against the unchanged
32B scores. Technical success requires at least four of six canonically valid
answers and the existing 700-token maximum and 640-token p95 size gate.
The owner then reviews the **meaning of all six** using the template and
records `accepted`, `rejected`, or `pending`, with reasons for final decisions.
Run `review_72.py` on the cluster or Mac only after filling that JSON:

```bash
python reading/stage1_compare72/review_72.py \
  --run-dir /path/to/reading_stage1_teacher72_v0.1_JOBID \
  --job-id JOBID \
  --decisions /path/to/filled_review.json \
  --review-id owner1
```

Passing both bars is a comparison signal only. The next step is confirmation
on **six fresh dev questions** chosen without tuning on these six. The
60-question pilot and student training stay blocked. A `valid: true` reading
with any review flag still requires owner sign-off and is never automatically
training eligible.
