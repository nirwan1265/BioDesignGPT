# Teacher-labelling pilot — plan only

**Current decision:** See [STATUS.md](STATUS.md). The structural feasibility job `2272677` failed both predeclared meaning bars; teacher labelling and structural-reader work are paused. Older preparation and submission instructions below are historical.

## Owner direction after the 60-question pilot

The 11/15 kept-label meaning result remains below the predeclared 12/15 gate.
The owner has deployed a deterministic, user-confirmed replicate panel in
Biodes and BioCore and deferred the full structural reader and unit resolver.
Only an [extraction feasibility test](unit_structure_feasibility/README.md)
is prepared: 24 fresh `dev`/`dev2` questions, relation and factor-completeness
review, one mechanical-feedback retry, and the predeclared 21/24 plus zero
invented challenge-relation bars. **No GPU run, bulk labelling, student training
or live integration is authorized by this preparation.**

## Pilot 2243813 outcome and reassessment hold

The stage-one 0.5 pilot finished with 24/60 first-pass and 50/60 final
validator-passing answers. The predeclared sample of 15 candidate kept labels
received a named delegated AI review: 11/15 meaning-correct (Wilson 95%
48.0–89.1%), below the required 12/15. This is not owner sign-off. **No bulk
paper labelling or student training is authorized.** The frozen pilot result is
not rescored. The [unit-structure reassessment](UNIT_STRUCTURE_REASSESSMENT.md)
is a proposal for the owner's review; it authorizes no GPU run or live change.

## Stage-one 0.5 outcome and predeclared kept-label gate

Job `2234353` completed with 4/12 first-pass and 8/12 after-feedback
hard-error-free answers. The named delegated AI review in commit `a6ecd84`
accepted 6/12 meanings, with 4/12 both meaning-accepted and validator-passing.
It is an AI review, not owner sign-off. The previously recorded owner rule sends
this outcome to a 60-question pilot because meaning reached 6/12. It does not
authorize bulk paper labelling or student training. This stage-one 0.5 pilot
replaces the historical 32B/two-independent-pass proposal later in this file;
the older text remains as a record, not as instructions for the current job.

**Recorded before the 60-question pilot generates any answers:** sample only
final answers that pass stage-one 0.5 validation and the 700-token output cap.
These are *candidate kept labels*; pending review items still require explicit
sign-off before use in training. Select up to 15 candidates by the deterministic
rule below. At least **12 of 15** sampled candidates must be meaning-correct
for large-scale labelling to be considered. If fewer than 15 candidates exist,
review all of them and do not claim the 12/15 gate passed. Below 12/15, stop
and reassess instead of labelling the larger paper corpus.

Use two strata among candidate kept labels: no pending items and one or more
pending items. Allocate 15 places in proportion to the observed stratum sizes
using the largest-remainder rule, with at least one place in each nonempty
stratum when 15 candidates exist; cap each allocation at its stratum size and
redistribute any excess. Break equal remainders by stratum name in ascending
order. Within each stratum, select the lowest SHA-256 of
`stage1.0.5/pilot60/review15/` plus the question ID. Freeze this algorithm,
seed, 60-question selection and reviewer template before generation. Report
the sample's meaning-correct count and denominator with a 95% Wilson score
interval. Also report the kept-candidate meaning estimate weighted by the two
stratum sizes, with a conservative 95% interval formed from Bonferroni-adjusted
Wilson bounds for each represented stratum. Give the population and sampled
size of each stratum. These intervals describe the reviewed pilot candidates;
they are not a guarantee of quality for future paper labels. Report validator
failures separately.

## Owner decision before the stage-one 0.5 run

Recorded on 2026-12-02, before the 12-question stage-one 0.5 job. This is the
last pre-pilot prompt and contract iteration. Use the pinned 0.5 contract,
teacher and one-feedback protocol for the run; do not tune on its 12 questions.
The decision below applies after all 12 final answers receive a named meaning
review. A delegated AI review must be identified as AI, not owner sign-off.
An incomplete run or failed tokenizer, decoder or output-size gate needs a
technical diagnosis before a pilot job is submitted.

