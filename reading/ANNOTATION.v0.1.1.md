# Frozen annotation and wire conventions: 0.1.1

The roles, relationship semantics, worked interpretations and StudySpec mapping
in 0.1.0 are retained. [ANNOTATION.md](ANNOTATION.md) remains the historical 0.1.0
contract. This document supersedes its number-word/percentage restrictions and
adds the compact wire format. Existing 0.1.0 files retain their original validator
behavior; the new format expands to canonical **0.1.1**, with the same study
fields plus a top-level `normalizations` ledger. This version increment is needed
because the closed 0.1.0 schema cannot hold that ledger.

## Compact model output

The model emits `{ "v": "0.1.1", "r": [readings], "a": [ambiguities] }`.
`a` is omitted when empty. Each reading has an `id`, a `study`, and an optional
presentation `label`. A missing label expands to `Reading <id>`. No choice is
automatically selected. Two readings still require a grounded ambiguity.

The original source text and ID are supplied separately by the caller. The model
must not echo, rewrite, or replace them. Inside a study, absent fields mean
`not_stated`; empty lists and null population are restored mechanically. Entity
IDs and clarification metadata remain required. Canonical field names are kept
for readability; only the envelope and repeated fact/evidence keys are shortened.

| Full fact | Compact fact |
|---|---|
| Explicit value with evidence | `{"v":"selfing","e":"Self"}` |
| Text copied literally | `{"e":"nitrogen efficiency"}` |
| Copied text from fragments | `{"e":["low","phosphorus"]}` -> `low phosphorus` |
| Numeric value from one supported expression | `{"e":"three genotypes"}` -> 3 |
| Implied interpretation | `{"v":"grouping","e":"between lines","s":"implied"}` |
| A repeated quote, second occurrence | `{"e":{"q":"wild-type","n":2}}` |
| Unknown | Omit the fact entirely |

`s` can only be `implied`; absence means explicit. Booleans require `v`. Enum or
reference values require `v` unless the exact quote is itself the permitted
value/ID. The expander does not infer enums from wording. For multiple evidence
fragments, use an array containing strings or occurrence objects. A unique quote
must be a string; a repeated quote must use `{q,n}`, including for occurrence 1.
Occurrence matching and Unicode offsets follow 0.1.0, including overlapping
matches. Evidence is always checked against the supplied source.

Omitting numeric `v` is allowed only when the evidence identifies one supported
numeric expression. If several quantities are cited, narrow the quote or supply
the intended value; the validator still cannot establish semantic count scope.
No field may be dropped merely to meet a token limit. Incomplete or truncated JSON
is rejected, never treated as a partially valid study.

`codec.py` validates the compact schema, restores the canonical shape, performs
arithmetic normalization, and invokes the full validator. Compaction preserves
every supplied fact, quote, occurrence, label, and clarification from the eight
original examples. No biology vocabulary, prompt routing, defaults, StudySpec
generation, or model call is involved.

## Deterministic numeric normalization

The arithmetic vocabulary is versioned in `number_rules.v1.json`. It contains
zero through twenty, `dozen`, and the structured fields that mean probabilities.
This is numerical grammar, not biological vocabulary or rules that read a study.
Only cited evidence is considered, and conversions are recorded separately.

- `three` -> 3; `a dozen`/`dozen` -> 12; `two dozen` -> 24; `3 dozen` -> 36.
- Decimal/scientific literals retain their numerical value.
- In `power_inputs[].amount`, only when the expanded `name` is `alpha`,
  `target_power`, `p_reference`, `p_treatment`, `attrition` or `event_probability`,
  an explicit percent sign or `percent` divides by 100: `90%` -> 0.9,
  `60%` -> 0.6, `twenty percent` -> 0.2.
- An existing proportion such as 0.90 is not divided again. Bare 90 in a
  proportion field is out of range; no percent is inferred. A model-supplied
  `v:90` with evidence `90%` is rejected, not silently repaired. Use `v:0.9`
  or omit `v` so the expander performs the documented arithmetic.
- Percentages do not support counts, generations or other non-proportion fields.
  Fertilizer concentration, percent change and percent CV are not automatically
  proportions under this rule. Preserve their units or request a contract extension.
- Filial notation, fractions, large written numbers and unsupported compounds
  require review. Supported fragments of `twenty-one`, `one hundred`, or `half a
  dozen` must not be converted into the wrong count. `F5` is not five selfing cycles.

Every derived conversion has a record containing the target JSON Pointer,
numeric-rule version, exact source expression, Unicode span, operation(s), and
result. For example, `three` has operation `number_words`; `90%` has
`percent_to_proportion`. These records are written by the expander, never by the
model. The canonical validator independently recomputes the ledger and rejects
missing, altered, duplicated or invented records. Fact status remains about
whether the original fact was explicit/implied; normalization provenance records
the deterministic conversion separately.

Structural validity still does not establish that an extracted role or count
scope is scientifically correct. Unknowns, unsupported arithmetic, ambiguity and
implied readings retain their existing review/clarification behavior.

## Freeze

`CONTRACT.v0.1.1.json` hashes both new schemas, numeric rules and these conventions.
These are frozen for the proposed pilot. Future semantic/format changes require
a new version and a migration decision; do not silently edit the frozen files.
Implementation bug fixes must continue to satisfy this contract. The proposal
prompt and pilot budgets are development plans, not a deployed model release.
