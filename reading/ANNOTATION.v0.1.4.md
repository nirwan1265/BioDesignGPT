# Study-reading 0.1.4: evidence resolution and complete mechanical diagnostics

This is an implementation candidate for review, not a deployed reader or a
validated teacher run. Canonical and compact 0.1.0–0.1.3 files, validators,
arithmetic modules, prompts and run outputs remain unchanged. No historical
answer is upgraded or re-scored automatically.

## Model-facing contract

The compact shape is unchanged except for `v: "0.1.4"`. Facts still use `v`, `e`
and optional `s: "implied"`. Omit unknown fields. Evidence is an exact quote,
fragments, or `{"q": quote, "n": one_based_occurrence}`. The model does not write
spans or candidate lists. The full canonical record is built deterministically.

Evidence is case-sensitive, with no spelling, Unicode normalization, case folding
or inferred words. Lexical edges use Unicode letters/numbers, underscore and
combining marks. A quote cannot cut a word at its first/last word character.
Digit-expression boundaries also prevent cutting decimal, signed, exponent,
comma-grouped, percentage, range, fraction and ratio expressions. Thus `13` in
`113` or `G13`, and `25` inside `6.25`, are not eligible. This lexical protection
is not permission to evaluate ranges/fractions or extend arithmetic rule v2.
Whole malformed/unsupported expressions may be quoted but cannot silently yield
a new quantity. Unsupported arithmetic with an omitted value remains pending.
No biological vocabulary or model-tokenizer boundaries are used.

Matches are ordered by start offset. In 0.1.4, `n` selects among **eligible**
matches, not raw substring occurrences. An explicit `n=1` is accepted for one
eligible match; normally omit it. Zero matches or an out-of-range occurrence
is a hard error. Old occurrence numbering remains unchanged in old versions.
Do not change an old record's version string to migrate it: preserve its old
source span and explicitly review any reannotation under the new policy.

## Full canonical evidence and pending records

The root records `evidence_policy: "lexical_numeric_v1"`. Each evidence piece has:

- `quote`: the original exact quote;
- `requested_occurrence`: model-supplied n, or null;
- `resolution`: resolved, ambiguous, absent, or invalid_occurrence;
- `candidates`: every eligible `{start,end}` pair in original Unicode codepoints,
  with end exclusive;
- `span`: the chosen candidate, or null.

One candidate without n is selected automatically. Several candidates without n
remain ambiguous, with **no selected span**. Absent/invalid-occurrence metadata
is retained for diagnostics, not accepted as valid evidence. The validator
recomputes every candidate, resolution and span; editing, deleting or forging
provenance is an error.

A supplied value with ambiguous evidence remains provisional. If a numeric value
was omitted, do not compute it from an arbitrarily selected occurrence. Its full
fact has `value: null`, the original explicit/implied status, and nonempty
unresolved evidence. This is distinct from `not_stated` with empty evidence.
A resolved but unsupported numeric expression also leaves an omitted quantity
pending. Booleans require an explicit v; their missing values are hard errors.
No zero, default or inferred quantity fills a pending value.

Only resolved evidence can produce a derived normalization record. Arithmetic
and operation names remain v2. The adapter maps the selected lexical span to its
original raw occurrence solely to call frozen arithmetic; it does not re-index
old records. Contradictions can still be rejected across all ambiguous candidates
without selecting one. Percentages cannot supply counts/non-proportion quantities.
The normalization ledger is recomputed and must match exactly.

## Validation, review and downstream eligibility

`valid` means the canonical record has no mechanical hard errors. It may still
contain unresolved evidence or numeric values retained for review.
`canonical_pass` additionally requires all evidence and pending values resolved.
**Use canonical_pass, not valid alone, for the prep4 4/6 validation threshold.**

`review_required` reports interpretations, ambiguous evidence, unsupported
arithmetic and other review items. Every answer also requires human semantic
review, even when that list is empty. These offline validators have no human
sign-off input and always report `training_eligible: false`; no record becomes
an approved label merely by passing code. Ambiguous or pending records cannot
enter training or StudySpec construction. A future approval/export step must
verify resolution, mechanical validity and the owner's semantic sign-off.

Explicit human evidence resolution creates a separately version/job-named review
artifact; never edit a model's raw output or retroactively count it as a pass.
No such approval/export or StudySpec integration is implemented here.

## Relationships stay typed

**Treatment allocation belongs in factor.applied_to; grouping/blocking or
measurement attributes belong in factor.observed_on; unit.parent may reference
only another unit.** Entity IDs do not change kind merely because their names
sound like biological groups.

The synthetic `typed_relationships` example demonstrates:

- stimulus.applied_to -> wells;
- batch.observed_on -> wells;
- cells.parent -> wells.

A factor must not become a unit's parent, and grouping/blocking does not imply
treatment assignment. Forward references are allowed; unknown/wrong-kind IDs,
duplicate IDs and unit cycles remain errors. Existing level-copy, count-scope,
normalization, population, goal and missing-pointer checks are retained.

`missing` targets must resolve to genuinely unfilled fields. They cannot point
at a supplied value (including false/zero), or at a field absent from the schema.
Use supported implied facts for interpretations; do not simultaneously assert
an uncertain denominator and call that same denominator missing.

## Preflight diagnostics and limits

Preflight lists all shape errors. Once shape is safe to process, it resolves
all evidence, checks quantities, and runs the independent structural rules even
if earlier quotes fail. It can therefore report absent evidence, wrong parent
types, unsupported quantities, filled missing targets and nonexistent pointers
in one report. It never changes evidence, guesses IDs, moves relationships,
repairs answers, or certifies scientific meaning.

Unsafe shapes are reported with `structural_checks_complete: false`; do not call
that full coverage. A diagnostic `reading` accompanied by errors is not an
accepted output. The CLI exits 2 for hard errors, 3 for unresolved evidence/value
review, and 0 for canonical_pass. `--strict` validation also exits 3 for other
review flags. Exit 0 still requires semantic review and does not authorize a job.

No decoder schema/profile, prompt tuning, fresh dev selection or prep4 SLURM job
is included. Those require the reviewed contract and the predeclared stop rule in
PILOT_PLAN.md. The six prep3 questions must not be used to tune another prompt.