- **Both predeclared bars pass:** at least 10/12 final answers are hard-error-free
  after at most one retry and at least 8/12 meanings are accepted. Proceed to
  the 60-question teacher-labelling pilot.
- **A bar misses, but meaning is at least 6/12:** proceed to the 60-question
  pilot to obtain a larger estimate. Use the same one-retry protocol. Retain
  only final answers that pass the validator; report the first-pass and final
  rates, rejected answers and pending-review load. A validator pass is not a
  meaning endorsement.
- **Meaning is below 6/12:** stop the teacher-labelling path and reassess the
  approach. Do not continue prompt or contract tuning on these questions and
  do not start the 60-question pilot.

For either branch that proceeds, freeze the 60-question selection and sample
rule before generation; exclude protected test splits and the owner's hidden
test. The later owner decision above narrows the 15-answer semantic sample to
validator-passing candidate labels and adds a 12/15 kept-label meaning gate.
Present the original question and the model's reading in plain language for
each sampled answer, with the reviewer named. Every pending flag on any label
proposed for training still needs explicit sign-off, whether or not that
answer is in the sample. The pilot does not itself approve bulk labelling of
the paper downloads or student training.

## Predeclared stage-one 0.5 fresh check

Recorded after stage-one 0.4 job `2234088` and its delegated AI review in commit `6076a69`, before stage-one 0.5 generation. That job remains 2/6 first-pass, 2/6 after-feedback hard-error-free and 4/6 meaning accepted. It missed the validation bar. The new version adds fixed explanations to feedback errors and exact-evidence numeric ranges in counts and `n_levels`; it does not rescore the saved outputs. See the [read-only affected-count audit](stage1_v015/AUDIT_SAVED_RUNS.stage1.0.5.json).

The [new selection](stage1_v015/dev_questions.stage1.0.5.fresh.json) fixes 12 unused dev questions from distinct papers by a SHA-256 rank before generation. All previously committed development IDs through 0.4 are excluded. The 72B teacher, one first pass and at most one feedback replacement, decoder and size gate remain. Feedback guidance is fixed by error code and contains no question-specific rules. All attempts are saved. No question from this selection or previous dev runs is used as a synthetic example or test fixture.

Report first-pass hard-error-free separately. Final bars are **at least 10/12 hard-error-free** and **at least 8/12 meanings accepted by a named reviewer**. Retain the final minified-output size gate (each <=700 r3 tokens, p95 <=640). Review all 12 final answers, including invalid ones; report intersection, pending items and review items by type, fully resolved count and every attempt. A delegated AI review is labelled as such, never as owner sign-off. Pending items require explicit sign-off before any label is used. The 60-question pilot remains blocked until this run and meaning review are available; the owner's predeclared decision above then determines the next action.

## Predeclared stage-one 0.4 fresh check

Recorded after the stage-one 0.3 fresh run `2229724` and **before** stage-one 0.4 generation. That saved run stays at first-pass 3/6, after-feedback hard-error-free 5/6, and meaning accepted 3/6 under the delegated AI review in commit `8d57c3e`. The new validator marks an experimental unit inside an observation unit as a hard structural error; it retains cycle errors. The [read-only audit](stage1_v014/AUDIT_2229171_2229724.json) reports affected attempts only and does not recalculate previous bars. The rule cannot detect the saved pooling reversal where an observation sample is placed inside males; meaning review remains necessary.

The [fixed fresh selection](stage1_v014/dev_questions.stage1.0.4.fresh.json) contains six previously unused `dev` questions from distinct papers, selected by recorded hash ranking before model generation. All earlier committed development question IDs through 0.3 were excluded. The teacher, prompt content, decoder, first pass and one-feedback procedure remain as in stage-one 0.3. Synthetic examples and tests contain no question from the saved evaluation runs or the new six.

