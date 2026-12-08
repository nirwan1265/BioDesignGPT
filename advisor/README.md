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


### Cards v3: techniques (links to StudyForge, Simitall, Bioana)

Each card also records how the study was run, each part from a fixed list in `advisor/techniques.tsv` with the
paper's own words and a quote: the **layout** (CRD, RCBD, alpha lattice, split plot, augmented, repeated
measures, ...) with replication and experimental unit; the **population** (F2, backcross, RIL, DH, NAM, MAGIC,
diversity panel, testcross/diallel, recurrent selection, cultivars, ...) with its size; the **assays** (trait
measurements, imaging, physiology, qPCR, RNA-seq, ChIP-seq, ATAC-seq, methylation, genotyping, microbiome, ...);
and the **analyses** (treatment effect, interaction, trend, differential abundance, association, QTL mapping,
genomic prediction, variance components, ranking, survival, ...). The table's last three columns say which
StudyForge layout, Simitall route or mating scheme and Bioana data type handle that value; an empty cell means
the suite cannot run it yet (testcross/diallel and recurrent selection have no Simitall scheme). The layout records the allocation unit (what a
treatment went to: plot, pot, cage, litter, patient, cluster) apart from the measured unit (plant, leaf, sample,
biopsy), since the two often differ (pseudoreplication). Links are
attached by code after the quote check, never by the model. Answers show them under each study, with the
studied and candidate genes.

### Growing the corpus (more papers, new searches)

The first corpus came mostly from sequencing-linked papers, so field trials, breeding schemes and input-rate
trials are thin (44 maize nitrogen cards, 2 of them breeding). `data-raw/evidence/search_targets.tsv` now adds
crop species searched for field/greenhouse words (maize, rice, wheat, soybean, barley, tomato, cotton, potato)
and design searches (breeding_selection, combining_ability, fertilizer_rate, stress_screen,
mutant_phenotyping), and 63 more from two AI-drafted lists (ChatGPT; reviewed and trimmed here): model
organisms and livestock/aquaculture/insects, specialised field layouts (Latin square, strip and split-split plot,
p-rep, on-farm, common garden), animal designs (litters, tanks, paddocks, challenge), microbial culture designs,
clinical trial designs (crossover, cluster, stepped wedge, factorial, non-inferiority, pragmatic, adaptive,
dose escalation), observational designs (case-control, cohorts, matched, interrupted time series, diagnostic
accuracy), pregnancy, neonatal and oncology designs (paired biopsies, tumour-normal, PDX, organoid screens).
Disease-named searches were dropped in favour of design-named ones. New papers go through the same steps as the first corpus, then join it:

```bash
BASE=/gpfs_common/share01/maize/ntanduk; PY=/usr/local/usrapps/maize/ntanduk/biodes-gpu/bin/python
OLD=$(ls -dt $BASE/advisor_index/corpus_v[0-9]* | head -1)
OLD_MAN=$($PY -c "import json;print(json.load(open('$OLD/index.json'))['manifest'])")
OLD_CAND=$($PY -c "import json;print(json.load(open('$OLD/index.json'))['candidates'])")
# 1. login node, overnight: search and download (skips every paper already screened)
$PY -c "import json;[print(json.loads(l)['pmcid']) for l in open('$OLD_MAN')]" > $BASE/have_corpus_v1.txt
cd data-raw/evidence && Rscript search_papers.R --count maize,rice,wheat,soybean,barley,tomato,cotton,potato,breeding_selection,combining_ability,fertilizer_rate,stress_screen,mutant_phenotyping
OUT=$BASE/design/evidence_search_v2 HAVE_LIST=$BASE/have_corpus_v1.txt bash search_overnight.sh maize rice wheat soybean barley tomato cotton potato breeding_selection combining_ability fertilizer_rate stress_screen mutant_phenotyping
# 2. manifest of the new papers only, then the relevance screen (training/corpus/README.md) and merge
NEW=$BASE/corpus/corpus_v2_$(date +%Y%m%d_%H%M)
$PY training/corpus/prepare_corpus.py --root $BASE/design/evidence_search_v2 --splits training/paper_questions/splits \
  --batches training/paper_questions/batches --exclude-ids $BASE/have_corpus_v1.txt --out $NEW
# 3. old + new joined into one index (corpus_v3_<stamp>; the slurm files pick the newest corpus_v<N>)
# 4. abstracts of the new papers only (--skip abstracts_all_v1.jsonl), then cards v3 shards on them
```

Card shards write every 256 papers to `paths_<abstracts>_s<K>of<N>_v3.jsonl`; a shard that hits the 1 h 55 m
limit keeps what it wrote, and submitting the same `SHARD=K/N` again adds only the missing papers (`--resume`).

### Trait levels for outcomes (`traits.py`)

Measured outcomes are grouped by the hierarchy of trait ontologies, not by any list in the code: "dry grain
yield" and "maize grain yield" both match the Plant Trait Ontology's *grain yield trait*, "stover yield" or
"sugar yield" match *yield trait*, and a group reads `yield trait (7): grain yield trait 6, forage yield 1`.
The rules (module docstring) are general: a file's own id prefix, naming words found by counting, the phrase's
head word must be in the label, headings are terms covering at most 5% of their ontology. Unmatched measures are
shown as written. Any OBO file works; for plants, animals and clinical studies (login node, once):

```bash
mkdir -p $BASE/ontologies && cd $BASE/ontologies
for o in to vt cmo; do curl -sSL -o $o.obo http://purl.obolibrary.org/obo/$o.obo; done; grep -c '^\[Term\]' *.obo
```
`paths.slurm` passes every `$BASE/ontologies/*.obo` to the answer step; without the folder, measures are listed
as before.

### Cards v3, review of shard 0 (1,394 papers) and changes for the new papers

