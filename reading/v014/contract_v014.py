"""Version-isolated paths and frozen arithmetic adapter."""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from validate import read_json, facts, is_fact, pointer
import normalization_v2 as arithmetic
from evidence_v014 import POLICY, raw_evidence
FULL_PATH = ROOT / 'schemas/study_reading.v0.1.4.schema.json'
COMPACT_PATH = ROOT / 'schemas/study_reading.compact.v0.1.4.schema.json'
FULL = read_json(FULL_PATH)
COMPACT = read_json(COMPACT_PATH)


def candidates(document, study, path, fact, all_candidates=False):
    pieces = raw_evidence(document['source']['text'], fact['evidence'], all_candidates)
    if pieces is None:
        return []
    return arithmetic.candidates(document['source']['text'], pieces, arithmetic.is_proportion(study, path))


def chosen(document, study, path, fact, require_value=False):
    from decimal import Decimal
    options = candidates(document, study, path, fact)
    if require_value and fact['value'] is not None:
        options = [c for c in options if c['value'] == Decimal(str(fact['value']))]
    return options[0] if len(options) == 1 else None


def normalizations(document):
    result = []
    for i, reading in enumerate(document['readings']):
        study = reading['study']
        for path, fact in facts(study):
            value = fact['value']
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                candidate = chosen(document, study, path, fact, require_value=True)
                if candidate and candidate['operations']:
                    result.append(arithmetic.record(pointer(('readings', i, 'study') + path), candidate))
    return result
