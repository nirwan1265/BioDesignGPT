# Intent extractor

Biodes reads the design facts well (organism, assays, factors, levels: rules + the fine-tuned Qwen reader in
`llm/`). What it does not read is **what the question asks**: which comparison answers it and which factors that
comparison involves. That was never labelled, so no reader learned it, and the rules guess it from phrase lists.

Today's rules, on the paper questions (`intent/rules_baseline.R`):

| split | questions | goal read from the text | goal from a data-type default | goal from the fallback (treatment_effect) | no goal |
|---|---|---|---|---|---|
| dev | 328 | 26 (8%) | 27 | 221 (67%) | 54 |
| dev2 | 155 | 7 (5%) | 1 | 127 (82%) | 20 |

This folder builds a model of our own that reads intent, trained on labels from our own big model, checked by
a person, and small enough to run on a CPU in the app.

## The labels (`intent_schema.json`)

| field | what it says | example ("Is the effect of salt on root length different in the mutant?") |
|---|---|---|
| `request` | what they want from us: design, sample_size, analysis, other | design |
| `analysis_goal` | the comparison: a Biodes goal (treatment_effect, interaction, time_course, trend, survival, regression, association, ...), `none_stated`, or `unsupported` (+ `unsupported_label`) | interaction |
| `goal_terms` | the factors the goal involves: factor, role (treatment, modifier, time, dose, group, covariate, adjustment, marker), levels named, evidence copied from the question | salt (treatment, "salt"); genotype (modifier, "in the mutant") |
| `evidence_status` | explicit / implied (a named treatment implies treatment_effect) / not_stated | explicit |
| `response` | the outcome, with evidence | root length |
| `requested_comparison` | one sentence | whether the salt effect on root length differs between mutant and wild type |
| `missing` | what the comparison needs and the question does not say | reference_level, replicates |

Annotation rules:
- Read only the question. Never invent levels, numbers or factors; every evidence string is copied exactly.
- "Does the X effect / response differ between (or in) Y", "does Y change how ... responds to X", "do the
  genotypes respond differently" → **interaction** of X (treatment) with Y (modifier).
