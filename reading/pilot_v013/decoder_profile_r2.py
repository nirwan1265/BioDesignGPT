"""XGrammar r2: explicit ASCII field-path narrowing; canonical 0.1.3 unchanged."""
from jsonschema import Draft202012Validator
from decoder_profile import CANONICAL, ROOT, derive as derive_r1, ordered

DECODER = ROOT / "schemas/study_reading.decoder.v0.1.3.xgrammar-r2.schema.json"
PROFILE = ROOT / "DECODER.v0.1.3.xgrammar-r2.json"
CANONICAL_PATH_PATTERN = r"^/[\s\S]*$"
DECODER_PATH_PATTERN = r"^/[A-Za-z0-9_~/.-]*$"


def derive(canonical):
    decoder, policy = derive_r1(canonical)
    path = decoder["$defs"]["missing"]["properties"]["path"]
    if path["pattern"] != CANONICAL_PATH_PATTERN:
        raise ValueError("Canonical path pattern changed; review narrowing before projection")
    path["pattern"] = DECODER_PATH_PATTERN
    decoder["$id"] = "urn:biodes:study-reading-decoder:0.1.3:xgrammar-r2"
    decoder["title"] = "Biodes decoder profile 0.1.3 xgrammar-r2; canonical validation required"
    policy["decoder_profile"] = "xgrammar-r2"
    policy["decoder_narrowings"] = [{
        "path": "/$defs/missing/properties/path/pattern",
        "canonical_pattern": CANONICAL_PATH_PATTERN,
        "decoder_pattern": DECODER_PATH_PATTERN,
        "classification": "documented_decoder_narrowing",
        "reason": "XGrammar 0.2.8 patterns do not accept the tested JSON escape sequences. Generation is restricted to ASCII field names, array indices and JSON Pointer separators/escapes.",
        "limitation": "Unicode, whitespace, quotes, backslashes and other excluded characters remain canonically allowed; the decoder cannot generate such missing-field paths. This is not canonical enforcement or full equivalence."
    }]
    Draft202012Validator.check_schema(decoder)
    return decoder, policy
