# Synthetic 0.1.4 contract examples

These are hand-authored invariant fixtures, not teacher labels, dev questions,
or changes to prep2/prep3 answers. No model prompt has been tuned on them.

| Example | Expected result |
|---|---|
| `numeric_boundary` | The standalone 12 is resolved without counting the substring inside 112 |
| `unresolved_number` | Both occurrences of three are retained; no chosen span or numeric value; canonical_pass false |
| `selected_occurrence` | Explicit n=2 resolves the same synthetic phrase and records number-word arithmetic provenance |
| `typed_relationships` | Allocation and blocking point from factors to wells; cells' parent is wells; unfilled stimulus levels are a valid missing target |
| `multiple_errors` | Five independent hard errors: absent quote, contradictory number, factor-valued parent, filled missing target, nonexistent missing pointer |

Valid examples have source/compact/full triplets. The invalid case has a source,
compact input and preflight report; its diagnostic reading is not a valid label.
The selected-occurrence example is separately authored, not an automatic repair
of the unresolved fixture. Stored forms round-trip through the unchanged facts
and the versioned resolver. All records still require semantic review before
any future use as training material.
