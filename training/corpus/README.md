# Paper corpus for teacher labelling

The harvested methods sections (`~/evidence_search` from `data-raw/evidence/search_papers.R`, about 41k papers
across 30 searches, plus the older `design/evidence` folders) are raw text. Before the teacher writes training
examples from them they are deduplicated, held-out papers are removed, and each paper is screened for whether
it describes a designed experiment at all. The texts themselves are a local cache and are never committed;
only scripts, counts and IDs live in the repository.

| step | script | where | output |
|---|---|---|---|
| 1. manifest | `prepare_corpus.py` | login node, CPU, a few minutes | `corpus_v1_<stamp>/manifest.jsonl`, `excluded.tsv`, `report.json` |
| 2. screen a sample | `relevance.py` via `relevance.slurm` with `LIMIT=300` | one GPU | `corpus_runs/corpus_relevance_sample300_<job>/` |
| 3. screen everything | same, `SHARD=K/N` | N GPU jobs | `corpus_relevance_shardKofN_<job>/` |

What each step guarantees:

- **One row per paper** (PMCID), with every search topic it was found under. If a paper was saved more than once,
  the longest copy is used.
- **Held-out papers are excluded**: any PMCID or DOI in `training/paper_questions/splits/dev*` or `test*`, plus any
  `--exclude-ids` file (put the PMCIDs behind your private test set there if it was written from papers).
  Papers already used for training questions are kept and flagged `already_used_for_training_questions`.
- **Length and exact duplicates are flagged, not edited** (`short_text` under 800 characters, `long_text` over
  60,000, `same_text_as_PMC…`). Flagged rows are skipped by the relevance screen.
- **The relevance screen is one constrained pass** with the pinned teacher (Qwen2.5-72B-Instruct-AWQ,
  revision 698703e). The model returns `designed_experiment`, the exact `organism` words and the exact
  `comparison` words; the two quotes are checked against the text the model saw and failures are recorded,
  never repaired.

## Run

On the login node (copy `~/evidence_search` from the Mac to `$BASE/evidence_search` first):

```bash
cd /gpfs_common/share01/maize/ntanduk/BioDesignGPT
BASE=/gpfs_common/share01/maize/ntanduk
OUT=$BASE/corpus/corpus_v1_$(date +%Y%m%d_%H%M)
/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python training/corpus/prepare_corpus.py \
  --root $BASE/evidence_search --root $BASE/design/evidence \
  --splits training/paper_questions/splits --batches training/paper_questions/batches --out $OUT
cat $OUT/report.json
MANIFEST=$OUT/manifest.jsonl LIMIT=300 sbatch --exclude=gpu42 training/corpus/relevance.slurm
```

Review the 300-paper sample (precision of `designed_experiment`, quote verification rate, papers per second)
before running the shards. Tests: `python -m unittest discover -s training/corpus/tests`.

## After screening: merge

`merge_relevance.py` checks that shards 0..N-1 are all present once, screened the same manifest with the same
prompt and teacher, and share no paper; then writes `candidates.jsonl.gz` (papers the teacher called a designed
experiment) and `summary.json` (counts by search topic). With `--draw N --per-topic-cap C --seed S --manifest M
--skip-used` it also writes a topic-balanced draw of PMCIDs for teacher labelling, leaving out papers already used
for training questions. Run the draw on the cluster, where the manifest is.

Screen of 2026-12-02 (`corpus_runs/candidates_v1`): 41,950 papers screened, 33,449 candidates, 8,416 not
experiments, 85 invalid (output hit the 200-token cap). From a 25-paper spot check of the sample run, about 80%
of candidates are real designed experiments; the rest (extraction chemistry, method comparisons, prediction
models) are left for the teacher reading and validator to reject.
