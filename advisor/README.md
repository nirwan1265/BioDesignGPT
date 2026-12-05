# BioCore advisor (test)

BioCore's first job is to answer "how could I run this study?" from what published studies did, before any
layout, simulation or analysis. This folder tests that on the screened paper corpus
(`training/corpus`, 33,449 candidate papers with methods text on the cluster).

How an answer is made (advisor_v7). v6 run 2330533 answered all 15 (25 direct, 139 partial papers) but dropped
62 facts: 33 by a fact judge that re-asked whether each fact was on the question (already settled per paper, so
facts from partial papers were thrown out), and 29 quotes, many 'not stated' or with a drifting end (a symbol, a
stray character). Some suggestions carried treatments from other topics ('nitrogen stress' with alkaline stress).
v7: facts are judged only for support; a quote whose opening of 40+ characters and 85%+ matches is kept, cut
there and marked '…'; 'not stated' is never a quote; each suggestion is judged for fitting the question with
consistent parts, and dropped (listed) if not; options citing a partial study say "a study of X only".
Before that (advisor_v6). The 15-question run 2329768 (v5) answered 6 of 15: the yes/partly/no judge
called on-topic maize papers "partly" (nitrate and root transcriptome for "nitrogen on root growth", N-rate trials
for "N during growth stages") because they did not cover every part of the question, and search required every
topic (rhizobium AND nitrification gave no papers); 18 quotes failed, mostly empty quotes or formulas split by the
text extraction ("H 2 O 2"). v6: the judge picks, from the question's own topic list, which topics a study covers,
and code decides: direct (all, same organism), partial (some, same organism; labelled "from a study of X only"),
other organism (listed only); search requires the organism and at least one topic; quotes are at least 10
characters and matched ignoring whitespace. Before that (advisor_v5). v4 smoke 2328539: Q2 cites only nitrogen-use studies and keeps their facts;
Q1 got 14 relevant papers and four different designs. Left: one option took its plot layout from another paper,
an option repeated its "why" inside its details with a stray character from another script, and "nitrogen" was
dropped from the required words (it is in a quarter of all methods, liquid nitrogen included). v5: an option's
material, treatments, layout and replication are separate parts, taken only from the cited passages ("not
stated" otherwise), and the judge checks that; characters from another script are flagged; a topic word is
required unless half the corpus uses it. Before that (advisor_v4). v3 smoke 2326302 fixed the off-topic citations (Q2 cites only nitrogen
papers; water-use, dwarf and EMS papers judged no), but the judges compared studies with the whole question, so
low-N RNA-seq papers in maize became "partly" and facts from a paper judged relevant were dropped; options repeated
one design with truncated text; "lines" was required as a topic. v4: the judges are given the question's topic and
ignore method; a topic word used by a quarter or more of all papers is not required; options must be different
approaches, with a short name and details; quotes are the shortest exact words; spaces inside parentheses do not
break a quote match. Earlier: Smoke run 2315477 (v1) let in off-topic papers; 2316720 (v2) still cited a
water-use and a dwarf-mutant study for nitrogen-use mapping, because the question's reading required only
"population" and the judges accepted "related" topics. v3: the reading names the question's topic, which papers
must use; every judge first writes the study's own topic, then decides whether it is the same (not merely
related); only papers judged the same topic in the same organism ("yes") answer; same topic in another organism
("partly") is listed as related.

0. **Read the question**: the 72B turns it into search words: organism names, the topic (the factor or trait
   the question is about), factors, traits.
1. **Search** (`retrieve.py`): BM25 over the papers (title, the screen's organism and comparison words, the
   methods text, lightly stemmed), keeping only papers that name the organism (any of its names) and each topic
   phrase's most specific word; then the best methods passages (~1,000 characters, cut at sentence ends). Every passage is
   the paper's own text.
1b. **Relevance judge**: for each of the 30 retrieved papers the 72B writes the study's own topic, then yes (same
   topic, same organism) / partly (same topic, other organism) / no; only yes papers (up to 8) answer. Verdicts,
   topics and reasons are in the report.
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

## Study paths (paths_v1)

Owner review of the v7 run 2338464: 3 useful, 4 partly, 8 not. The answers matched the topic but not the
researcher's objective (a breeding question got nitrogen trials, a timing question got rate studies, natural soil N
variation got applied treatments), and a design assembled from exact quotes was still not a design any one study
used. Study paths fix both: one card per paper, start -> steps -> outcome, every part quoted from that paper; answers
match the question's objective, show each path whole, count agreeing studies together, and mark every plan step
with the paper it comes from (or as BioCore's suggestion).

- `fetch_abstracts.py` (login node, internet): abstracts from Europe PMC for the selected papers (the corpus keeps
  methods only; outcomes are in abstracts). `--select maize` takes 1,194 papers whose title or screened organism
  says maize.
- `paths.py`: the 72B writes each card (objective, approach, topic, start, steps, setting, outcome with direction)
  from title + abstract + methods; quotes checked word for word against that paper (failed steps dropped, start
  and outcome marked unverified).
- `advise.py`: reads the question's objective, topics and specific ask; ranks cards; the 72B judges each card for
  same objective, topics covered and the specific ask; keeps same-objective cards; groups them by approach and
  outcome (e.g. "treatment trial -> yield increased: 3 studies"); writes "for your case" steps, each checked
  against the path it names. No matching objective: says so and lists the closest studies as such.

```bash
cd /share/maize/ntanduk/BioDesignGPT && git fetch origin && git reset --hard origin/main
BASE=/gpfs_common/share01/maize/ntanduk; PY=/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python
INDEX=$(ls -dt $BASE/advisor_index/corpus_v2* | head -1)
$PY advisor/fetch_abstracts.py --index $INDEX --select maize --out $BASE/advisor_index/abstracts_maize_v1.jsonl   # login node
STEP=cards ABSTRACTS=$BASE/advisor_index/abstracts_maize_v1.jsonl sbatch --exclude=gpu42 advisor/paths.slurm
STEP=answer QUESTIONS=advisor/questions/maize_nitrogen.txt sbatch --exclude=gpu42 advisor/paths.slurm  # after the cards
```

### paths_v3 and cards v2 (after the path answers 2343953)

Path answers (job 2343953, 1,101 maize cards): Q11 now offered real breeding schemes as templates (line x tester
under managed stresses, divergent selection cycles), but the judge kept off-topic paths in most answers (oil
content, myosin genes, salt tolerance) because generic topic words ("genes", "promoter", "proteomics") counted
as covered, groups never merged (each outcome measure was worded differently), and the plan could not use the
templates. paths_v3: the question has one main topic that a kept study must vary, measure or map (drought
tolerance is not NUE); agreeing studies group by approach and outcome direction; the plan sees the templates
(T1..) and every borrowed step is checked against its template. Cards v2 add the organism (with a quote) and the
genes a study names (kept only if the name and quote are in the paper), define each approach, and run in shards
over all papers (`fetch_abstracts.py --select all`, `SHARD=K/N`). Answers filter cards by the question's organism.

