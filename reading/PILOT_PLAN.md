# Teacher-labelling pilot — plan only

## Authorized prep3 amendment

After reported prep2 job 2182158 passed decoder checks but both answers failed
canonical evidence checks, the owner authorized six single-pass dev answers:
four structurally different cases as the main diagnostic and the original two
as regressions. The new prompt/examples, pinned selection and exact commands
are in [pilot_prep3/README.md](pilot_prep3/README.md). Use minified r3 output size
for the teacher target gate; retain raw counts and the 1,536 generation cap.
Schema/validator/decoder contracts remain unchanged. No repairs or retries.
The raw prep2 folder has not yet arrived for independent review. The 60-question
pilot below is still a plan, not authorized work. A six-case technical pass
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
