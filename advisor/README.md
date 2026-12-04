# BioCore advisor (test)

BioCore's first job is to answer "how could I run this study?" from what published studies did, before any
layout, simulation or analysis. This folder tests that on the screened paper corpus
(`training/corpus`, 33,449 candidate papers with methods text on the cluster).

How an answer is made:

1. **Search** (`retrieve.py`): BM25 over the papers (title, the screen's organism and comparison words, the
   methods text), then the best methods passages (~1,000 characters, cut at sentence ends) of the top papers.
   No model and no embeddings: what is retrieved is reproducible and every passage is the paper's own text.
2. **Answer** (`answer.py`): the pinned 72B teacher (Qwen2.5-72B-Instruct-AWQ, 698703e) gets the question and
   the numbered passages and returns, under a JSON schema:
   - **published**: what the studies did (material, treatments, setting, layout, measurements, population,
     sample sizes), each with a quote copied from one passage;
   - **options**: designs to consider, each marked *published* (a cited passage did it) or *suggestion*
     (BioCore's idea);
   - **decide**: what the researcher must still settle.
3. **Checks** (code, never repairs): a quote that is not word for word in its passage is dropped and listed; an
   option marked published without a shown passage becomes a suggestion; names that look like line or strain codes
   (letters and digits) found in no passage and not in the question are flagged.
4. **Review**: `report.md` to read, `review.tsv` to mark each answer useful or not and each citation supports
   or not. That decides whether the answers are worth building into the app.

## Run (cluster)

```bash
cd /share/maize/ntanduk/BioDesignGPT && git fetch origin && git reset --hard origin/main
BASE=/gpfs_common/share01/maize/ntanduk
PY=/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python
# 1. the index, once, on the login node (CPU, reads the methods texts; prints progress every 2,000 papers)
MANIFEST=$(ls -d $BASE/corpus/corpus_v1_*/manifest.jsonl | tail -1)
nice $PY advisor/retrieve.py build --manifest $MANIFEST --candidates corpus_runs/candidates_v1/candidates.jsonl.gz --out $BASE/advisor_index/corpus_v1
$PY advisor/retrieve.py search --index $BASE/advisor_index/corpus_v1 "maize low nitrogen field split plot"
# 2. answers: pipeline check first, then your questions
QUESTIONS=advisor/questions/smoke.txt sbatch --exclude=gpu42 advisor/answer.slurm
QUESTIONS=advisor/questions/maize_nitrogen.txt sbatch --exclude=gpu42 advisor/answer.slurm
```

Outputs: `$BASE/advisor_runs/advisor_<questions>_<job>/` with `report.md`, `review.tsv`, `answers.jsonl`,
`summary.json`, and `passages.jsonl` (the full passages shown, kept on the cluster). Copy `report.md`,
`review.tsv` and `summary.json` into `advisor/runs/` to share them; the passages stay on the cluster.

Tests: `python -m unittest discover -s advisor/tests`.
