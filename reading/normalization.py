"""Arithmetic on cited evidence only; never extracts study entities or roles."""
import json
import re
from decimal import Decimal
from pathlib import Path

RULES = json.loads((Path(__file__).parent / "number_rules.v1.json").read_text())
WORDS = RULES["words"]
WORD_PATTERN = "|".join(sorted(WORDS, key=len, reverse=True))
LITERAL = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
PATTERN = re.compile(
    rf"(?<![\w.,])(?:(?:a|{WORD_PATTERN}|\d+)\s+dozen|dozen|{WORD_PATTERN}|{LITERAL})"
    r"(?:\s*(?:%|percent\b))?(?![\w]|,\d)", re.IGNORECASE)


def is_proportion(study, parts):
    return (len(parts) == 3 and parts[0] == "power_inputs" and parts[2] == "amount"
            and study["power_inputs"][parts[1]]["name"]["value"] in RULES["proportion_fields"])


def candidates(text, evidence, proportion=False):
    """Return arithmetic candidates, with character spans in the original input.

    No inference from uncited text. Unsupported compound number phrases remain
    unverified instead of being read as their supported fragments.
    """
    from validate import evidence_span
    out = []
    seen = set()
    for piece in evidence:
        span = evidence_span(text, piece)
        if span is None:
            continue
        matches = list(PATTERN.finditer(span["quote"]))
        for index, m in enumerate(matches):
            start, end = span["start"] + m.start(), span["start"] + m.end()
            if start and (text[start-1].isalnum() or text[start-1] in "_.,+-"):
                continue
            if end < len(text) and (text[end].isalnum() or text[end] == "_"):
                continue
            if re.match(rf"[-\s]+(?:{WORD_PATTERN})\b", text[end:], re.I) or re.search(rf"\b(?:{WORD_PATTERN})[-\s]+$", text[:start], re.I):
                continue
            if re.search(r"\b(?:half|quarter|point|minus|negative)\s+$", text[:start], re.I):
                continue
            # Don't parse a cut-out '90' from '90%' as a proportion of 90.
            if not re.search(r"%|percent\b", m.group(), re.I) and re.match(r"\s*(?:%|percent\b)", text[end:], re.I):
                continue
            # Adjacent numeric expressions are a compound outside this grammar
            # (twenty-one, one hundred, one and a half), not separate quantities.
            neighbors = []
            if index:
                neighbors.append(span["quote"][matches[index-1].end():m.start()])
            if index + 1 < len(matches):
                neighbors.append(span["quote"][m.end():matches[index+1].start()])
            if any(re.fullmatch(r"[\s-]+", gap) for gap in neighbors):
                continue
            tail = text[end:]
            if re.match(r"\s+(?:hundred|thousand|million|billion|point|and\s+a\s+half)\b", tail, re.I):
                continue
            raw = m.group()
            body = raw.lower().strip()
            percentage = bool(re.search(r"(?:%|percent)$", body))
            if percentage:
                if not proportion:
                    continue  # percentages cannot support counts/generations
                body = re.sub(r"\s*(?:%|percent)$", "", body).strip()
            operations = []
            if "dozen" in body:
                multiplier = body.removesuffix("dozen").strip()
                multiplier = 1 if multiplier in ("", "a") else WORDS.get(multiplier, multiplier)
                value = Decimal(str(multiplier)) * RULES["dozen"]
                operations.append("dozen")
            elif body in WORDS:
                value = Decimal(WORDS[body])
                operations.append("number_words")
            else:
                value = Decimal(body)
            if percentage:
                value /= 100
                operations.append("percent_to_proportion")
            if (start, end) in seen:
                continue
            seen.add((start, end))
            out.append({"value": value, "input": raw, "operations": operations,
                        "start": start, "end": end})
    return out


def choose(text, evidence, value=None, proportion=False):
    options = candidates(text, evidence, proportion)
    if value is not None:
        options = [c for c in options if c["value"] == Decimal(str(value))]
    if len(options) != 1:
        return None
    return options[0]


def record(path, candidate):
    value = candidate["value"]
    return {"path": path, "rule_version": "1", "input": candidate["input"],
            "value": int(value) if value == value.to_integral_value() else float(value),
            "operations": candidate["operations"],
            "span": {"start": candidate["start"], "end": candidate["end"]}}


def expected_records(document):
    from validate import facts, pointer
    records = []
    for i, reading in enumerate(document["readings"]):
        study = reading["study"]
        for path, fact in facts(study):
            value = fact["value"]
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                c = choose(document["source"]["text"], fact["evidence"], value, is_proportion(study, path))
                if c and c["operations"]:
                    records.append(record(pointer(("readings", i, "study") + path), c))
    return sorted(records, key=lambda r: r["path"])
