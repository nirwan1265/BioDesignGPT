# Pilot preparation: reading 0.1.2, prep1

Only token measurement, schema compilation/enforcement checks, and **two dev
answers** are authorized. The owner submits the job. This code contains no
60-question loop, training, deployment, downloads or git pushes. It does not
read any split at runtime; the two selected dev prompts are committed here.
The frozen 0.1.2 schema and annotation conventions are unchanged.

| File | Purpose |
|---|---|
| `measure_pilot_tokens.py` | Checks the r3 tokenizer/config/template hashes, measures the current prompt, real chat framing, all 12 fixtures and the two dev inputs; checks the agreed budgets |
| `dry_run.py` | Requires a passed, unchanged token report; uses the vLLM 0.33 XGrammar backend to compile/probe the full schema, then conditionally generates exactly two dev answers |
| `schema_probes.py` | 612 deterministic witnesses/counterexamples, checked independently with JSON Schema; includes every union branch, reference, pattern, enum and other contract constraints |
| `pilot_support.py` | Explicit fixture loading, version/run naming, exclusive writes, hashes, chat counts and offline tokenizer helpers |
| `prepare.slurm` | Runs those two steps in order, stopping on failure, with the requested cluster resources |
| `dev_questions.v0.1.2.prep1.json` | Question text, IDs, selection reasons, source-dev-file hash and individual prompt hashes; no labels or paper-method context |
| `tokenizer.v0.1.2.prep1.json` | Retains the original r3 tokenizer/config hashes and pins the chat template from the same r3 revision |
| `../tests/test_pilot_preparation.py` | Local tests of gate failures, counts, probe expectations, immutable outputs, raw parsing and pending human review; no GPU inference |

The chosen questions are **dev `pq_0066`** (birds, replicate cages and one sampled
bird per cage) and **dev `pq_1486`** (maize crosses, selfed/backcross descendants,
different replication for WGBS and RNA-seq). These question families stay in
development, including the eventual 60-question sample. The teacher receives
only the question plus the proposed instruction text and two public worked
examples: `nested_repeated_units` and `sorghum_explicit_selfing`. It receives
no `expected_spec`, paper methods or old intent label. One pass per question is
enough for this compatibility dry run; the later two-pass pilot is separate.

## Local verification

127 software tests passed, with no skips, and `bash -n prepare.slurm` passed.
The separate local token smoke test used the pinned r3 tokenizer, config and
chat template with Transformers 5.24.1/tokenizers 0.23.3: **460 prompt tokens**,
**89–509 compact output tokens**, **15 training-framing tokens**, and
**580–1,012 total training tokens** across the twelve fixtures. All token gates
passed. Exact counts, input hashes and environment versions are in the committed
[JSON report](../reports/tokens_v0.1.2_prep1_local_EppfTuyW.json) and
[CSV table](../reports/tokens_v0.1.2_prep1_local_EppfTuyW.csv).

This was a tokenizer-only run on the Mac. No teacher weights, vLLM runtime,
XGrammar matcher or SLURM job ran locally. The 612 probe expectations were
checked with JSON Schema, not claimed to pass a decoder. Cluster remeasurement
and enforcement checks remain required.

## Run on the cluster

On the login node, **from your existing BioDesignGPT checkout**:

```bash
git pull --ff-only
conda activate /usr/local/usrapps/maize/ntanduk/biodes-gpu
mkdir -p logs
python -c 'import importlib.metadata as m; print({n: m.version(n) for n in ["vllm", "xgrammar", "transformers", "tokenizers", "jsonschema", "jinja2"]})'
sbatch reading/pilot/prepare.slurm
```

Record the job ID printed by `sbatch`. No shell helper submits another job.
The script uses `/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python`,
`gpu_partners`, `short_gpu`, `rtx_6000_pro:1`, 8 CPUs, 96G RAM, and 01:55:00.
`HF_HOME=/gpfs_common/share01/maize/ntanduk/hf` and all Hugging Face offline
flags are set before model imports. The cached teacher is
`Qwen/Qwen2.5-32B-Instruct`; its resolved snapshot revision and config/tokenizer
hashes are recorded. Nothing installs or updates the shared environment.
Missing dependencies or a vLLM version outside 0.33.x must be resolved on the
login node before retrying; return the failure rather than changing versions
blindly. The pinned r3 config requires a compatible Transformers version; the
local token smoke test used Transformers 5.24.1, not a required cluster upgrade.

Tokenizer discovery checks only:
`/gpfs_common/share01/maize/ntanduk/intent_pack/biodes-intent-1.5b-r3_*/hf/`.
Exactly one package must match all three pinned files. A missing/mismatched
file or several matching packages produces a failure report with candidate
paths and actual/expected hashes. For multiple matching packages, choose one
explicitly and submit a **new job**:

```bash
R3_TOKENIZER_DIR=/gpfs_common/share01/maize/ntanduk/intent_pack/biodes-intent-1.5b-r3_PACKAGE_JOB_ID/hf \
  sbatch reading/pilot/prepare.slurm
```

Replace `PACKAGE_JOB_ID` with the existing package's ID. Do not edit the manifest
to make a differing tokenizer pass. The actual loaded chat template must match
the pinned template too; there is no assumed/default ChatML framing.

For token measurement alone (no GPU or model weights), the same executable can
be run on the login node if local policy permits CPU work there:

