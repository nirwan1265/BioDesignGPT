# Prep3: four main development cases and two regressions

The owner authorized this six-question dry run after reported prep2 job
2182158 passed decoder enforcement but both generated answers failed evidence
checks. No 60-question pilot, training, app change or deployment is authorized.
The raw prep2 folder was not available on origin/main when this preparation was
written. Its reported failures motivated the changes below; this is not an
independent reanalysis of that run. See [PREP2_REVIEW.md](PREP2_REVIEW.md).

Canonical reading 0.1.3, xgrammar-r2, normalization rules, codec and validators
are unchanged. Historical `pilot/` and `pilot_v013/` scripts, prompts and outputs
are unchanged. Prep3 has a new directory, manifest, prompt and output prefix.

## Selection and interpretation

Only `training/paper_questions/splits/dev.jsonl` was read for selection.
No teacher labels, paper methods, protected split or fresh human test was read.
The pinned source SHA256 is
`4625d9d9b48e1010dc211a772af32ac576abff1a0d8e75dea920de1e721e8232`.
The selection manifest records the source file, line number, exact line hash,
prompt hash, paper, group and selection reason for every question.

| Group | Question | Structure |
|---|---|---|
| Main | pq_0113 | Crossed orchard and storage factors, with sampling over storage time |
| Main | pq_0358 | Repeated samples from animal subjects across age groups |
| Main | pq_0733 | Observational matched case-control pairs within farms |
| Main | pq_0809 | Explicit numeric dose series with multiple tissues and one assay |
| Regression | pq_0066 | Previously failed cage/bird independent-replication question |
| Regression | pq_1486 | Previously failed genetic-descendant and assay-replication question |

Selection was manual and purposive, before any prep3 generation: one distinct
paper for each of crossed factors over time, repeated subjects, observational
matching and numeric dose series. Those structures differ from both teaching
examples. The original two remain regression checks because the examples are
structurally close to them. This is a small development diagnostic, not a fresh
or representative accuracy test. Do not replace failed cases or tune examples
after seeing their outputs and still describe them as an independent check.

The four main questions run first. Reports have separate `groups.main` and
`groups.regression`; the denominators remain four and two even on partial runs.
There is no pooled score that lets regression successes hide main-case failures.
Semantic correctness remains pending human review; automatic validity is never
reported as semantic accuracy.

## Prompt and teaching examples

The rewritten prompt emphasizes exact case-sensitive evidence, occurrence numbers
or longer unique quotes, count meaning and denominators, requests, allocation
units, sampling occasions and consequential missing information. Unknowns stay
unknown; `implied` is for supported interpretations, not guessed values.

Two hand-authored teaching examples replace the old pair for this run only:

- `tank_allocation`: request about independent n, explicitly assigned tanks,
  fish nested within tanks, per-treatment/per-tank counts, one sampling occasion,
  repeated quotes with occurrence numbers, and unknown treatment names.
- `material_assays`: genetic-material grouping, incomplete descendant levels,
  exact evidence even when the normalized factor label differs, assay-specific
  counts and sampling-stage links, and missing replicate denominators. No
  allocation, F1, line count or per-material denominator is invented.

Each has source, compact and full records. The full records come from unchanged
expansion/validation, and canonical compaction returns the stored compact form.
The two examples are public development material, not accepted teacher labels
or independent test cases. Their completeness and implied facts remain visible
for review. They are included in token measurements alongside the original twelve
fixtures. Only these two examples and the current question enter each teacher
context; other evaluation questions and their answers never enter that context.

## Token policy and gates

- Keep `disable_any_whitespace: False` and the existing decoder profile/settings.
- Keep a teacher cap of **1,536 generated tokens**, 8,192 context tokens, and the
  existing teacher input budgets. The student prompt limit remains 512 r3 tokens.
- Parse raw JSON strictly. Preserve the original answer and teacher token IDs.
  No fence stripping, key repair, duplicate-key removal, truncation, reordering,
  semantic correction or retry is allowed.
- For schema-valid output, measure both raw and minified JSON using the pinned
  r3 tokenizer. Minification uses the existing serializer, keeps key order and
  string contents, and does not change fields or resolve any invalid evidence.
- The teacher target-size gate is **minified <=700 tokens per answer** and
  **minified p95 <=640 separately within each group**. With four/two cases, this
  nearest-rank p95 equals that group's maximum; it is a conservative size check,
  not an estimated population percentile. Invalid or missing outputs cannot
  disappear from the acceptance denominator.