Report the first-pass hard-error-free count. The predeclared final bars remain **at least 5/6 after-feedback hard-error-free**, **at least 4/6 meaning accepted by a named reviewer**, and the existing size gate (each minified final answer <=700 r3 tokens, p95 <=640). All six finals receive a meaning decision. A delegated AI reviewer is explicitly identified and is not owner sign-off. Report pending and review items by type, fully resolved count and intersection. Pending items require explicit sign-off before any label can train a student. Passing both bars requires review of the run before a separate pilot decision; it does not start the 60-question pilot.

## Predeclared stage-one 0.3 feedback check

Recorded after stage-one 0.2 job `2228196` and **before** any stage-one 0.3
generation. Job `2228196` stays 2/6 hard-error-free and 0/6 fully resolved;
its raw answers and scores are not changed. A delegated AI review in commit
`4557383` accepted 4/6 meanings, with intersection `pq_0261` and `pq_1446`;
its reviewer field explicitly says this is not an owner review. Its old `review_items_by_type`
summary was empty because it aggregated shortened rows, while the saved
per-question review entries remain available. See the [read-only audit](stage1_v013/AUDIT_2228196.json).

Stage-one 0.3 is a new version: `counts[].amount` has JSON Schema minimum 1.
The XGrammar enforcement gate must reject a zero-count witness before teacher
generation. The same six dev questions as job `2228196` are used only to check
the protocol. Their first completions are preserved and reported as a distinct
one-pass measurement. For each first answer with a hard validation failure,
the teacher receives its original question, its own raw answer and its own
validator error list, then makes at most **one** complete replacement attempt.
Code does not edit outputs, retry pending-only answers, pick the better answer
or try a third time. Record first-pass and final hard-error-free rates, pending
items and every attempt. This protocol set is seen development material and
has no generalization or pilot-authorizing bar.

The separate **fresh** six-case dev set and source hashes are fixed in
`stage1_v013/dev_questions.stage1.0.3.fresh.json` before generation. It uses
the same schema, prompt, model revision, decoder and one-feedback rule. The
predeclared fresh bars are: first-pass hard-error-free rate **reported**;
after-feedback **at least 5/6 hard-error-free**, plus **at least 4/6 accepted
on meaning by a named reviewer**. The reviewer may be a delegated AI reviewer
with that provenance explicit; all six final answers, including invalid ones,
are assessed. An AI review is never recorded as owner sign-off. Report the two counts, their intersection, pending items by
type, all review items by type, fully resolved count, and the unchanged size
gate (<=700 r3 tokens per minified final answer, p95 <=640). Pending items do
not erase a hard-error-free result, but require explicit resolution or
sign-off before a label may be used. A code-valid answer is not a semantic
acceptance. If either fresh bar fails, stop; do not tune the prompt on these
six or substitute questions.

For later bulk label production, only validator-passing outputs could become
review candidates, and unresolved evidence must still be signed off. The owner
plans a quick spot-check of a fixed random pilot sample before approving
training labels; the selection rule and sample size must be fixed beforehand. A fixed
random sample for semantic auditing may be used only under a separately
approved sampling plan with seed and size set before production. The current
six-case evaluations review **all six**. No 60-question pilot, bulk labelling,
student training or deployment is authorized by this protocol check or its
fresh run alone.

## Predeclared stage-one 0.2 fresh-run bar

Recorded **before** submitting the six-question stage-one 0.2 run. This
amendment applies only to [stage-one 0.2](stage1_v012/README.md), using the
already fixed `dev_questions.stage1.0.2.json` selection. The historical prep4
and stage-one 0.1 results and bars are not changed or rescored. No question is
replaced or retried, and the pilot remains blocked.

The validator reports three separate quantities for all six answers:

