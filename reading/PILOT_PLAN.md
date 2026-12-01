# Teacher-labelling pilot — plan only

No questions have been selected or labelled, no model inference has run, and no
SLURM jobs have been written in this change. The separately held fresh human test
remains unseen. The compact/canonical 0.1.1 contract is frozen; a pilot may reveal
the need for a subsequent version, which would be agreed before scaling labels.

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

The eight public fixtures are regression checks, not an evaluation set. Existing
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

The proposal prompt is measured as text; actual chat framing still needs counting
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

Every future artifact must use schema/prompt version and job ID in its name and
exclusive creation; a resumed job reads older artifacts and writes a new run.
Review and model selection happen on development material. The fresh human test
is evaluated only after selection and pre-registered criteria; once its failures
inform revisions, it is no longer a fresh final test.
