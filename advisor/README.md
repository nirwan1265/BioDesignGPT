# BioCore advisor (test)

BioCore's first job is to answer "how could I run this study?" from what published studies did, before any
layout, simulation or analysis. This folder tests that on the screened paper corpus
(`training/corpus`, 33,449 candidate papers with methods text on the cluster).

How an answer is made (advisor_v2, after the smoke run 2315477 let in off-topic papers and facts):

0. **Read the question**: the 72B turns it into search words: organism names, factors, traits.
1. **Search** (`retrieve.py`): BM25 over the papers (title, the screen's organism and comparison words, the
   methods text, lightly stemmed), keeping only papers that name the organism (any of its names) and each factor's
   most specific word; then the best methods passages (~1,000 characters, cut at sentence ends). Every passage is
   the paper's own text.
1b. **Relevance judge**: the 72B marks each of the 20 retrieved papers yes / partly / no for the question (same
   organism and same factor or trait); only yes, then partly, papers (up to 8) go into the answer. The verdicts
   and reasons are in the report.
2. **Answer** (`answer.py`): the pinned 72B teacher (Qwen2.5-72B-Instruct-AWQ, 698703e) gets the question and
   the numbered passages and returns, under a JSON schema:
   - **published**: what the studies did (material, treatments, setting, layout, measurements, population,
     sample sizes), each with a quote copied from one passage;
   - **options**: designs to consider, each marked *published* (a cited passage did it) or *suggestion*
     (BioCore's idea);
   - **decide**: what the researcher must still settle.
3. **Checks**, all listed in the report: a quote not word for word in its passage or the paper's title is
   dropped (code); the 72B judges each kept fact (does the quote state it; is it from work on the question's factor
   or trait) and drops those that fail; it judges each option marked published (did the cited study use it; for
   the question's factor) and turns those that fail into suggestions with the reason; line- or strain-like codes
   (a capital, letters and digits) found in no passage and not in the question are flagged (code).
4. **Review**: `report.md` to read, `review.tsv` to mark each answer useful or not and each citation supports
   or not. That decides whether the answers are worth building into the app.

## Run (cluster)

```bash
cd /share/maize/ntanduk/BioDesignGPT && git fetch origin && git reset --hard origin/main
BASE=/gpfs_common/share01/maize/ntanduk
PY=/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python
# 1. the index (v2 stems words, so rebuild it once), on the login node (CPU, reads the methods texts; prints progress every 2,000 papers)
MANIFEST=$(ls -d $BASE/corpus/corpus_v1_*/manifest.jsonl | tail -1)
nice $PY advisor/retrieve.py build --manifest $MANIFEST --candidates corpus_runs/candidates_v1/candidates.jsonl.gz --out $BASE/advisor_index/corpus_v2
$PY advisor/retrieve.py search --index $BASE/advisor_index/corpus_v2 "maize low nitrogen field split plot"
# 2. answers: pipeline check first, then your questions
QUESTIONS=advisor/questions/smoke.txt sbatch --exclude=gpu42 advisor/answer.slurm
QUESTIONS=advisor/questions/maize_nitrogen.txt sbatch --exclude=gpu42 advisor/answer.slurm
```

Outputs: `$BASE/advisor_runs/advisor_<questions>_<job>/` with `report.md`, `review.tsv`, `answers.jsonl`,
`summary.json`, and `passages.jsonl` (the full passages shown, kept on the cluster). Copy `report.md`,
`review.tsv` and `summary.json` into `advisor/runs/` to share them; the passages stay on the cluster.

Tests: `python -m unittest discover -s advisor/tests`.