1. **Hard-error-free count:** valid JSON and schema, a clean generation stop,
   and zero validator hard errors. Pending review items do not fail this count.
2. **Pending items by type:** ambiguous evidence, unresolved count labels,
   partly named level lists and unresolved study ambiguity, counted as items.
   All review flags, including interpreted judgements, are also reported by
   type for the owner's workload.
3. **Fully resolved count:** hard-error-free answers with no pending items.
   This remains the diagnostic `canonical_pass` count, not the run's bar.

An exact, supported `n_levels` quote with **no named levels** is a complete
reading of what the question states and creates no missing-level pending item.
If some names are given but fewer than the total, the partial list is pending.
Neither case manufactures identities or authorizes a layout from the count.

The fresh-run thresholds are **at least 4/6 hard-error-free** and **at least
4/6 accepted by Nirwan on semantic review**. Report both denominators and the
intersection. Pending items count toward review work and require resolution or
sign-off before labels can be used; `valid: true` alone is not approval. The
separate size gate remains <=700 r3 tokens per minified answer and p95 <=640.
Passing these gates does not authorize the 60-question pilot, training or
deployment. If either 4/6 bar fails, stop and reassess without prompt tuning
on these six questions.

## Prep4 outcome and next design step

Job 2193493 generated six raw/schema-valid answers. Zero canonically passed;
minified output size passed (largest and nearest-rank p95 519 r3 tokens).
The committed results are in `../reading_runs/reading_prep_v0.1.4_prep4_2193493/`.
The automatic stop rule therefore applies: no more prompt tuning on 0.1.4.
Nirwan's semantic review template is still pending; do not claim a formal
semantic score. See [the reduced first-stage preparation](stage1/README.md) for the approved
contract, deterministic linking and StudySpec boundary. The 32B and matched
72B six-question jobs have completed; the stage-one 0.2 fresh job has not been
submitted. The pilot remains blocked.

## Predeclared prep4 decision and teacher stop rule

Recorded before any prep4 question selection or generation. The owner accepted
numeric-aware lexical evidence resolution, unresolved matches retained for review
and excluded from training, strict relationship types, and full-error preflight
for 0.1.4. The implementation and [prep4 scripts](pilot_prep4/README.md) are now prepared
and pinned; the job has not been submitted. The 60-question pilot remains blocked.

Prep4 uses **six fresh dev questions**, one pass per question, without repair,
retry, replacing failures or selecting a better completion. Freeze the reviewed
contract, prompt, decoder settings, six-question selection rule and source/prompt
hashes before generation. Select distinct source-study families not previously
used in this whole-study work; exclude all six prep3 IDs/families and structural
near-twins of the teaching examples. Use only the dev split, never protected
splits or the owner's separately held fresh human test. These remain development
cases, not a final independent test.

**Both thresholds must be met:**

1. **At least 4/6 canonically pass validation.** In 0.1.4 use `canonical_pass`:
   no mechanical hard errors, all evidence resolved and no pending numeric
   values. `valid: true` on a well-formed but unresolved review record does not
   count. Report raw/schema validity and unresolved counts separately.
2. **At least 4/6 are accepted on human semantic review.** Nirwan reviews all
   six unmodified answers against the supplied question, including mechanically
   invalid answers. Acceptance requires faithful requests, entities, roles,
   allocation/observation relationships, quantities/denominators, timing,
   breeding statements, assays, ambiguity and missing/unsupported information.
   Source-supported unknowns or alternatives are allowed; invented facts,
   consequential omissions or wrong relationships are not. A correction or an
   unresolved review decision is not an acceptance for this bar.

Use fixed denominators of six. Missing/truncated answers are not passes and are
not replaced. Human review pending is not acceptance. Report the intersection
(validated AND semantically accepted), as well as both separate counts; the two
sets may differ. Only their intersection could be considered for later approved
labels. Meeting both thresholds still does not authorize the 60-question pilot,
training, or deployment. Token gates remain separate: 700 minified tokens per
teacher target and p95 <=640, raw teacher cap 1,536, and eventual student serving
limits must be measured in serving mode. Do not waive a size failure because the
4/6 thresholds are met.

