# Reading 0.1.4 offline tools

Read [the annotation contract](../ANNOTATION.v0.1.4.md) for exact evidence,
pending-record and eligibility meanings. These version-isolated tools leave
older validators, model behavior and run results untouched. Prep4 scripts and the decoder profile are in [pilot_prep4](../pilot_prep4/README.md).
There is no new teacher result, deployment or training run; the owner reported
a successful local XGrammar shape check before preparation.

| File | Purpose |
|---|---|
| `evidence_v014.py` | Exact lexical/numeric matches, candidate spans and explicit occurrence resolution |
| `contract_v014.py` | Versioned schemas and adapter to unchanged arithmetic v2 |
| `codec_v014.py` | Preflight, canonical expansion and compact serialization; no automatic old-version upgrade |
| `validate_v014.py` | Recomputed evidence/arithmetic provenance, all-error diagnostics and separate canonical-pass status |
| `structure_v014.py` | Existing strict relationship, count, population, goal and missing checks; evidence checked separately |
| `../schemas/study_reading{,.compact}.v0.1.4.schema.json` | Canonical candidate metadata; model-facing shape changes only its version |
| `../examples/v0.1.4/` | Synthetic invariants and relationship example, including deliberately invalid diagnostics |
| `../tests/test_v014.py` | Boundary, provenance, round-trip, pending, typed-reference and preflight regression tests |
| `../CONTRACT.v0.1.4.json` | Prep4 contract hashes, including shared code dependencies |

From the BioDesignGPT checkout, using the existing reading dependencies:

```bash
python reading/v014/codec_v014.py preflight reading/examples/v0.1.4/typed_relationships.compact.json --source reading/examples/v0.1.4/typed_relationships.source.json
python reading/v014/codec_v014.py preflight reading/examples/v0.1.4/unresolved_number.compact.json --source reading/examples/v0.1.4/unresolved_number.source.json
python reading/v014/codec_v014.py preflight reading/examples/v0.1.4/multiple_errors.compact.json --source reading/examples/v0.1.4/multiple_errors.source.json
python -m unittest discover -s reading/tests -v
```

Expected preflight exits: 0, 3 and 2 respectively. The deliberately invalid case
reports five independent errors without changing the supplied reading. The
unresolved example is well-formed for review but fails `canonical_pass` and has
no selected evidence span or derived numeric value.

`expand` prints a canonical record only when there are no hard errors; it can
still exit 3 for a pending record. `compact` serializes a mechanically valid
canonical record, preserving pending evidence and any implied status. It is
not a training-export command. Both require explicit files and never discover
input data. CLI output is stdout; the caller must use new version/job-named files
and exclusive creation if saving it.

The preceding candidate passed 199 reading tests. See the prep4 README for
the updated verification. Software tests do not establish teacher semantic accuracy.
