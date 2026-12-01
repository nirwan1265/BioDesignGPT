# Reading 0.1.3: XGrammar r1 dry run

This is the versioned response to the owner's report from job **2174509**:
604/612 probes and 3/3 masks passed, but generation correctly did not start.
The original `pilot/` and frozen 0.1.2 files are preserved. Use this folder for
the next run. No 60-question pilot, training or deployment is started here.

## What changed

- Canonical compact/full **0.1.3** keep the previous facts and numeric rules.
  The slash-prefix path regex is now `^/[\s\S]*$`, covering complete paths and
  newline characters. Ambiguity `required` and `properties` orders match.
- `decoder_profile.py` derives the separately versioned **xgrammar-r1** decoder
  schema. All 23 `oneOf` unions become `anyOf` only after a disjoint-type proof.
  Overlapping branches block derivation, including integer versus number.
- Only alternatives-array `uniqueItems` is deferred. It remains in both
  canonical schemas and is a mandatory **hard rejection** after generation.
  Duplicate answers remain failed outputs; no repair, deduplication or retry.
- Witnesses, public few-shot examples and fixture probes use `properties` order.
  Canonical JSON can still have any key order. Raw generated answers are never
  reordered or cleaned up to pass validation.
- Reports distinguish **617 decoder probes**, **3 mask probes**, and **2 mandatory
  post-generation counterexamples**. Duplicate acceptance is recorded with
  `decoder_enforced: false`, never counted as passing decoder enforcement.
  Both schema hashes, the profile hash and transformation audit are recorded.

The decoder schema is deliberately less restrictive only for the one documented
uniqueness check. All other unexpected unsupported features or probe failures
still block generation. Canonical validity and human review remain authoritative.

Local verification: **145 tests passed**, with no skips, and the SLURM script
passes `bash -n`. Pinned-r3 token measurement also passed: 460 prompt tokens and
89–509 compact tokens across the twelve fixtures. The exact report is
[tokens_v0.1.3_prep1_local_DfabebkW.json](../reports/tokens_v0.1.3_prep1_local_DfabebkW.json).
No vLLM inference, XGrammar runtime check or cluster job was run locally; the
new decoder must pass the actual cluster gate before generating answers.

| File | Purpose |
|---|---|
| `prepare.slurm` | One offline GPU job: measure tokens, check decoder and mandatory rejection paths, then conditionally generate two dev answers |
| `measure_pilot_tokens_v013.py` | R3 hashes, prompt, actual chat framing, twelve upgraded fixtures and token-budget checks |
| `pilot_support_v013.py` | Isolated 0.1.3 settings, immutable artifact names, contract/profile verification and fixture/message preparation |
| `decoder_profile.py` | Deterministic projection, union-disjointness proof, exact deferred-constraint allowlist and pre-generation key ordering |
| `schema_probes_v013.py` | Witnesses in properties order; full-schema and feature-specific probes, including slash-path edge cases |
| `dry_run_v013.py` | Actual vLLM 0.33/XGrammar checks, strict canonical post-validation and pending human review |
| `../DECODER.v0.1.3.xgrammar-r1.json` | Both schema hashes plus the exact transformation/deferred-check policy |
| `../CONTRACT.v0.1.3.json`, `../ANNOTATION.v0.1.3.md` | Frozen versioned contract and its annotation/acceptance rules |
| `../tests/test_v013.py` | Regression tests for the projection, ordering, compatibility and actual rejection pipeline |

The two dev questions and R3 tokenizer manifest are reused read-only from
`../pilot/`: **pq_0066** (birds/cages/replicates) and **pq_1486** (maize crosses,
selfed descendants and assay replication). No new questions, labels or test
splits are accessed. The twelve public fixtures are upgraded in memory; their
stored originals are unchanged. No output is written over an earlier run.

## Exact cluster commands

On the login node, from the existing BioDesignGPT checkout:

```bash
git pull --ff-only
conda activate /usr/local/usrapps/maize/ntanduk/biodes-gpu
mkdir -p logs
sbatch reading/pilot_v013/prepare.slurm
```

Use a **new job ID**. Do not requeue job 2174509 or reuse its output directory.
If the previous run needed `R3_TOKENIZER_DIR` or `READING_OUT_ROOT`, supply the
same overrides on the new `sbatch` command. For example, after replacing
`PACKAGE_JOB_ID` with the existing model package's actual ID:

```bash
R3_TOKENIZER_DIR=/gpfs_common/share01/maize/ntanduk/intent_pack/biodes-intent-1.5b-r3_PACKAGE_JOB_ID/hf \
  sbatch reading/pilot_v013/prepare.slurm
```

Resources are unchanged: gpu_partners / short_gpu / rtx_6000_pro:1, 96G RAM,
8 CPUs, 01:55:00. Python is fixed to the supplied biodes-gpu environment;
HF_HOME is `/gpfs_common/share01/maize/ntanduk/hf` with offline flags. The teacher
is the cached Qwen/Qwen2.5-32B-Instruct. No downloads, environment installs,
cluster pushes or automatic next jobs occur. vLLM must be 0.33.x; the installed
XGrammar version is recorded and its behavior is tested, not assumed.

## Pass and stop conditions

1. `tokens_...json`: `passed: true`, pinned tokenizer/config/template match, and
   the original token budgets pass. Every source/script/profile hash is checked
   again before decoder work. The teacher's native input budgets are also checked.
2. `enforcement_...json`: `passed: true`, all 617 decoder probes and 3 mask probes
   pass, both post-generation counterexamples have `post_generation_rejected:
   true`, and the **derived** decoder has no backend-declared unsupported feature.
   The canonical schema's unsupported uniqueness feature is reported separately;
   its deliberate deferral is documented, not hidden or silently ignored.
3. Only then generate exactly one answer to each selected question, with the
   derived schema in `StructuredOutputsParams`. Preserve raw output/token IDs,
   finish reason, runtime and canonical validation results. Both outputs must
   finish normally, fit the budgets and validate. Any duplicate alternatives or
   other canonical failure makes the two-question technical gate fail.
4. `dryrun_...json` may report `technical_pass_human_review_pending`. That is
   **not** authorization for the 60-question pilot. Review both answers and
   sign off on every flag. `valid: true` alone does not establish correct study
   interpretation. Human review and separate pilot authorization are still needed.

No truncated/invalid output is repaired or silently regenerated. A missing final
report after OOM/timeout is an incomplete run, not a pass. Stop and return any
failure, including unexpected warnings/unsupported features. A different decoder
projection would require another explicit version and review.

Default outputs for a new job `JOBID`:

```text
/gpfs_common/share01/maize/ntanduk/reading_runs/reading_prep_v0.1.3_prep1_JOBID/
logs/reading-prep_v0.1.3_prep1_JOBID.out
logs/reading-prep_v0.1.3_prep1_JOBID.err
```

Copy the **whole run folder and both logs** back to the Mac, even for a failure.
If generation ran, send your accept/correct/unresolved notes for each answer and
explicit decisions on every review flag, separately from immutable machine files.
All filenames include version and job ID; existing directories/files are refused.

The second human reviewer remains unassigned. A labmate/postdoc experienced with
experimental units and breeding schemes is suitable. Name them before the twelve
double reviews; no second reviewer is required just to run this technical check.