```bash
python reading/pilot/measure_pilot_tokens.py \
  --pack-root /gpfs_common/share01/maize/ntanduk/intent_pack \
  --out-root /gpfs_common/share01/maize/ntanduk/reading_runs \
  --run-id "local_$(date -u +%Y%m%dT%H%M%SZ)_$$"
```

The SLURM job always repeats measurement under its own job ID before checking
the decoder. A failed or partial run cannot be resumed into existing outputs.

## What happens and what passes

1. **Token gate:** `tokens_...json` has `passed: true`, all hashes match, and all
   named budgets pass: system <=512, fixture question <=384, compact answer
   <=1,024, training framing <=64, total training chat <=2,048; fixture output
   p95 <=640 and every output <=700. Both dev questions must fit <=384 student
   tokens. Counts include the actual chat template, assistant prefix and training
   stop framing. Compact/full JSON is minified consistently. These twelve
   fixtures are a size check, not an estimate of pilot/model accuracy.
2. **Teacher input gate:** teacher-native token counts are recorded separately
   from r3 counts. Instructions plus two worked examples <=5,000, question
   <=512, and rendered input plus 1,536 output allowance <=8,192. No truncation.
3. **Decoder gate:** the exact frozen schema must compile; every one of the 612
   probe expectations and all three next-token-mask checks must pass. The probe
   suite covers 23 `oneOf` nodes (both branches), 125 references and 14 patterns,
   plus closed objects, types, required fields, enums, lengths, bounds and
   `uniqueItems`. It tests the real vLLM backend before loading teacher weights.
   A string is accepted only if EOS is accepted after it, not merely because it
   is a valid prefix. The full schema is used for all 12 fixture probes and six
   additional full-record cases; isolated subschemas are diagnostic probes only.
   Python warnings are recorded; native compiler warnings remain in SLURM logs.
4. **Two-answer gate:** only after the prior gates pass, generate one answer per
   committed dev question, greedy, seed 1265, max 1,536 teacher output tokens.
   Preserve raw text, token IDs, finish/stop reason, elapsed time, expanded
   canonical reading and full validation report. Invalid JSON, fenced prose,
   duplicated keys, bad evidence, truncation or over-budget results fail. The
   two raw answers are also counted with r3: each <=700 and nearest-rank p95
   <=640 (with two answers this means both <=640). No silent minification of raw
   answers to claim serving fit; the minified count is reported separately.
5. **Human acceptance:** `technical_pass: true` and exit 0 mean the automated
   checks passed. The report still says `technical_pass_human_review_pending`
   and `pilot_authorized: false`. Nirwan reviews **both complete readings**;
   every review flag needs explicit sign-off, including implied numbers and
   unsupported numeric notation. Even a reading without flags needs a semantic
   check. Format/evidence validity alone is not correct scientific interpretation.

Nonzero exit means stop and return the report/logs. Missing final output after
timeout/OOM is a failed/incomplete run, never a pass. Any compiler failure,
backend-declared unsupported feature or probe mismatch blocks generation.
There is no backend fallback, relaxed schema or automatic approval path.

**Known compatibility risk:** the published vLLM 0.33 XGrammar backend declares
`uniqueItems` unsupported, and the ambiguity schema uses it. This job may stop
there. That is a useful diagnostic result, not a reason to remove uniqueness.
If it fails, return the artifacts so we can propose an equivalent, separately
versioned decoder representation or another explicitly tested backend. The
canonical contract stays frozen. Neither JSON Schema tests nor matching fixtures
alone establish decoder support or complete equivalence for every possible JSON.

The implementation follows the tagged [vLLM 0.33 structured-output API](https://docs.vllm.ai/en/v0.33.0/features/structured_outputs/)
and its [XGrammar backend implementation](https://github.com/vllm-project/vllm/blob/v0.33.0/vllm/v1/structured_output/backend_xgrammar.py).
This compatibility-sensitive adapter deliberately rejects other vLLM minor
versions rather than guessing their internal APIs.

## Return these files

For job `123456`, the default directory is:

```text
/gpfs_common/share01/maize/ntanduk/reading_runs/reading_prep_v0.1.2_prep1_123456/
```

Every artifact filename contains `v0.1.2_prep1_123456`: token JSON/CSV,
dry-run reservation/final report, teacher inputs, enforcement diagnostics,
and (only if generation ran) `pq_0066` / `pq_1486` raw text and result JSON.
Every report is created exclusively. SLURM logs use the same version/job naming
and append mode to prevent truncating an existing log; automatic requeue is off.

Copy the **whole run directory**, plus these two checkout-relative logs, to the
Mac without replacing any earlier run:

```text
logs/reading-prep_v0.1.2_prep1_123456.out
logs/reading-prep_v0.1.2_prep1_123456.err
```

Send the job ID, all those files (including failed-run reports), and your review
notes for each generated reading: accept / correct / unresolved, the reason,
and explicit decisions on every flag. Keep machine outputs unchanged; save
review notes separately with version, job ID and a new review ID. If the job
stops before generation, no question review is needed yet. No cluster git push
is required. The 60-question pilot waits for both technical checks, your review,
and separate authorization.

## Second reviewer

Still **unassigned**. A labmate/postdoc with experimental-design experience who
can assess unit nesting, breeding origins and count denominators is a suitable
candidate; familiarity with animal breeding helps the mouse cases. They should
review the 12 cases independently before seeing the primary review, then discuss
differences. Reserve 1.5–2 hours plus 0.5–1 hour for reconciliation. Claude can
audit software and help identify issues, but does not fill the independent human
reviewer role. The owner names someone before the 12 double reviews; nobody is
contacted or assigned by this code.