**If either threshold is missed: stop prompt tuning.** No prep5 prompt iteration,
no dropping the difficult cases, and no bulk labelling. Instead compare the three
substantive alternatives below and request a decision before new GPU work.
An infrastructure failure is reported as incomplete, not a teacher success or
an excuse for automatic retry; diagnose it separately without changing prompts.

## Comparison required if prep4 misses the bar

These are plans and workload assumptions, not measured model-performance claims.
No new teacher, reduced schema or agreement-filter job is authorized here.

| Alternative | What must be compared | Estimated human review work |
|---|---|---|
| Larger free/open-weight teacher | Same full 0.1.4 contract and predeclared evaluation; measure semantic accuracy, evidence resolution, output length, runtime and actual peak GPU memory. Download only on the login node; prove fit on one 96 GB GPU with context/KV/runtime overhead before claiming compatibility. Quantization may be needed; no specific candidate is selected yet. | Assume 4–5 minutes per full reading: 24–30 minutes for six, or 67–83 hours per 1,000 candidate labels, before correction/adjudication. A stronger teacher may reduce corrections, but that saving is not established. |
| Reduced first-stage reading | Limit stage one to request, organisms, factors, units, counts and missing. Compare accuracy on those shared fields and separately record information deferred to later stages. Retain raw source and do not drop breeding, timing, response, assay or power information from the eventual study; no downstream design until required later stages are complete. | Planning hypothesis: 2–3 minutes per stage-one reading, or 12–18 minutes for six / 33–50 hours per 1,000. Later-stage review is additional; this is not a whole-study cost claim. |
| Two-pass agreement filter | Two predeclared nonidentical views, not two identical greedy calls. Require both canonical passes and semantic agreement after entity alignment; preserve conflicts and invalid outputs. Never choose one convenient answer. Shared mistakes can survive agreement. Measure retention and errors by study structure; keep semantic review of every retained label. | Assume 5–8 minutes to review a retained pair. For N candidates and retained fraction a: N*a*5–8 minutes, plus audits of disagreements. At a hypothetical 60% retention of 1,000 candidates, 600 retained labels require 50–80 hours; 1,000 retained labels require 83–133 hours and more generation. Retention is unknown. |

These estimates exclude selection, engineering, downloads, annotation corrections
and later-stage work. Record actual review minutes and correction counts in the
comparison; do not extrapolate savings from agreement or parameter count alone.
Use a common newly reserved dev comparison set and a fixed rubric. Report shared
field accuracy AND full-study coverage so the smaller schema is not credited
for silently omitting work. Stronger-teacher memory fit needs a measured smoke
check; nominal weight size alone is insufficient.

Agreed first fallback to investigate: **the reduced first-stage reading**.
The observed outputs expose graph/reference, unsupported-fact and size problems;
a smaller task is a plausible structural change, not a demonstrated solution.
If prep4 misses the bar, investigate this option first while comparing the other
two before bulk labelling. Agreement filtering alone is not a cure
for systematic shared errors. The free 1.5B serving target remains unchanged.

## Recorded prep2/prep3 evidence

Both raw run folders are now available and have been independently checked at
the software level. The committed [audit](audits/README.md) reproduces all eight
saved results and checks their input hashes. Original results remain 0/2 in
prep2, and 0/4 main plus 0/2 regression in prep3. No historical answer has been
repaired or re-scored under 0.1.4. Human semantic acceptance is separate.

The following retains the historical preparation and larger-pilot proposal.

## Authorized prep3 amendment

