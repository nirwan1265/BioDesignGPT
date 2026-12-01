"""Versioned 0.1.4 projection using the reviewed, frozen r2 transformations."""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pilot_v013'))
from decoder_profile_r2 import derive as derive_r2, ordered, CANONICAL_PATH_PATTERN, DECODER_PATH_PATTERN
CANONICAL = ROOT / 'schemas/study_reading.compact.v0.1.4.schema.json'
DECODER = ROOT / 'schemas/study_reading.decoder.v0.1.4.xgrammar-r1.schema.json'
PROFILE = ROOT / 'DECODER.v0.1.4.xgrammar-r1.json'


def derive(canonical):
    if canonical['properties']['v']['const'] != '0.1.4':
        raise ValueError('This projection requires compact 0.1.4')
    decoder, policy = derive_r2(canonical)
    decoder['$id'] = 'urn:biodes:study-reading-decoder:0.1.4:xgrammar-r1'
    decoder['title'] = 'Biodes decoder profile 0.1.4 xgrammar-r1; canonical validation required'
    policy.update(schema_version='0.1.4', decoder_profile='xgrammar-r1',
                  derived_from='0.1.3 xgrammar-r2 transformations; no new relaxation')
    return decoder, policy
