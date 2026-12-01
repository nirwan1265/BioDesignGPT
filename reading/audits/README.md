# Read-only audit of prep2 2182158 and prep3 2188328

`audit_v0.1.3_jobs2182158_2188328.json` is the unchanged audit requested by the
owner, copied from the Mac's temporary directory. It reproduces all eight saved
validation results using their original evaluators and verifies the recorded
input hashes. `inputs_v0.1.3_jobs2182158_2188328.json` records the SHA256 of every
file in both run folders. Raw outputs and result files are not modified.

Original results remain prep2 0/2, prep3 main 0/4 and regression 0/2. The audit
independently enumerates evidence candidates and selected structural problems
hidden by first-error expansion. It computes no alternate-contract pass score.
Its `numeric_aware_lexical_spans` are diagnostic boundary candidates, not human
resolutions, accepted evidence, or a specification of the later 0.1.4 code.

Additional findings included:

- Repeated quotes in four prep3 answers, not three; the extra case is 3 in B73.
- Factor-valued parent references in four prep3 answers, including dose in pq_0809.
- Absent quotes in three prep3 answers, including sampling and 16S amplicon sequencing.
- Two minified outputs over 700: pq_0358 at 928 and pq_1486 at 703.
- Invented filial generation 1, unresolved entity references and other semantic
  problems still require rejection/review; these are not merely formatting issues.

The assessment supports the 0.1.4 contract proposal and the prep4 stop rule. It
is not an independent human acceptance ledger, nor approval to label more data.