After reported prep2 job 2182158 passed decoder checks but both answers failed
canonical evidence checks, the owner authorized six single-pass dev answers:
four structurally different cases as the main diagnostic and the original two
as regressions. The new prompt/examples, pinned selection and exact commands
are in [pilot_prep3/README.md](pilot_prep3/README.md). Use minified r3 output size
for the teacher target gate; retain raw counts and the 1,536 generation cap.
Schema/validator/decoder contracts remain unchanged. No repairs or retries.
At prep3 preparation time the raw prep2 folder had not arrived; it has since
been audited as recorded above. The 60-question pilot below remains unauthorized. A six-case technical pass
still needs human review and does not establish generalization or serving fit.

The following preserves the earlier two-question preparation and pilot proposal.

The owner accepted 0.1.2 and authorized preparation steps 1 and 2 only. After
job 2174509 stopped at enforcement, the owner approved **0.1.3 / xgrammar-r1**:
path/order fixes, provably equivalent union conversions, and mandatory hard
post-generation rejection of duplicate alternatives. The independent r1 check
then found four escaped-path failures. The requested
**xgrammar-r2** narrows generated missing-field paths to the documented ASCII
character set while preserving canonical 0.1.3 and frozen r1. Have the reviewer
rerun XGrammar locally before submitting another GPU job. Current scripts and commands
are in [pilot_v013/](pilot_v013/README.md); historical `pilot/` files are unchanged.
Local token measurement and software tests have run. The revised cluster check
and two teacher answers still await submission. No 60-question pilot has
started. The separately held fresh human test remains unseen. A pilot may reveal
the need for a subsequent version, which would be agreed before scaling labels.

## First gate: schema compilation and two-question dry run

Before the 60-question run, select **two dev questions from that planned sample**:
one with units/counts and one with a nested population/stage or genuine ambiguity.
They remain development material. Do not substitute fresh or protected tests.
The frozen canonical compact 0.1.3 schema contains **23 `oneOf`, 125 `$ref`, and 14
`pattern` keys**. JSON Schema validity in this repository does not prove that a
vLLM decoder supports or enforces these features.

On the cluster, the proposed checks are:

1. Record the installed vLLM 0.33 build, structured-output backend/version,
   tokenizer/model revision, schema hash and generation settings. Confirm the
   actual versions rather than relying on an environment name.
2. Reproduce and hash-check the explicit xgrammar-r2 decoder projection, then
   compile it through `structured_outputs`, with no plain-generation fallback.
   Capture failures/warnings. Retain strict unions and `uniqueItems` in canonical
   validation. The 23 decoder unions are converted only after disjoint-type proof;
   only alternatives uniqueness is deferred to a mandatory hard check. Record the
   decoder-only path narrowing separately: seven probes must pass, including
   rejection of Unicode and four escaped-character paths that remain canonically
   allowed. These are narrowing checks, not canonical enforcement.
3. Test backend grammar acceptance/token masking with known valid and deliberately
   invalid fixture continuations: unknown keys in closed objects, wrong types,
   invalid enum values, malformed IDs (`pattern`), and each union branch. Use
   the backend's matcher/mask interface where available. Merely asking a model
   to break the schema and observing a valid response does not prove enforcement.
4. Verify duplicate-alternative counterexamples fail the actual post-generation
   validation path. Report their decoder acceptance as a limitation, not as
   passing enforcement. Unexpected unsupported features still block.
5. Generate both dev answers with the decoder schema and production-intended token
   limits; record raw output, finish reason, tokens and time. Run an independent
   JSON Schema check, expansion and the full semantic validator on both outputs.
   Review the answers manually. Entity-reference consistency, count meaning and
   evidence provenance are full-validator responsibilities, not decoder promises.

If compilation fails, any decoder-enforced feature fails, or the mandatory
post-generation rejection checks fail, **stop before generation and the pilot**.
First try an explicitly versioned, equivalent decoder schema (for example local
reference inlining), preserving closed objects, enums, patterns and union meaning.
Check equivalence against valid and invalid fixtures and record both schema hashes.
If equivalence cannot be demonstrated, propose a new contract version or a supported
backend for review. Do not silently remove constraints or present post-validation
as constrained decoding. Any proposed unconstrained teacher fallback must be
named, separately measured and approved before bulk labelling.

