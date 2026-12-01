# Stage-one reading 0.1: offline preparation

This is a new, partial reading contract. It does not replace reading 0.1.4 in the app, train a model, make a StudySpec, or authorize the 60-question pilot. Prep4 missed its predeclared validation bar, so no more prompt tuning on the large 0.1.4 format. The owner submits any GPU job.

## What the model writes

`schema.stage1.0.1.json` accepts request, organisms, factors (name, role, named levels and completeness), units and nesting, responses, counts with a literal denominator, and free-text missing questions, plus an unresolved ambiguity question when two meanings remain plausible. An ambiguity blocks canonical pass until reviewed; stage one does not yet encode complete alternative studies. The model writes no IDs, JSON pointers or field paths. It uses exact quotes for source-copied names, levels, count amounts and the request. Role, completeness, relationship targets, count what/per and missing questions may omit quotes. When omitted, `stage1_validate.py` marks the judgement `interpreted` and flags it for human review. An optional quote that does not occur exactly is a hard error. Every reading requires human semantic review, even with no flags.

The prompt has one linking rule: reuse a declared unit or factor name **exactly**, including number and spelling. `assigned_to.name: "wells"` can link only to a unit declared as `name: "wells"`. No stemming, singular/plural repair, synonym list or first-match choice. Code creates typed IDs in declaration order. An unlinked name gets its own error with the target and the closest declared names as diagnostics; those suggestions never create a link. Ambiguous same-kind names, wrong relationship roles and unit cycles are errors. An unknown count denominator remains unresolved. These checks eliminate model-authored ID errors; they do not guarantee the meaning of the extraction.

`examples/` contains five reannotations of existing synthetic questions, not prep2–4 dev answers: numeric boundary, typed wells relationship, nitrogen efficiency, sorghum inbreeding and mouse knockout mating. Each has source, compact and saved expanded diagnostic JSON. Three are teaching examples (typed relationships, numeric boundary, mouse mating). The reduced schema keeps all original source text. Population schemes, settings, assays, timing, analysis goals, power and constraints move to a later stage. Stage one cannot trigger layout, simulation or power; in particular, unspecified inbreeding cannot be passed to Simitall's selfing route.

## Field mapping

The existing [full field mapping](../STUDYSPEC_MAPPING.md) remains the guide. Stage-one request maps tentatively to `goal` and sample-size `power.solve_for`; organisms to `organism`/`organisms`; named factors to `factors` or `blocking_factors` according to role; units and nesting to `experimental_unit`/`measurement_unit` plus hierarchy metadata; responses to `primary_outcome`/`secondary_outcomes` only after primary selection; counts to `design.reps`, `subsamples_per_unit` or location/block inputs only if their denominators and independence are established. Free-text missing stays a clarification, never a field default or path. Linking these fields does not build a StudySpec yet. Later stages must handle population/mating, settings, assays, sampling times, analysis goals/terms, power inputs and unsupported capabilities before design generation.

## Fixed six-case evaluation

`dev_questions.stage1.0.1.json` pins six new `dev` prompts from six distinct papers: pq_0842 (hydroponic pot factorial), pq_0861 (vaccination with separate-room confounding), pq_0910 (genotypes across field gardens), pq_1057 (cell treatment and replicates), pq_1082 (within-litter weaning), pq_1185 (association study across locations). It records source and per-line hashes. Earlier prep2–4 IDs/papers and synthetic example near-twins are excluded. The owner's separately held human test is not read. These are development questions, not an independent generalization estimate.

Run one completion for each selected prompt, without repair, retry or substitution. The same predeclared bar applies: at least **4/6 canonical passes and 4/6 human semantic acceptances**. Count all six in both denominators and report the overlap. `valid` means mechanical only; `training_eligible` remains false. If stage one misses on **meaning**, investigate the larger teacher next; do not resume prompt tuning. Both bars passing still does not authorize bulk labels or the pilot. The separate minified target gate remains <=700 per answer and p95 <=640.

## Files and commands