- A trajectory that differs between groups → **interaction** with a time term ("does the change over two weeks
  differ between hybrids").
- A named treatment with no comparison words ("nitrogen experiment for ChIP-seq") → **treatment_effect**, implied.
- Nothing named to compare ("how many replicates for RNA-seq of maize roots") → **none_stated**.
- "How many replicates / is n enough" adds `sample_size` to `request`; it does not change the goal.
- Adjusted-for variables are `adjustment` (not tested); measured continuous predictors are `covariate`.
- The paper's own statistics are context, not the label: label what the question asks.
- A question that only describes the experiment (no comparison words) → treatment_effect, implied, with every
  crossed factor listed (applied ones as treatment, genotype / tissue / sex as group, sampling times as time).
  Data types with their own default follow Biodes: microbiome → differential_abundance, GWAS / eQTL →
  association, crosses / bulked segregant → qtl_mapping, time to event → survival.
- Blocks, cages, pens, litters, trays, batches and subsamples are never goal terms.
- Evidence may be joined from pieces of the question ("edited embryos (n = 8) vs control embryos" →
  "edited embryos vs control embryos"), each piece copied exactly.

Second run (v2): pass A passed the check for 94-97% of questions, the passes agreed on the goal for 90-91% and on
goal and factors for 77-81%. The check also enforces the convention (an "implied" goal cannot be interaction or
time_course); a question keeps the pass that follows the conventions (`common.resolve`). Of 2,896 train
questions, 2,405 have a usable label (2,171 agreed, 234 only one pass valid); 491 need a person.

First run (Qwen2.5-32B, instructions v1): pass A passed the check for 88% of questions; the two passes agreed on
the goal for 89-93%. Most disagreement came from descriptions without a question, which v2 settles by the
convention above.

`shots.jsonl` holds 23 worked examples (written for this, not taken from any split), including minimal pairs.
`common.check()` rejects a label whose evidence is not in the question, whose levels are invented, or whose goal
lacks the terms it needs (interaction: two tested terms, one a modifier or time; time_course: a time term;
trend: a dose term).

## Step 1: teacher labels (cluster, GPU)

The teacher is the Qwen2.5-32B already on the cluster. It labels each question twice (worked examples in order,
then reversed), with schema-constrained decoding when the vLLM version supports it.

```bash
cd /path/to/BioDesignGPT && git pull
conda activate biodes                       # the env from retrieval/setup_cluster.sh
LIMIT=50 SPLITS=dev sbatch intent/label.slurm      # quick check first (~10 min)
sbatch intent/label.slurm                          # dev, train, dev2 (3,379 questions x 2 passes)
```

Output: `intent/labels/teacher_v2_<split>_<jobid>.jsonl` (the first two runs are the committed
`intent/labels/{dev,train,dev2}.jsonl`). Output files are never overwritten: every run has its own job id in the
name, and a script stops rather than replace a file. The log prints, per split, how many labels pass the check and how
often the two passes agree. Test splits are refused: they get human labels for final scoring only.

## Step 2: review (you)

```bash
python intent/review_queue.py --labels intent/labels/dev.jsonl --rules intent/labels/rules_dev.tsv --out intent/review/dev.csv
```

Open the CSV, review from the top (priority 1 failed check, 2 passes disagree, 3 teacher vs rules disagree, 4
rare goal, 5 random 10%). Fill `ok` (y/n) and, when n, `fix_goal`, `fix_terms` (`factor:role; factor:role`),
`fix_note`. The random sample measures how good the teacher is on the easy cases; if it is good there, the
unsampled rows are kept as they are.

The rules baseline for train is `intent/labels/rules_train.tsv` (dev and dev2 are already there).

## Step 3: explicit questions as minimal pairs (cluster, GPU)

87% of the paper questions only describe the experiment, so they teach the student little about explicit
questions ("does the salt effect differ in the mutant?"), which is where the rules fail. `generate_variants.py`
writes them from the same experiments:

1. for each question with a usable teacher label, the intents its factors allow: treatment_effect always;
   interaction with two compared factors, or a factor and sampling times; time_course with times; trend with a dose;
2. the teacher writes a treatment_effect question in a random style (casual, formal, two sentences, asks for
   replicates, non-native English...), then edits that same sentence, changing as few words as possible, into
   each other allowed intent: minimal pairs;
3. the teacher labels every new question blind (same instructions as the student, no target shown); a question is
   kept only if that label passes the check and has the target goal and factors. The kept label is the blind one.

Train variants come from train, model-selection variants from dev, and the minimal-pair test from test_draw5
(labelled by the teacher only to build that test; nothing from it is trained on).

```bash
git pull
LIMIT=30 ROLES="dev" sbatch intent/generate.slurm     # quick check: intent/generated/variants_dev_dev_<jobid>.jsonl
sbatch intent/generate.slurm                          # dev, train, eval
```

Quick check (job 2144420, 30 dev questions): 50 questions written, 30 kept. Fixes after reading them: in an
interaction either factor may be called the modifier (the check had insisted on one); evidence may be joined by
"compared to"; the writing instructions say exactly what to ask and what to leave out (a treatment_effect question
asks about one factor only, a time_course question does not compare treatments). With the corrected checks the same
blind labels keep 36 of 50.

Outputs: `intent/generated/variants_<role>_<source>_<jobid>.jsonl`, never overwritten (the first run, before
this naming, wrote `intent/generated/{dev,train,eval}.jsonl`). The log prints, per intent, how many questions were
written and how many survived the blind check.

Full run (job 2144753): train 3,827 written, 3,168 kept (83%), 1,023 of them interactions; dev 394 / 313; the
minimal-pair test (test_draw5) 261 / 215. About 4% of kept questions copy wording from the writing instructions
("compared with the reference" ...); `build_sets.py` leaves those out everywhere.

## Step 4: the student

`build_sets.py` makes the sets (no source question on both sides):

| set | paper | generated | interaction |
|---|---|---|---|
| train | 2,405 | 3,056 | 993 |
| val / eval_dev | 262 | 298 | 97 |
| eval_test (test_draw5, never trained on) | 138 | 206 | 88 |

Today's rules on the held-out sets (`eval_intent.py --rules`, files in `results/`):

| set | goal accuracy | goal macro-F1 | interaction recall | experiments with every version right |
|---|---|---|---|---|
| eval_test, all 344 | 63% | 0.54 | 1 of 88 | 0% |
| eval_test, paper questions | 86% | 0.59 | 0 of 2 | |
| eval_test, generated minimal pairs | 47% | 0.28 | 1 of 86 | 0% |
| eval_dev, paper questions | 77% | 0.36 | 0 of 1 | |
| eval_dev, generated questions | 49% | 0.46 | 0 of 96 | |

The student is a 1.5B instruct model (Qwen2.5-1.5B-Instruct, Apache 2.0) with LoRA, trained with
`llm/train_lora.py` on the instructions + question → label (no worked examples, so it runs fast on a CPU later).

```bash
# once, on the login node (compute nodes have no internet)
HF_HOME=/gpfs_common/share01/maize/ntanduk/hf hf download Qwen/Qwen2.5-1.5B-Instruct
# then
git pull && sbatch intent/train_student.slurm
```

It builds the sets in `$BASE/intent_work/<model>/`, trains (resumable: submit again if the time limit stops it),
and scores the student and the rules on eval_dev and eval_test into `intent/results/`.

First student (job 2152237, Qwen2.5-1.5B-Instruct + LoRA, 2 epochs, ~25 min):

| held-out set | reader | goal | interaction recall | experiments right in every version | labels passing the check |
|---|---|---|---|---|---|
| eval_test, all 344 | rules | 63% | 1 of 88 | 0% | |
| | student | **98.5%** | **86 of 88** (precision 100%) | **97%** | 98% |
| eval_test, paper (138) | rules / student | 86% / **98%** | | | |
| eval_test, generated (206) | rules / student | 47% / **99%** | | | |
| eval_dev, all 560 | rules / student | 62% / **95%** | 0 of 97 / **96 of 97** | 1% / **96%** | 99% |

Caveat: these gold labels come from the teacher, and the generated questions share the writer of the training ones.
`handwritten/handwritten_v1.jsonl` (32 questions written and labelled by hand, including the prompts that broke
the rules) is the independent check; today's rules get 53% of its goals and 1 of 10 interactions.

On the hand-written set the first student scored 72% (rules 53%), interactions 7 of 10 (rules 1 of 10), experiments
right in every version 67% (rules 11%). Its 9 mistakes were all gaps in the training data, not the method:
- goals it had barely seen (time to event, regression, ranking, heritability, a pure sample-size question,
  enrichment): the paper questions and the minimal pairs almost never ask them;
- interactions asked indirectly ("is the best hybrid the same at both densities?", "is the cold-induced drop
  smaller in the transgenic line?", "which genes respond only in the resistant cultivar?").

Round 2 (`RUN=r2`):
- every minimal-pair question is written with a randomly chosen way of asking (`PHRASING`: "only in", "stronger in
  one than another", "is the best one the same", "depends on", "specific to", ...);
- `generate_goals.py` writes questions for each rare goal, set in the organism and assay of a real paper question,
  kept only when the blind label has that goal;
- a second hand-written set (`handwritten_v2.jsonl`, 24 new questions written after seeing the first student's
  mistakes, not used for training) checks it again; today's rules get 12.5% of it.

```bash
git fetch origin && git reset --hard origin/main
JOB=$(sbatch --parsable intent/generate.slurm)                 # dev + train variants and rare-goal questions
sbatch --dependency=afterok:$JOB intent/train_student.slurm      # then trains RUN=r2 and scores everything
```

## Round 3: confusable cue words (instructions v3)

The r2 students key on words: "best" → ranking, "consistent" → agreement, "predict" → classification, "how fast" →
survival, and in the app "testing a new gene for disease" → association. Round 3 teaches the meaning behind the word:

- `common.py` instructions v3: a short convention per cue word (testing a gene = treatment_effect with the genotype
  as treatment; association only for a panel; ...) and "copy every level the question names". r1/r2 keep v2
  (`INSTRUCTIONS_BY_VERSION`; `eval_intent.py --instructions v2`), so old students are scored with their own prompt.
- `generate_confusable.py`: for each cue (gene, best, consistent, predict, fast, change, only, related, smaller,
  enriched) the teacher writes one question per reading from the same paper context, then labels each blind; kept
  only when the blind goal is that reading's goal and, where the question names levels, the label copies them.
  Short 6-14 word notes are one of the styles (like the questions people type in the app).
- `handwritten/handwritten_v3.jsonl`: 30 new questions in confusable groups, including four typed in the app,
  labelled by hand. Rules: 17% goal accuracy.

```bash
git fetch origin && git reset --hard origin/main
JOB=$(sbatch --parsable intent/generate_r3.slurm)                    # confusable dev + train; r2 scored on v3
RUN=r3 sbatch --dependency=afterok:$JOB intent/train_student.slurm   # 1.5B r3, scored on everything
RUN=r3 sbatch intent/package.slurm                                    # pack r3 (merged weights + GGUF + prompt.json)
```

What the model reads, and what it does not: the analysis goal, the factors in the goal (with roles and, when it
copies them, levels) and the response. It does not read the experimental unit, the setting, assays, counts or
crossing/selfing schemes; those still come from the rules (see the main README, "Current state"). Extending the
schema to the whole study is the next step that would reduce the rules.

Results (goal accuracy; 1.5B students; r2 scored with its own v2 prompt):

| set | rules | r2 | r3 | r2 7B |
|---|---|---|---|---|
| hand-written v3 (30) | 16.7% | 73.3% | 93.3% | 90.0% |
| hand-written v2 (24) | 12.5% | 79.2% | 83.3% | 87.5% |
| hand-written v1 (32) | 53.1% | 93.8% | 90.6% | 96.9% |
| eval_test (344) | 62.8% | 98.0% | 98.8% | 98.0% |
| eval_dev | 43% | 96.9% | 96.7% (now with 148 confusable questions) | 98.3% |

Confusable data kept: train 1,111 of 1,740, dev 148 of 232. r3 still misses: a stress described as "smaller loss in
transgenic" (interaction), "delay wilting" (survival), "consistent ranking from site to site" (interaction), and it
rarely copies levels like "low and high phosphorus". r3 is the served model (`biodes-intent-1.5b-r3`).

### Round 4: finding a gene is not testing one

In the app, "50 poplar seedlings, randomly mate them, find the gene for dwarfism" came back from r3 as
treatment_effect with dwarfism as a factor to compare, because v3 said "a new gene for a trait = treatment_effect".
Round 4 teaches the difference by convention and data, not by rules in the app:

- `common.py` instructions v4: finding or mapping the gene(s) behind a trait by crossing, selfing or intercrossing
  parents is qtl_mapping; by randomly mating or open-pollinating founders, or scanning a panel, it is association;
  the trait is the response, never a goal term, with no levels. Testing a known gene (mutant, knockout, transgenic vs
  wild type) stays treatment_effect. v2 and v3 are rebuilt byte for byte (`INSTRUCTIONS_BY_VERSION`), and
  `train_student.slurm` / `package.slurm` score and pack r3 with v3, so `prompt.json` always matches the run.
- `generate_confusable.py --cues find --prefix confusable4`: four readings from the same paper context (cross and
  progeny; random mating of founders; many unrelated lines; a known gene against wild type). A mapping question is
  kept only when the blind label has the trait as the response and not also as a factor (`common.trait_as_factor`).
- `build_sets.py` adds the newest `confusable4_*` files and leaves out any mapping label whose trait is also a goal
  term (61 train and 12 dev labels from earlier rounds), so r4's eval_dev is not r3's; compare on eval_test and the
  hand-written sets.
- `handwritten/handwritten_v4.jsonl`: 22 questions in 11 find/test pairs over 9 organisms, including the two poplar
  questions typed in the app, labelled by hand. Never used for training.

```bash
git fetch origin && git reset --hard origin/main
JOB=$(sbatch --parsable --exclude=gpu42 intent/generate_r4.slurm)                    # confusable4 dev + train; r3 scored on v4
RUN=r4 sbatch --exclude=gpu42 --dependency=afterok:$JOB intent/train_student.slurm   # 1.5B r4, scored on everything
RUN=r4 sbatch --exclude=gpu42 intent/package.slurm                                    # only if r4 beats r3 (below)
```

r4 replaces r3 in the Space only if it is better on hand-written v4 and no worse on v1-v3 and eval_test.

Results (goal accuracy, 1.5B; jobs 2293323/2293324; each run with its own prompt):

| set | r3 | r4 |
|---|---|---|
| hand-written v4 (22) | 68.2% | 95.5% |
| hand-written v3 (30) | 93.3% | 96.7% |
| hand-written v2 (24) | 83.3% | 87.5% |
| hand-written v1 (32) | 90.6% | 93.8% |
| eval_test (344) | 98.8% | 98.0% |

Round 4 data kept: train 444 of 600, dev 43 of 64. r4 reads both poplar questions as mapping with dwarfism as the
response (r3: treatment_effect for the 20-seed one). Still wrong: "randomly mate 50 seedlings" → qtl_mapping instead
of association (both go to the population route in BioCore); on eval_test it loses three time_course/interaction
questions to treatment_effect, and on v2 one survival question. Full match on v4 is lower than goal accuracy because
the model names a panel's term as a marker where the hand labels used group.

### Round 5: the population, one-factor interactions, population structure, and the paper corpus

What the app showed with r4: "50 poplar seedlings, randomly mate them" lost both the 50 and the mating (the label
had no place for them); "the interacting effects of gene X" got an invented second factor (every interaction label
had two); "how countries separate dog breeds" came back none_stated. Round 5 changes what the model can say, and
writes its questions from far more papers:

- Instructions v5 and schema 0.2.0: a `population` block {founders, mating, generations, individuals}, each with
  evidence copied from the question and a number the evidence states (`common.number_in`); mating is one of
  Simitall's mating types or `panel`. `missing` gains `second_factor`: an interaction with one named factor is
  labelled with that factor and second_factor, never an invented one. Population structure and ancestry are
  unsupported. v2-v4 are kept byte for byte.
- Contexts from the screened corpus: `build_corpus_contexts.py` turns the candidates whose organism and comparison
  quotes were verified (14,270 of 33,449) into short contexts (title, organism, comparison), split 95/5 by PMCID.
- `generate_r5.slurm`, three parts: `new` (cues population, interacting, ancestry), `corpus` (the earlier cues from
  the corpus contexts), `relabel` (the 560 earlier mapping questions that state numbers, relabelled with v5 so
  they carry a population block; build_sets leaves the old labels of those out).
- `handwritten/handwritten_v5.jsonl`: 19 held-out questions (population sizes and matings, one-factor
  interactions, population structure, two of the questions typed in the app). `eval_intent.py` adds
  `population_match`.
- Biodes (`R/intent_model.R`): the population block fills `spec$population` (parents, mating, generations,
  offspring_phenotyped) when its evidence is in the question and states the number; a goal term or response whose
  evidence is not in the question is dropped and noted; `second_factor` asks "Interacting with what?" (rules.tsv).

```bash
git fetch origin && git reset --hard origin/main
for P in new corpus relabel; do PART=$P sbatch --exclude=gpu42 intent/generate_r5.slurm; done
# when all three are done:
RUN=r5 sbatch --exclude=gpu42 intent/train_student.slurm
RUN=r5 STUDENT=Qwen/Qwen2.5-7B-Instruct sbatch --exclude=gpu42 intent/train_student.slurm
```

## Step 5: pack for CPU, publish, use in Biodes

The 1.5B student is the one served: r2 first, now r3 (`nirwan1265/biodes-intent-1.5b-r3`, set by the Space variable
`MODEL_REPO`). The 7B r2 is a bit better on some new wording but several times slower; it stays on the cluster as
the reference.

```bash
# once, on the LOGIN node: llama.cpp's converter
git clone --depth 1 https://github.com/ggml-org/llama.cpp /gpfs_common/share01/maize/ntanduk/llama.cpp
sbatch intent/package.slurm      # merge LoRA -> GGUF Q8_0 (~1.6 GB) + prompt.json + model card; re-scores the merged model
# then on the LOGIN node (hf auth login once, with a WRITE token):
hf upload nirwan1265/biodes-intent-1.5b-r2 <pack folder from the log> . --exclude "hf/*"
```

One Hugging Face repo per version (`biodes-intent-1.5b-r2`, later `-r3`), so a new round never replaces a file.

Served free on a Hugging Face ZeroGPU Space (`nirwan1265/biodes-intent`, code in BioCore `intent_space/`; Docker
Spaces are paid). It needs the merged weights in the model repo too:
`hf upload nirwan1265/biodes-intent-1.5b-r2 <pack folder>/hf hf`.

In Biodes (`R/intent_model.R`): set `BIODES_INTENT_URL` to the Space (`https://nirwan1265-biodes-intent.hf.space`,
optional `HF_TOKEN`) or to a running `llama-server` with the GGUF, and `studyforge_ask()` asks the model what the
question asks for. Its goal becomes `analysis.goals`; an interaction's factors must be factors of
the design (matched by name, level, the factor vocabulary, or the occasion factor for time), or they are noted
and left to the rules. `none_stated` clears goals the rules read from cue words, so the data-type default applies
and the goal is asked. No server, or an answer that is not the schema: the rules decide, as before. The model's
reading is kept in `analysis.intent` of the spec. `inst/intent/prompt_v2.json` is the prompt it was trained with
(`BIODES_INTENT_PROMPT` points to the one shipped with a model instead).

## Next steps

3. `apply_review.py` → gold labels; `make_sft_intent.py` → student training file (messages format, without the
   worked examples).
4. Student: a 1.5-3B instruct model with LoRA (`llm/train_lora.py --base <small model> --work <dir>`), then
   quantized to GGUF for llama.cpp on CPU.
5. Score (`eval_intent.py`): goal macro-F1, goal-term F1, full-intent exact match, invented evidence rate, on
   dev (selection), a human-labelled part of the test split, and a minimal-pair set (questions that differ by a
   few words that change the meaning: treatment effect vs interaction vs time course vs trend). The rules
   baseline above is the number to beat.
6. In Biodes: the model becomes the authority for `analysis.goals` and `goal_terms`; the rules check that each
   goal term is a factor in the design, and the goal-cue rules leave the critical path.