The authorized implementation and exact cluster commands are in
[pilot_v013/README.md](pilot_v013/README.md). Passing two questions is a compatibility gate,
not an accuracy claim. A decoder failure stops before any teacher answers; all
review flags require the owner's sign-off even if the full record is valid.

## Sample and teacher

Propose **60 permitted development questions: 40 from dev, 20 from dev2**. Select
by source-study/question family, keeping variants together. Seek 12 cases in each
of five overlapping review categories: breeding and generation origin; unit
nesting/repetition; counts and denominators; factors versus outcomes/ambiguity;
assays and analytical goals. Document any category shortfall rather than silently
replacing a question with generated text. These are development labels only;
none enters student training. Train material would be labelled separately later.

Use the supplied Qwen2.5-32B-Instruct teacher through vLLM 0.33
`structured_outputs`, on `gpu_partners` / `short_gpu` / `rtx_6000_pro:1`, with
the existing offline model cache and `/usr/local/usrapps/maize/ntanduk/biodes-gpu`
environment. This is the owner's supplied configuration, not a job tested here.
The owner submits jobs and transfers uniquely named outputs to the Mac.

Two passes per question: **120 teacher outputs**, with independently ordered
worked examples. Label only the question; never let surrounding paper methods
fill facts absent from it. Supply the compact schema through constrained decoding;
do not paste the large schema into the student system prompt. A decoder constraint
is not a semantic label check.

## Review procedure

**Primary reviewer: Nirwan Tandukar (owner).** Reserve approximately **8–10 hours**
for 60 questions × two teacher outputs (120 readings), including evidence checks
and corrections; difficult population/unit cases may take longer. This is a
planning estimate, not measured review throughput.

**Second reviewer for the 12 independent double reviews: unassigned.** The owner
will nominate a labmate or other qualified reviewer before those reviews start.
Allow roughly 1.5–2 hours for that reviewer plus 0.5–1 hour for reconciliation.
No colleague has been contacted or assigned without permission. If no independent
reviewer is available, record the limitation and do not claim independent double
review or automatically pass that pilot acceptance gate.

1. Preserve both raw outputs and their token/finish-reason metadata. Reject any
   truncation or invalid JSON; never silently drop fields or examples to fit.
2. Expand each result and run the full validator. Retain errors, review flags,
   normalized values, missing fields and evidence spans in the review bundle.
3. Compare complete readings, ignoring incidental IDs/order after alignment.
   Agreement must cover units, roles, count scope, stages, mating origin, goals
   and alternatives—not just the goal name. No automatic “one valid pass wins.”
4. A human reviews **all 60 questions and both readings**, prioritizing failures
   and disagreements but also inspecting agreement cases. Assign accept,
   correct, unresolved/ask, or unsupported; record every correction's reason.
5. Independently double-review 12 cases (two from each category plus two random
   agreements), reconcile differences, and revise annotation guidance through
   a new version if necessary. If a second reviewer is unavailable, report that
   limitation rather than call a repeat review independent.

The eight original and four numeric public fixtures are regression checks, not an evaluation set. Existing
handwritten v1–v3 are development benchmarks. No protected tests, locked material,
or the owner's fresh human test may be used for selection, teacher examples,
generation, review-driven tuning or training.

## Proposed token budgets

These are pilot gates, not changes to `intent/` or the live Space. Exact measured
fixture sizes and the proposed short instruction length are in `TOKEN_COUNTS.md`.
The old intent-only instruction prompt is not suitable for whole-study training.

