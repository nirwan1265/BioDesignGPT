# Prep2 job 2182158: review status

Update: raw files have arrived and the software audit reproduced both original
validation failures. See [the committed audit](../audits/README.md), which also
records additional hidden failures. No answer was repaired or re-scored.

The following preserves the earlier owner-provided report and availability note.

The owner reports successful decoder enforcement, two schema-valid JSON answers
with normal stop reasons, and two failed canonical evidence checks:

- pq_0066: repeated `diet` quote without an occurrence; 64 birds incorrectly used
  as a line count; unsupported laboratory setting; missing 40-week sampling
  occasion and independent-n request; cage allocation relationship not retained.
- pq_1486: `genotype` and `plants` quoted despite absence from the question;
  grouping materials called measured; an incomplete descendant list marked
  complete; replicate denominator treated as explicitly per genotype.
- Raw r3 lengths reported as 1,182 and 955 tokens, including indentation.

These are owner-provided findings, checked against the committed dev questions,
not an independent review of the unavailable raw generated answers. The run
folder `reading_runs/reading_prep_v0.1.3_prep2_2182158/` was absent on origin/main
at preparation time. Do not create substitute outputs or claim it was reviewed.
When the actual folder arrives, check its hashes, settings, raw answers,
canonical failures and raw/minified token counts directly, preserving originals.

The accepted interpretation refinements are: do not invent a line count of one;
retain the cage-allocation interpretation with uncertainty where appropriate;
use grouping for the genetic materials; leave unknown replicate denominators
missing rather than guessing; retain sampling occasions without inventing
repeated observations. Existing-n auditing is not a prospective power request.

Prep3 addresses the reported failure modes, but does not retroactively change
prep2's recorded result or count minification as evidence repair. Human sign-off
remains Nirwan's; no independent second review is claimed here.
