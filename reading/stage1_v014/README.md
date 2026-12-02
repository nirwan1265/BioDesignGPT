# Stage-one 0.4: unit nesting check and fresh six

This version follows the stage-one 0.3 fresh run `2229724`: 3/6 first-pass and 5/6 after-feedback hard-error-free, but 3/6 meaning accepted in a delegated AI review (`8d57c3e`). The latter misses the predeclared 4/6 meaning bar. No earlier result is changed. The [read-only census](AUDIT_2229171_2229724.json) counts effects of the new rule without scoring saved answers as passes.

## Change and limit

A hard validation error, `experimental_inside_observation`, now reports a declared experimental unit whose `inside` target is a declared observation unit. It names the child and parent. The validator still reports `unit_cycle` for cycles, including self links, and `unlinked_name` for undeclared parents. There are no organism or biology word lists. This hard error enters the existing one-feedback loop. The schema, compact prompt, teacher, decoder settings, and six synthetic teaching examples are otherwise the same as 0.3, with their version changed to `stage1.0.4`. The model still supplies no IDs.

This directional rule catches the saved mouse answer with mice inside B cells. It does **not** catch the saved pooled-fly answer: that answer puts an observation sample inside experimental males, which is structurally permitted in general. Meaning review must still catch pooling direction and omitted subsets. The rule also cannot prove that the assigned roles are biologically right.

## Predeclared evaluation

Six previously unused `dev` questions from distinct papers were fixed before generation: `pq_0717`, `pq_1498`, `pq_0379`, `pq_0406`, `pq_0245`, `pq_0493`. The selection JSON records the source SHA-256, line and prompt SHA-256, selection salt and ranked choice. It excludes committed development questions through stage-one 0.3. It reads no protected test split or the owner's hidden test. These are development cases, not independent test evidence. Do not add their contents to the prompt, examples or synthetic tests.

Each question gets a first 72B answer. If it has a hard failure, the teacher gets its original question, its own raw answer and validator errors for **one** complete replacement. Pending review alone does not trigger feedback. The final answer is the second one when it exists, even if worse. No code edits model answers. Report first-pass and final hard-error-free counts, pending and review items by type, fully resolved count, and minified size. The predeclared bars remain **at least 5/6 after-feedback hard-error-free** and **at least 4/6 meaning accepted by a named reviewer**. Every final answer needs a meaning decision, including invalid ones. Record AI delegation accurately; AI review is not owner sign-off. The size gate remains at most 700 r3 tokens for each final answer, p95 at most 640. `valid: true` only means no hard format/evidence/structure errors; pending items require explicit sign-off before training.

The 60-question pilot remains blocked even if both bars pass, pending review of the run and a separate decision.

## Files

- `contract.py`, `schema.stage1.0.4.json`: versioned compact schema. Count minimum remains 1.
- `stage1_validate.py`: evidence, names, relationships, cycles and new nesting-direction hard error.
- `PROMPT.stage1.0.4.txt`: unchanged general reading instructions apart from version.
- `examples/`: six versioned synthetic source, compact and expanded triples.
- `dev_questions.stage1.0.4.fresh.json`: pinned six-case selection and source hashes.
- `tests/test_stage1_v014.py`: synthetic structural cases, frozen inputs and evaluation bars. No seen development question is a test fixture.
- `AUDIT_2229171_2229724.json`: saved-attempt affected counts only; no old result is rescored.
- `INPUTS.stage1.0.4.json`: SHA-256 of all model/validator inputs and synthetic tests.
- `measure_tokens.py`: offline r3 tokenizer, chat-framing and size checks.
- `dry_run.py`: decoder gate, one pinned 72B teacher on one GPU, first pass and at most one feedback attempt.
- `review.py`: six named semantic decisions with reviewer provenance and the two bars.
- `prepare.slurm`: offline owner-submitted job, version- and job-named outputs, exclusive file creation.

## Cluster run

From the BioDesignGPT root on the login node, after pulling the commit:

```bash
git pull --ff-only
mkdir -p logs
sbatch reading/stage1_v014/prepare.slurm
```

The script uses the cached `Qwen/Qwen2.5-72B-Instruct-AWQ` revision `698703eae6604af048a3d2f509995dc302088217`, one `rtx_6000_pro` GPU in `gpu_partners` / `short_gpu`, 96 GB host memory, the offline `biodes-gpu` environment, and the pinned r3 tokenizer. If several r3 tokenizer directories match, set `R3_TOKENIZER_DIR` to the intended `hf/` directory before `sbatch --export=ALL,R3_TOKENIZER_DIR=... reading/stage1_v014/prepare.slurm`. The [teacher licence notice](../stage1_v012/TEACHER_LICENSE.md) applies.

Return the full `$BASE/reading_runs/reading_stage1_0.4_fresh_JOBID/` directory and both `logs/reading-stage1_0.4_JOBID` logs, including failed runs. A pass requires the token and decoder gates, six saved first attempts, at most one feedback attempt per hard failure, at least five hard-error-free finals, a completed six-case named meaning review with at least four acceptances, and the size gate. To score a filled review template copied from the run folder:

```bash
python reading/stage1_v014/review.py --run-dir PATH_TO_RUN_FOLDER --job-id JOBID --set fresh --decisions PATH_TO_FILLED_REVIEW.json --review-id review1
```

The score file is also version- and job-named. A nonzero job or review exit code is a failed gate, not permission to start the pilot.
