# Worked examples (software fixtures, not a fresh test set)

All eight questions and annotations are hand-authored development material.
The sorghum question reproduces the owner's supplied failure case. The other
questions were written for the contract, without reading paper/test datasets or
calling a model. These are not predictions or scientifically complete designs.

| JSON file | Expected interpretation and limits |
|---|---|
| `sorghum_inbreeding.json` | Original question: five breeding cycles, followed by final-generation nitrogen-efficiency measurement. No nitrogen or generation treatment. Mating method, starting material, line count, units and analytical comparison remain unresolved. Inbreeding is not automatically selfing. |
| `sorghum_explicit_selfing.json` | Explicit F1 starting lines, 20 lines, five selfing cycles and SSD. Final-generation measurement is a later stage. Founder genotypes, experimental replication and assay are not invented. This is a contrast with the original case, not an automatic completion of it. |
| `mouse_knockout_mating.json` | Female knockout/wild-type groups; eight females per genotype. Wild-type males are mating partners, not a second sex treatment. Pregnancy rate is measured on females. Independence/housing, outcome encoding and randomized allocation remain open. No parent-child containment between mating partners. |
| `nitrogen_efficiency.json` | Nitrogen efficiency is only the response; 12 plants is a total count. No nitrogen-rate factor or unstated contrast. |
| `nitrogen_rate.json` | Nitrogen at 0 and 50 kg N/ha is applied to independently randomized plots; four plots per rate. Nitrogen efficiency remains the response. The primary-response designation is not guessed. |
| `ambiguous_nitrogen.json` | “Nitrogen response” could name a measured trait or a response to applied nitrogen. Two complete candidate readings preserve lines A/B and ask the user. The applied reading has no invented rates. Its numeric-scale interpretation is explicitly implied and reviewable. |
| `unnamed_levels.json` | Three maize genotypes are mentioned, but no names. Preserve the count and an empty level list. `three` -> 3 is flagged for numeric review rather than accepted through a number-word extractor. |
| `nested_repeated_units.json` | Six plants within each of three pots, the same plants observed on days 1 and 7. Keep nesting and repetition; do not call the observations independent replicates. Treatment allocation and experimental unit are not stated. |

All facts have evidence or an explicit unknown state. Category labels can be
normalized; level names are copied exactly. Implied facts, ambiguous readings and
unsupported numeric normalization cause review flags, so not every example is
expected to pass `--strict`. The harness checks those flags as well as validity.

The tests also mutate these fixtures to exercise invalid references, fabricated
evidence/levels/numbers, cycles, wrong count denominators, duplicate IDs, missing
fields, invalid JSON, and shape violations. Deliberately wrong objects are built
in test memory; they are not mixed into the valid worked examples.