| Stage | Proposed budget and handling |
|---|---|
| Teacher pilot | 8,192 total tokens, at most 1,536 generated; cap teacher instructions plus worked examples at 5,000 and question at 512, leaving 1,144 for framing/headroom. Log actual chat-template tokens. |
| Initial 1.5B training design | Retain 2,048 total **only if** the new system prompt is <=512, question <=384, compact answer <=1,024 and chat framing <=64 (1,984 total, 64 spare). Measure every serialized chat; never use truncation to enforce fit. |
| Serving acceptance target | Aim for p95 compact output <=640 and **every pilot output <=700**, so the current generation ceiling can accommodate this pilot without changes. Measure complete outputs, not truncated generations. |
| If longer cases exceed those budgets | Stop the size gate. Consider a shorter equivalent format or propose a 1,024-output serving cap and 4,096-token training contexts after measuring latency/memory. No such changes are authorized or made here. |

The historical 0.1.1 proposal prompt is measured as text; the 0.1.2 proposal and
actual chat framing must be counted before submission
with the eventual training template. If it exceeds 512 tokens, shorten it before
the pilot or explicitly re-budget; don't count schema text as free prompt tokens
if an engine actually inserts it. A 7B reference may later diagnose extraction
errors, but cannot substitute for testing the deployable 1.5B student.

## Decision after the pilot

Report valid-JSON rate, expansion/validation rate, evidence violations, invented
values, per-field and whole-study correctness against human-reviewed labels,
two-pass agreement, ambiguity handling, and errors by category. Also report
input/output token min/median/p95/max, truncations, and teacher runtime. Sixty
questions are a workflow pilot, not a generalization claim.

Proceed to larger train-only labelling only after review finds the conventions
usable, all accepted records have valid evidence and numeric provenance, and
the token gates are met or a revised budget is approved. Measure the future 1.5B
student on development data for completion rate, extraction quality, latency
and free-hosting limits before any deployment decision. Fixture size alone does
not establish that a model is reliable or fast enough.

## Student evaluation must match serving

The current Space uses unconstrained Transformers `generate` (`do_sample=False`,
default 700 new tokens). A constrained vLLM teacher/evaluator result cannot stand
in for that serving mode. Before choosing a student, run a paired development-only
evaluation with identical 1.5B weights, tokenizer, whole-study prompt, questions
and output ceiling in both modes:

- **Unconstrained serving baseline:** reproduce the Space's generation and stopping
  behavior. Score raw strict JSON validity separately from any extraction/parsing
  helper, then compact-schema validity, expansion/full validation, and semantic
  correctness against reviewed labels. Do not repair outputs invisibly or discard
  failures from the denominator.
- **Constrained candidate:** investigate a compatible Transformers constraint path
  (for example xgrammar or outlines) for the Space. Compile/enforcement-test the
  same frozen schema and run the same evaluation. Package availability, integration
  compatibility and ZeroGPU behavior are not established by this plan. If this
  mode cannot run, report it as **not run**, not as passing or equivalent.

Report both modes side by side: raw/schema/full validity rates, numeric/evidence
errors, field and whole-study accuracy, truncations, output-token distribution,
warm/cold latency and p50/p95 latency, GPU memory and duration/timeout behavior.
Retain invalid raw outputs and failed-run counts. Evaluate generation limits and
the free-hosting budget as deployed, not only on a large cluster GPU.

Choose a serving mode only after these results. If the Space remains unconstrained,
its unconstrained result is the acceptance result; constrained scores are auxiliary.
If constrained serving is selected, that integration requires separate approval
and a measured Space smoke test. No Space/app change or student evaluation is part
of the current work. The owner's fresh human test remains separate until model,
prompt, decoding mode and acceptance criteria have been fixed.

Every future artifact must use schema/prompt version and job ID in its name and
exclusive creation; a resumed job reads older artifacts and writes a new run.
Review and model selection happen on development material. The fresh human test
is evaluated only after selection and pre-registered criteria; once its failures
inform revisions, it is no longer a fresh final test.
