# Reading 0.1.3 and decoder profile xgrammar-r1

This version inherits 0.1.2 study meanings, evidence conventions, arithmetic rule
version 2 and review requirements. All 0.1.2 schema/annotation/fixture files remain
unchanged. Canonical compact/full records now identify themselves as 0.1.3.

Two canonical-schema changes preserve their data meanings: `missing.path` uses
`^/[\s\S]*$` to express the same slash-prefix condition under substring and
full-string regex matching, including newlines; `ambiguity.required` follows
`properties` order (evidence, alternatives, question). JSON object order remains
irrelevant to canonical validity. No study facts or numeric rules have changed.

The decoder profile is a separate schema, never a substitute for canonical
validation. `pilot_v013/decoder_profile.py` deterministically derives it and
records an audit of these two transformations:

- Convert each compact `oneOf` to `anyOf` only after proving that the branch JSON
  types are disjoint. All 23 present unions satisfy this condition. Overlapping
  branches, including integer versus number, block derivation. This is an
  equivalent transformation for these unions, not a waiver of exclusivity.
- Omit `uniqueItems` only at `/$defs/ambiguity/properties/alternatives` from the
  decoder schema. Keep it in both canonical schemas. This is an explicitly
  deferred hard check, not equivalent decoder enforcement. Any new occurrence
  outside that path blocks derivation.

The model is constrained by the decoder schema; every raw answer is then parsed
strictly, validated against canonical compact 0.1.3, expanded, and validated in
full. Duplicate alternatives are an error, never a review flag. Preserve and
count failed outputs; do not deduplicate, repair, silently retry, or accept them.
The two-question technical gate fails if either answer fails.

Fixtures, few-shot examples and witnesses are serialized in `properties` order
before generation. Generated text is never reordered to hide a failure. The
canonical validator still accepts any object-key order; the decoder restricts
serialization order as a documented backend limitation.

Reports separately identify decoder-enforced probes and mandatory post-generation
checks. A decoder accepting duplicate alternatives is recorded as a limitation,
not counted as successful enforcement. Both canonical and decoder schema hashes,
the profile hash and transformation audit are recorded. The backend must report
no unsupported feature in the derived schema; unexpected limitations still block.

`valid: true` does not mean scientifically correct. All review flags require
Nirwan's sign-off, and both readings require semantic review. The 60-question
pilot remains separately authorized work, not an automatic next job.

`CONTRACT.v0.1.3.json` freezes this contract; `DECODER.v0.1.3.xgrammar-r1.json`
identifies the explicit projection. Future semantic/projection changes require
new versioned files. Use `pilot_v013/prepare.slurm` for a fresh job ID; the old
`pilot/` scripts and historical outputs remain available unchanged.