39 cards (2.8%) failed as invalid JSON (output cut at 2,200 tokens): the budget is now 3,000, `--resume`
retries failed cards, and `PMCIDS=file STEP=cards` cards only listed papers into `paths_<tag>_redo_<job>.jsonl`.
Layouts, populations and allocation vs measured units read well (plot -> boll, pot -> plant, pen -> bull).
Two kinds were misused for want of a better one: GO/pathway enrichment and correlations were called
`association` (which links to genotype data), and genome assembly or read mapping `genotyping`. The tables now
have `enrichment`, `clustering_or_ordination`, `classification_or_prediction`, `sequencing_assembly`,
`questionnaire` and `human_participants`, and a technique whose name is the instructions' own definition is
dropped. For the clinical and animal papers coming in, objectives add `compare_groups` and `diagnose_or_predict`,
approaches add `cohort_followup` and `case_control_or_cross_sectional` (treatment_trial covers randomized
trials), settings add `animal_housing` and `clinical_or_community`.

`relabel.py` (`STEP=relabel CARDS="..."`) re-labels only the assays and analyses of existing cards with the
current kinds, from each technique's name and verified quote (no paper text), and writes
`<file>_relabeled.jsonl` next to each input; names, quotes and the rest of the card are unchanged, and each
change is noted in the card's checks. Open items: `docs/FUTURE_WORK.md`.

### Answers v4 (paths_v4)

- **Main topic shown, not only used.** The judge must quote words from the card's title, topic, start or result
  that show the main topic, and the quote is checked there; a study that names it only in a methods step (a
  reagent, solvent or storage) is left out and counted in the report.
- **One plan per route.** Kept studies are grouped by approach; each route (at most 3) gets its own short plan
  from its studies and the templates of the same approach, instead of one plan mixing routes.
- **Concrete steps.** The planner sees each study's layout, replication, units, population and techniques; the
  step judge also asks whether the step states something concrete; a heading such as "Experimental design" is
  dropped and counted.
- **Numbers.** When the question asks for a number, the studies' reported values are listed with their words,
  each checked against the cited card.

Review of the first v4 run (job 2378423, 53,981 cards, 2,541 maize): Q9 now lists N-rate trials with
layouts and the rate S1 reports (225 kg/ha), Q11 found two low-N breeding studies (line x tester / NC II,
alpha lattice) and a concrete 8-step plan, Q1 gives association-panel and MAGIC routes; 13 papers naming the
topic only in a methods step were left out. v4.1 fixes what it showed: a route with no steps (plan cut at the
token limit), Q3 read as natural_variation (growing under set conditions is a treatment; a second objective is
now allowed), and steps copied from a study's own aim (e.g. carotenoid HPLC in a low-N plan), now marked
optional.

### Two advisors: full (Qwen2.5-72B) and shareable (Gemini)

`advise.py --backend vllm` is the full advisor (Qwen2.5-72B-AWQ on an H200, `STEP=answer`). `--backend gemini`
runs the same steps through Gemini over the internet (`gemini.py`), for places without a GPU (BioCore, a
laptop, the login node): jobs that share an instruction and schema are sent together as one array answer, so a
question takes a few requests (free-tier limits; `BIODES_GEMINI_RPM`, default 8). The cards, the search and every
check in code are the same, so Gemini cannot add papers, quotes or numbers that are not in the cards; it can
only judge and write less well. The model is named in the report header and `summary.json` (`backend`, with
requests and tokens). Key in `GEMINI_API_KEY`, never written by the code.

### The trial advisor in BioCore (Hugging Face Space)

`export_cards.py` packs what a service needs without the corpus index or a GPU: the cards (slim), the word weights
for the words they use (`idf.json`), the trait ontologies and the advisor code, with a manifest of sha256 sums.
The pack is one versioned Hugging Face dataset (`nirwan1265/biodes-advisor-cards`); the BioCore Space
(`advisor_space/` in BioCore) loads it and answers one question at a time with `advise.answer_all` and Gemini on
the user's key, prefixed by a notice that this is the smaller trial model (be specific; the 72B is better and
available from the author). `advise.answer_all` and `report_text` are the same functions the cluster runs use.

v4.3 (from the first Space question, "maize rna seq for heavy rain"): the reader now gives the words papers use
for an everyday topic (`search_terms`, e.g. heavy rain -> waterlogging, flooding), and a candidate study must hold
every word of the main topic or of one search term, so "heavy rain" no longer matches heavy-metal or
heavy-fraction papers; method templates are ranked by the question's method words (RNA-seq, transcriptome) with
the topic words left out. Reports show suite links only for layouts and populations, and drop CJK characters the
teacher sometimes slipped into technique names. To update the Space: upload `advisor/advise.py` to `code/` in the
dataset and restart the Space.

v4.5: **widening only when needed.** The first search uses the question's own words and the reader's search terms.
If fewer than 3 studies are kept, the topic's terms from `inst/agent/rules.tsv` (category `topic_term`: the
everyday or broad term, then the words papers use, separated by `;`) are searched, only the new candidates are
judged, and the report says which words the search was widened to. Rows are data (add more any time); they apply
only when every word of the row's term is in the question. `export_cards.py` ships rules.tsv with the code.

v4.6: **the advisor hands Biodes a design draft per route.** Layout (StudyForge design from the cards' layout
kind), replicates (the number in the cards' replication phrase), experimental and measured units, and response are
the most common checked values among the route's studies, each with the studies it comes from. Treatment factors
and their levels are written by the model and kept only when quoted from a cited card (every level with a number
must have it in the quote). In BioCore, "Design Route X in Biodes" passes the draft to `studyforge_ask(fix = ...)`,
so Biodes plans from the papers' values (shown as "published studies") and still checks and completes the design.
