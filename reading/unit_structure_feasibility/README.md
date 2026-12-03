# Test-only structural extraction feasibility

**Completed test, failed meaning gates.** Job `2272677` had 23/24 final mechanically valid answers, but only 9/24 were both mechanically and meaning-correct (bar 21/24), and two challenge answers invented relations (bar zero). The attributed review is a delegated AI review. See [current status](../STATUS.md). The setup below is preserved as the historical test protocol. This was a small, extraction-only comparison for the pinned Qwen2.5-72B-Instruct-AWQ teacher (revision `698703eae6604af048a3d2f509995dc302088217`). It does not change the frozen stage-one 0.5 contract, Biodes, BioCore, unit derivation, student training, or the live app. The 60-question pilot missed its predeclared 12/15 meaning gate, so bulk labelling remains stopped. Owner approval is required before any GPU submission.

## Test scope and fixed decision rule

The model writes factors and typed structural relations only: `assigned_to`, physical `inside`, shared-donor `source_from`, `pooled_into` with an evidenced count if stated, and `measured_at` for repeated occasions on the same subject. It writes no experimental/observation role. This test does **not** derive independent n. Every relation must cite an exact source substring. The validator checks JSON, exact evidence, declared endpoints, relation shape, duplicates and cycles; a named reviewer decides whether the relation is scientifically supported and whether *all* relations and factors were captured. A mechanically valid answer is never an automatic semantic pass.

The [selection](questions.json) was fixed before any generation: 24 unused `dev`/`dev2` questions from 24 distinct papers, including four pooling, four shared-source, four repeated-subject challenges and twelve broad controls. It records source and line hashes, prompt hashes, prior-selection hashes, exclusion counts and the manual prompt-only curation rule. It excludes every previously selected development/pilot ID and paper. No protected test split, owner-hidden test, legacy expected_spec, saved answer or pilot output is used for the selection or examples. The three [examples](examples/) are synthetic.

One first pass per question; only a mechanical failure receives one full feedback replacement using fixed, question-independent guidance. No answer repair, cherry-picking or extra retry. Report first-pass/final mechanical validity, pending evidence, output tokens, every raw attempt and all feedback. Review every final answer against the question, including mechanical failures. A pass requires **at least 21/24** final answers to be mechanically valid *and* have every supported relation captured correctly with no factor missing, plus **zero invented relations among the 12 challenges**. Reviewers mark `all_relations_correct` false for any wrong or omitted required relation. They mark `factors_complete` true only when every relevant factor and every stated named level or level count is represented without invention. The reviewer must record a reason for every case. A delegated AI reviewer is labelled as such and is not owner sign-off. No test outcome authorizes app changes or bulk labelling; a pass only opens a discussion of structural pre-fill.

## Files

- `questions.json`: pinned development questions and provenance.
- `schema.json`, `PROMPT.txt`: test-only output format and instructions.
- `examples/`: three synthetic source/answer pairs.
- `feasibility_validate.py`: mechanical evidence and structural checks.
- `support.py`, `INPUTS.json`: input/hash, source and exclusive-output controls.
- `run.py`, `prepare.slurm`: offline pinned-teacher run, decoder gate, one retry, logs and review template.
- `review.py`: attributed 24-case rubric and predeclared bars.
- `tests/test_feasibility.py`: local synthetic and selection checks.

## After owner approval, cluster commands

From the BioDesignGPT root on the login node:

```bash
git pull --ff-only
mkdir -p logs
sbatch reading/unit_structure_feasibility/prepare.slurm
```

If more than one r3 tokenizer package directory exists, set `R3_TOKENIZER_DIR` through `sbatch --export=ALL,R3_TOKENIZER_DIR=/gpfs_common/share01/maize/ntanduk/intent_pack/<exact-r3-package>/hf ...`. The script hashes `tokenizer.json`, `tokenizer_config.json` and `chat_template.jinja` against the pinned r3 manifest, compiles and probes the XGrammar schema before model load, and writes every artifact with test version and job ID using exclusive creation. Return the whole `reading_unit_structure_feasibility_1_JOBID/` folder and `logs/reading-unit-feasibility_JOBID.{out,err}`. Fill the generated `review_template_...json` with an attributed decision on each answer, then run:

```bash
 python reading/unit_structure_feasibility/review.py --run-dir /path/to/reading_unit_structure_feasibility_1_JOBID --job-id JOBID --decisions /path/to/filled_review.json --review-id review1
```

The `sbatch` command above is documentation for later use; **do not submit it yet**.