- `contract.py`, `schema.stage1.0.1.json`: compact schema, no model IDs.
- `stage1_validate.py`: exact evidence, count and typed-name linking; expanded diagnostics.
- `PROMPT.stage1.0.1.txt`: general first-stage instructions.
- `examples/`: five synthetic source/compact/expanded triples.
- `dev_questions.stage1.0.1.json`, `INPUTS.stage1.0.1.json`: frozen dev selection and input hashes.
- `measure_tokens.py`: r3 tokenizer and chat-framing measurement, exclusive version/job-named output.
- `dry_run.py`: offline vLLM 0.33 XGrammar compile/probe gate, then six single-pass generations and canonical scoring.
- `review.py`: separate named human decisions, fixed denominators and intersection.
- `prepare.slurm`: owner-submitted 32B teacher job; no 72B run.
- `tests/test_stage1.py`: evidence, linking, examples, source provenance, score gates and no automatic semantic approval.

Local verification with pinned r3 tokenizer: 314 prompt tokens, five synthetic outputs 56–179 tokens, and selected dev teacher inputs 803–832 tokens including three teaching examples. All local token gates passed. This is not a measured output distribution for the teacher. The five example compacts pass the canonical validator; code tests do not prove vLLM decoder compatibility or semantic accuracy.

From the BioDesignGPT checkout on the cluster login node:

```bash
git pull --ff-only
conda activate /usr/local/usrapps/maize/ntanduk/biodes-gpu
mkdir -p logs
sbatch reading/stage1/prepare.slurm
```

The SLURM script uses `gpu_partners` / `short_gpu` / one `rtx_6000_pro`, 96 GB, 8 CPUs, 01:55:00, Qwen/Qwen2.5-32B-Instruct from the offline HF cache, and the pinned r3 tokenizer package. If more than one r3 package exists, set `R3_TOKENIZER_DIR` to the exact `.../hf` directory before `sbatch`. The token report must pass before grammar compilation; the grammar checks must pass before generation. Every output and both logs include stage version and job ID. A prior run directory is refused, and no file is overwritten.

Return the complete `reading_stage1_0.1_JOBID/` folder and both `logs/reading-stage1_0.1_JOBID` logs, including on failure. The `human_review_template_stage1_0.1_JOBID.json` stays unmodified; copy it to a new version/job-named decision file, fill all six decisions with reasons, and run:

```bash
python reading/stage1/review.py --run-dir PATH_TO_RUN_FOLDER --job-id JOBID \
  --decisions PATH_TO_NEW_DECISIONS_FILE --review-id review1
```

The result never marks a label or pilot authorized.

## Larger teacher cached in parallel

Candidate: [Qwen/Qwen2.5-72B-Instruct-AWQ](https://huggingface.co/Qwen/Qwen2.5-72B-Instruct-AWQ). The official checkpoint is about 41.6 GB and specifies AWQ 4-bit in `config.json`; [vLLM 0.33's quantization guide](https://docs.vllm.ai/en/v0.33.0/features/quantization/) lists AWQ support. This suggests one 96 GB GPU may suffice, but peak model+KV/runtime memory has **not** been measured, so no fit claim or GPU job is authorized. The [Qwen licence](https://huggingface.co/Qwen/Qwen2.5-72B-Instruct-AWQ/blob/main/LICENSE) permits use subject to its terms, including notices on redistribution and “Built with Qwen” or “Improved using Qwen” in related product documentation if its outputs train a model made available to others. Keep the licence with cached model artifacts.

Run this on the **login node only**, with network access. It resolves and prints a commit SHA, then downloads that exact revision to the existing HF cache. No GPU queue or new inference is used:

```bash
export HF_HOME=/gpfs_common/share01/maize/ntanduk/hf
/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python - <<'PY'
from huggingface_hub import HfApi, snapshot_download
repo = "Qwen/Qwen2.5-72B-Instruct-AWQ"
revision = HfApi().model_info(repo).sha
print("Pinned revision:", revision, flush=True)
print("Cached snapshot:", snapshot_download(repo, revision=revision), flush=True)
PY
```

Record the printed revision and snapshot path. A later GPU smoke test must verify actual vLLM 0.33 load, one-GPU peak memory, context length and structured decoding before using it as a fallback teacher.
