"""Exact Unicode evidence resolution; no biological vocabulary or model tokenizer."""
import re
import unicodedata

POLICY = 'lexical_numeric_v1'
# Keep digit expressions intact, even malformed comma groups: the separate
# arithmetic validator decides which whole expressions it can normalize.
# Percentages, signed/exponent numbers, numeric ranges, fractions and ratios
# are not silently shortened to one of their digits or endpoints.
NUMBER = r'[+-]?(?:\d+(?:,\d+)*(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?'
ATOMS = re.compile(r'(?<![\w.])' + NUMBER + r'(?:\s*[-–—/:]\s*' + NUMBER + r')*(?:\s*%|(?!\w)(?:\s+percent\b)?)', re.I)


def word_char(char):
    return char.isalnum() or char == '_' or unicodedata.category(char).startswith('M')


def raw_spans(text, quote):
    start = -1
    while True:
        start = text.find(quote, start + 1)
        if start < 0:
            return
        yield {'start': start, 'end': start + len(quote)}


def candidate_spans(text, quote):
    """Case-sensitive exact substrings at lexical and numeric-expression edges."""
    if not isinstance(quote, str) or not quote:
        return []
    numeric = [(m.start(), m.end()) for m in ATOMS.finditer(text)]
    result = []
    for span in raw_spans(text, quote):
        a, b = span['start'], span['end']
        # A connector beside a word is not evidence for a signed number.
        if a and quote[0] in '+-' and word_char(text[a - 1]):
            continue
        if a and word_char(quote[0]) and word_char(text[a - 1]):
            continue
        if b < len(text) and word_char(quote[-1]) and word_char(text[b]):
            continue
        # Textual quotes can also start/end partway through a number:
        # '25 samples' must not match the tail of '6.25 samples'.
        left_numeric = quote[0].isdigit() or quote[0] in '+-.'
        right_numeric = quote[-1].isdigit() or quote[-1] in '%.'
        if any((left_numeric and lo < a < hi) or (right_numeric and lo < b < hi) for lo, hi in numeric):
            continue
        result.append(span)
    return result


def resolve_piece(piece, text):
    quote = piece if isinstance(piece, str) else piece['q']
    requested = None if isinstance(piece, str) else piece['n']
    candidates = candidate_spans(text, quote)
    selected = None
    if not candidates:
        resolution = 'absent'
    elif requested is not None:
        if 1 <= requested <= len(candidates):
            resolution, selected = 'resolved', candidates[requested - 1]
        else:
            resolution = 'invalid_occurrence'
    elif len(candidates) == 1:
        resolution, selected = 'resolved', candidates[0]
    else:
        resolution = 'ambiguous'
    return {'quote': quote, 'requested_occurrence': requested, 'resolution': resolution,
            'candidates': candidates, 'span': selected}


def compact_piece(evidence):
    n = evidence['requested_occurrence']
    return evidence['quote'] if n is None else {'q': evidence['quote'], 'n': n}


def resolve_evidence(value, text):
    return [resolve_piece(p, text) for p in (value if isinstance(value, list) else [value])]


def raw_evidence(text, pieces, all_candidates=False):
    """Arithmetic-only adapter to frozen v2; preserve original source spans.

    Never arbitrarily select an ambiguous occurrence. all_candidates is only
    for detecting contradictions; it cannot authorize normalization records.
    """
    result = []
    for piece in pieces:
        if all_candidates:
            selected = piece['candidates']
        elif piece['resolution'] == 'resolved':
            selected = [piece['span']]
        else:
            return None
        for occurrence, span in enumerate(raw_spans(text, piece['quote']), 1):
            if span in selected:
                result.append({'quote': piece['quote'], 'occurrence': occurrence})
    return result
