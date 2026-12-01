# Numeric worked examples, version 0.1.2

These four hand-authored fixtures demonstrate conversion paths independently
of the unit-test code. No paper or test dataset was read to write them. For each
name, `.source.json` is the original `{id,text}`, `.compact.json` is the model
format, and `.full.json` is its deterministic expansion.

| Name | Expected result |
|---|---|
| `power_percentages` | `power_inputs` reference/treatment probabilities become 0.9 and 0.6 from 90% and 60%. Two `percent_to_proportion` records preserve evidence and spans. |
| `dozen_plots` | `two dozen` becomes 24 total plots; one `dozen` provenance record. No replicate-per-group claim is made. |
| `thousands_lines_cells` | 1,000 lines and 10,000 cells become 1000 and 10000, with two `thousands_separator` records. No cells-per-line allocation is invented. |
| `implied_pair` | Two plots per pair is supplied as an implied interpretation of “pair of plots”. No numeric normalization is invented; review remains required. Making the amount explicit produces `number_without_evidence`. |

Examples intentionally leave unrelated study details unknown. They pass structural
validation; the implied example must fail `--strict` because human review is still
needed. Reproduce an expansion from the repository root:

```sh
reading/.venv/bin/python reading/codec.py expand \
  reading/examples/v0.1.2/power_percentages.compact.json \
  --source reading/examples/v0.1.2/power_percentages.source.json
```

The source and checked-in files are never modified by this command. Tests compare
the generated object to the checked-in full record, including every normalization.
