# Frozen annotation changes: 0.1.2

This version inherits the study meanings and compact format of
[0.1.1](ANNOTATION.v0.1.1.md), with two numeric changes below. The old schemas,
conventions, numeric rules, fixtures and token reports are retained. Full 0.1.2
normalizations use arithmetic rule version `2`; the original 0.1.1 implementation
and rule version `1` continue to validate historical records.

## Explicit numbers need numeric evidence

In 0.1.2 an explicit numeric fact must cite an actual numeric expression in its
own evidence. `{ "v":7, "e":"randomized plots" }` is an error
(`number_without_evidence`). A number elsewhere in the question cannot support it.
This check applies to every numeric fact, not only count amounts.

A genuinely inferred numeric fact must use `s:"implied"`, with exact evidence
for the interpretation. For example, two plots inferred from “a pair of plots”
is reviewable, not automatically verified. The expander never changes explicit
to implied to rescue an invented value and never guesses an omitted numeric `v`
from such wording. This is **not** permission to fill missing counts with defaults.
Prefer omission when the text does not support an inference.

`implied` also does not excuse a contradiction: value 7 with evidence “three
plots” fails arithmetic validation in either status. Implied facts always retain
an interpretation review flag. For unparseable but visibly numeric expressions
(such as `F5`, `one hundred`, fractions or a range), supplied values remain
unverified and require review, as in 0.1.1. Lexical presence of digits/number words
is not proof of numerical meaning or count scope. `--strict` rejects these review
cases; structural `valid:true` is never approval to execute a design.

## Thousands separators

Rule version 2 additionally parses comma-grouped numeric literals. The first
group has 1–3 digits and no leading zero; each subsequent group has exactly
3 digits. Thus `1,000` -> 1000, `10,000` -> 10000, and `1,000,000` -> 1000000.
An optional sign, decimal part or scientific exponent follows the existing
numeric-literal rules. The destination's type and range still apply: a fractional
number of independent units is not an integer count.

The derived record preserves the exact grouped source string and its Unicode
span, adds operation `thousands_separator`, and records the normalized value.
It is independently recomputed by the full validator. Combined arithmetic
records all operations in order (for example thousands removal, then dozen
multiplication or percent-to-proportion conversion).

Malformed groups (`12,34`, `1,000,00`, `1000,000`) and fragments cut from a larger
number are not parsed as smaller valid numbers. Numeric ranges such as `5-10`
are not converted into a single endpoint. Unsupported grouping/locales remain
reviewable; no decimal-comma or space-grouping convention is guessed.

Percentages still normalize **only** in the typed probability fields listed in
the numeric rule file. They cannot automatically become counts or percentage
effects. Existing forgery and provenance checks remain in force.

## Examples and version selection

`examples/v0.1.2/` contains four hand-authored software fixtures: power
percentages, dozen plots, thousands of lines/cells, and an implied pair count.
Each includes source, compact, and expanded full JSON, including provenance.
These are public development examples, not teacher labels or fresh human tests.

`codec.py expand` selects the version named by the compact document. Compaction
preserves 0.1.1 or 0.1.2 by default; historical 0.1.0 inputs still default to
0.1.1 for compatibility. Use `compact --version 0.1.2` for an explicit upgrade.
Upgrades run the new validation and can reject a formerly review-only explicit
number. No stored file is migrated or overwritten automatically.

`CONTRACT.v0.1.2.json` freezes the new schemas, numeric rules and conventions.
Subsequent semantic changes require another version. The pilot remains a plan;
the decoder dry run and serving-mode evaluations have not been executed.