- Raw teacher lengths remain reported. Compact target size does **not** show that
  a 1.5B student fits the live 700-generated-token limit, latency or hosting
  budget. Serving-mode student evaluation remains separate work.

The existing 617 decoder probes (610 enforcement and seven documented narrowing
checks), three token-mask checks and two mandatory duplicate-rejection checks
remain required before generation. Each question then receives one completion.
Validation failures are retained and the next scheduled question runs once;
a generation exception stops the run, preserving completed results and the
failed attempt, without retrying or pretending unattempted cases passed.

`technical_pass` requires both groups to pass their checks. Even a technical pass
leaves human review pending and `pilot_authorized: false`.

## Files

| File | Purpose |
|---|---|
| `PROMPT.v0.1.3.prep3.txt` | New instruction prompt; older prompts unchanged |
| `dev_questions.v0.1.3.prep3.json` | Fixed six-question selection, roles, rules and source hashes |
| `examples/*.v0.1.3.prep3.{source,compact,full}.json` | Two hand-authored teaching examples |
| `INPUTS.v0.1.3.prep3.json` | Hashes of prep3 code, prompt, selection, SLURM and examples |
| `support_prep3.py` | Prep3 inputs, naming, examples, context construction and hash checks; reuses frozen helpers |
| `verify_selection.py` | Explicit dev-file-only provenance check, with no split discovery |
| `measure_tokens_prep3.py` | Offline pinned-tokenizer measurement of prompt, framing, 14 examples and six dev inputs |
| `dry_run_prep3.py` | Same decoder gate, minified target-size scoring, six single passes and separate group summaries |
| `prepare.slurm` | Owner-submitted offline job; unchanged resources and environment |
| `../tests/test_prep3.py` | Tests for selection isolation, evidence, size policy, grouping, no retries and partial failures |
| `PREP2_REVIEW.md` | Honest status of the pending raw prep2 review |

## Local verification

**169 tests passed**, with no skips; the new SLURM script passed `bash -n`.
The six selected prompts were verified against the explicit dev source file.
Pinned-r3 tokenization passed with **451 prompt tokens**, **495/615 tokens** for
the teaching examples, and all fourteen example training sequences below 2,048.
See [the exact token report](../reports/tokens_v0.1.3_prep3_local_r0r5rmkt_final.json).
This is software/tokenizer verification, not teacher inference. No new GPU job,
vLLM execution or six-question model result is claimed.

## Exact commands

On the cluster login node, from the BioDesignGPT checkout:

```bash
git pull --ff-only
conda activate /usr/local/usrapps/maize/ntanduk/biodes-gpu
python reading/pilot_prep3/verify_selection.py
mkdir -p logs
sbatch reading/pilot_prep3/prepare.slurm
```

The provenance command must print `verified: true` and `questions: 6`.
Use the existing `R3_TOKENIZER_DIR` override if the package selector finds more
than one matching package. The same `READING_OUT_ROOT` override is supported.
No new environment installation or internet access is needed on compute nodes.

Resources remain gpu_partners / short_gpu / rtx_6000_pro:1, 96G, 8 CPUs,
01:55:00; conda Python is `/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python`,
with offline HF cache `/gpfs_common/share01/maize/ntanduk/hf` and the existing
Qwen/Qwen2.5-32B-Instruct teacher. Only the owner submits sbatch.

## What to return and review

Return the whole new run folder and both logs, including failures:

```text
/gpfs_common/share01/maize/ntanduk/reading_runs/reading_prep_v0.1.3_prep3_JOBID/
logs/reading-prep_v0.1.3_prep3_JOBID.out
logs/reading-prep_v0.1.3_prep3_JOBID.err
```

Every generated filename contains version, prep version and job ID. Existing
run directories/files are refused, and the job is not requeued automatically.

Expected technical completion: tokens and enforcement report `passed: true`,
six result/raw pairs, `groups.main.expected: 4`, `groups.regression.expected: 2`,
and separate validity/size results. Both groups must pass for
`technical_pass_human_review_pending`. OOM, timeout or a missing final report
means incomplete, not passed.

Nirwan remains the primary human reviewer. Review all six full answers against
their questions, including technically valid answers: entities and roles,
allocation/observation relationships, evidence and occurrences, count meaning
and scope, sampling occasions, completeness and missing/unsupported requests.
Record accept/correct/unresolved decisions and each review-flag decision in a
separate version-and-job-named review file; never edit machine outputs. Judge
prep3 mainly on the four structurally different cases, with the two old cases
reported as regressions. No success starts the 60-question pilot automatically.
