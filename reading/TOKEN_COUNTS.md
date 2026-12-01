# Measured token counts — reading 0.1.1

These are actual tokenizer counts, not character estimates or model-generated
outputs. Tokenizer: `nirwan1265/biodes-intent-1.5b-r3`, revision
`d2cd1b554afa39505534cae6150b556ffb532064`, `hf/tokenizer.json` SHA-256
`3fd169731d2cbde95e10bf356d66d5997fd885dd8dbb6fb4684da3f23b2585d8`.
Only tokenizer/config/prompt files were downloaded; no model weights or inference.

Both formats are serialized with `ensure_ascii=False`, separators `(',', ':')`,
and counted with `tokenizers==0.22.1`, `add_special_tokens=False`. Pretty-printing
inflates output unnecessarily and is not included. Original source text is part
of the full record; compact expansion receives it from the caller rather than
requiring the model to copy it. Both preserve all eight examples' facts, evidence,
occurrence choices and clarifications. The new full record also holds derived
normalization provenance.

| Example | Question chars | Original full 0.1.0 | Expanded full 0.1.1 | Compact 0.1.1 |
|---|---:|---:|---:|---:|
| Ambiguous nitrogen | 48 | 1,310 | 1,314 | 325 |
| Mouse knockout mating | 121 | 1,314 | 1,318 | 509 |
| Nested repeated units | 73 | 1,099 | 1,103 | 363 |
| Nitrogen efficiency | 49 | 617 | 621 | 194 |
| Nitrogen rate | 125 | 1,026 | 1,030 | 372 |
| Explicit sorghum selfing | 127 | 1,202 | 1,206 | 491 |
| Original sorghum inbreeding | 106 | 855 | 859 | 303 |
| Unnamed levels | 41 | 574 | 623 | 145 |
| **Total** | | **7,997** | **8,074** | **2,702** |

Compact output is 33.5% of the expanded total: **66.5% reduction**. All eight
fit under the existing 700-output-token ceiling; the largest leaves 191 output
tokens of margin. This is evidence about these fixtures, not real-question
length distributions, model reliability, GPU duration or latency.

`PROMPT_PROPOSAL.txt` is **434 tokens** by the same tokenizer. By comparison,
the downloaded r3 intent `prompt.json` system text is 1,299 tokens; it remains
unchanged and is not reused as the proposed whole-study prompt. Question tokens,
system tokens, chat framing and answer tokens all count toward training context.
The actual future chat template/framing and teacher few-shot prompt must be
measured before pilot submission. No framing or full schema text is included in
the output-only table above.

## Reproduce offline

Install `reading/requirements-token-counts.txt`, then provide the same local
pinned tokenizer and the manifest in `reports/`:

```sh
reading/.venv/bin/python reading/measure_tokens.py \
  --tokenizer /path/to/hf_tokenizer.json \
  --tokenizer-manifest reading/reports/tokenizer_v0.1.1_local_dOHwCWlC.json \
  --outdir /path/to/new-output-directory \
  --run-id local_unique_run_id
```

The script checks the tokenizer hash, reads only the eight explicit fixture
names, and creates `tokens_v0.1.1_<run-id>.json` and `.csv` exclusively. It refuses
to overwrite an existing name. The committed measurement artifacts are
`reports/tokens_v0.1.1_local_dOHwCWlC.{json,csv}`; JSON includes fixture and prompt
hashes, tokenizer provenance and the counting method. Tokenizer assets are not
vendored in this repository.
