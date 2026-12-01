#!/usr/bin/env python3
"""Compact <-> canonical study readings. Explicit files only; stdout, no writes."""
import argparse
import copy
import json
from decimal import Decimal
from pathlib import Path

from jsonschema import Draft202012Validator
import normalization
import normalization_v2
from validate import evidence_span, is_fact, read_json, validate

ROOT = Path(__file__).parent
FULL = read_json(ROOT / "schemas/study_reading.v0.1.1.schema.json")
COMPACT = read_json(ROOT / "schemas/study_reading.compact.v0.1.1.schema.json")
VERSIONS = {"0.1.1": (FULL, COMPACT, normalization),
            "0.1.2": (read_json(ROOT / "schemas/study_reading.v0.1.2.schema.json"),
                      read_json(ROOT / "schemas/study_reading.compact.v0.1.2.schema.json"), normalization_v2),
            "0.1.3": (read_json(ROOT / "schemas/study_reading.v0.1.3.schema.json"),
                      read_json(ROOT / "schemas/study_reading.compact.v0.1.3.schema.json"), normalization_v2)}


def dereference(schema, full=FULL):
    return full["$defs"][schema["$ref"].split("/")[-1]] if "$ref" in schema else schema


def fact_schema(schema, full=FULL):
    schema = dereference(schema, full)
    return schema.get("oneOf", [{}])[0].get("required") == ["value", "status", "evidence"]


def empty(schema, full=FULL):
    schema = dereference(schema, full)
    if fact_schema(schema, full):
        return {"value": None, "status": "not_stated", "evidence": []}
    if "oneOf" in schema:  # nullable population
        return None
    if schema.get("type") == "array":
        return []
    if schema.get("type") == "object":
        return {k: empty(v, full) for k, v in schema["properties"].items()}
    return schema.get("const")


def expand_evidence(value, text):
    parts = value if isinstance(value, list) else [value]
    result = []
    for piece in parts:
        if isinstance(piece, str):
            if evidence_span(text, {"quote": piece, "occurrence": 2}) is not None:
                raise ValueError(f"Repeated quote needs an explicit occurrence: {piece!r}")
            result.append({"quote": piece, "occurrence": 1})
        else:
            if evidence_span(text, {"quote": piece["q"], "occurrence": 2}) is None:
                raise ValueError("Occurrence object is only allowed for a repeated quote.")
            result.append({"quote": piece["q"], "occurrence": piece["n"]})
    if any(evidence_span(text, e) is None for e in result):
        raise ValueError("Quote or requested occurrence is absent from the source.")
    return result


def expand(document, source):
    """Restore unknowns and arithmetic provenance; validate the canonical result."""
    version = document.get("v") if isinstance(document, dict) else None
    if not isinstance(version, str) or version not in VERSIONS:
        raise ValueError("Unsupported compact version; expected 0.1.1, 0.1.2 or 0.1.3")
    full_schema, compact_schema, numeric_rules = VERSIONS[version]
    errors = list(Draft202012Validator(compact_schema).iter_errors(document))
    if errors:
        raise ValueError("Compact schema: " + errors[0].message)
    # Use exactly the caller's source; the model cannot replace its input text.
    errors = list(Draft202012Validator(full_schema["properties"]["source"]).iter_errors(source))
    if errors:
        raise ValueError("Source schema: " + errors[0].message)
    text = source["text"]
    numeric = []

    def node(value, schema, path):
        schema = dereference(schema, full_schema)
        if fact_schema(schema, full_schema):
            evidence = expand_evidence(value["e"], text)
            kind = schema["oneOf"][0]["properties"]["value"]
            number = kind.get("type") in ("integer", "number")
            if "v" in value:
                v = value["v"]
            elif number:
                v = None  # resolved after all field names/scopes have expanded
            elif kind.get("type") == "boolean":
                raise ValueError("A boolean requires v; evidence cannot imply true/false mechanically.")
            else:
                v = " ".join(e["quote"] for e in evidence)
            result = {"value": v, "status": value.get("s", "explicit"), "evidence": evidence}
            if number:
                numeric.append((path, result))
            return result
        if "oneOf" in schema:
            if value is None:
                return None
            return node(value, schema["oneOf"][1], path)
        if schema.get("type") == "array":
            return [node(v, schema["items"], path + (i,)) for i, v in enumerate(value)]
        if schema.get("type") == "object":
            result = {}
            for k, child in schema["properties"].items():
                if k == "evidence" and "alternatives" in schema["properties"]:
                    result[k] = expand_evidence(value[k], text)
                elif k in value:
                    result[k] = node(value[k], child, path + (k,))
                elif k == "label":
                    result[k] = "Reading " + value["id"]
                else:
                    result[k] = empty(child, full_schema)
            return result
        return copy.deepcopy(value)

    full = {"schema_version": version, "source": copy.deepcopy(source),
            "readings": node(document["r"], full_schema["properties"]["readings"], ("readings",)),
            "ambiguities": node(document.get("a", []), full_schema["properties"]["ambiguities"], ("ambiguities",)),
            "normalizations": []}
    for path, fact in numeric:
        study = full["readings"][path[1]]["study"]
        candidate = numeric_rules.choose(text, fact["evidence"], fact["value"], numeric_rules.is_proportion(study, path[3:]))
        if fact["value"] is None:
            if candidate is None:
                raise ValueError("Numeric evidence must identify one supported value when v is omitted.")
            value = candidate["value"]
            fact["value"] = int(value) if value == value.to_integral_value() else float(value)
    full["normalizations"] = numeric_rules.expected_records(full)
    report = validate(full)
    if not report["valid"]:
        raise ValueError("Expanded record invalid: " + json.dumps(report["errors"]))
    return full


def compact(document, version=None):
    report = validate(document)
    if not report["valid"]:
        raise ValueError("Canonical input is invalid: " + json.dumps(report["errors"]))
    version = version or (document["schema_version"] if document["schema_version"] in VERSIONS else "0.1.1")
    if version not in VERSIONS:
        raise ValueError("Unsupported compact target version")
    _, compact_schema, numeric_rules = VERSIONS[version]
    text = document["source"]["text"]

    def evidence(pieces):
        values = []
        for e in pieces:
            repeated = evidence_span(text, {"quote": e["quote"], "occurrence": 2}) is not None
            values.append({"q": e["quote"], "n": e["occurrence"]} if repeated else e["quote"])
        return values[0] if len(values) == 1 else values

    def node(value, path):
        if is_fact(value):
            if value["status"] == "not_stated":
                return None
            result = {"v": value["value"], "e": evidence(value["evidence"])}
            if value["status"] == "implied":
                result["s"] = "implied"
            if isinstance(value["value"], str) and value["value"] == " ".join(e["quote"] for e in value["evidence"]):
                result.pop("v")
            if isinstance(value["value"], (int, float)) and not isinstance(value["value"], bool):
                study = document["readings"][path[1]]["study"]
                candidate = numeric_rules.choose(text, value["evidence"], proportion=numeric_rules.is_proportion(study, path[3:]))
                if candidate and candidate["value"] == Decimal(str(value["value"])):
                    result.pop("v")
            return result
        if isinstance(value, dict):
            result = {}
            for k, v in value.items():
                out = evidence(v) if k == "evidence" and "alternatives" in value else node(v, path + (k,))
                if out not in (None, [], {}) or k == "study":
                    result[k] = out
            return result
        if isinstance(value, list):
            return [node(v, path + (i,)) for i, v in enumerate(value)]
        return value

    result = {"v": version, "r": node(document["readings"], ("readings",))}
    if document["ambiguities"]:
        result["a"] = node(document["ambiguities"], ("ambiguities",))
    # Validate the exact generated model-facing representation, not just the full input.
    Draft202012Validator(compact_schema).validate(result)
    # An explicit upgrade must pass the target's semantics, not just its shape.
    if document["schema_version"] != version and version in ("0.1.2", "0.1.3"):
        expand(result, document["source"])
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("compact", "expand"))
    parser.add_argument("file", type=Path)
    parser.add_argument("--source", type=Path, help="JSON {id,text}, or original canonical example containing source")
    parser.add_argument("--version", choices=tuple(VERSIONS), help="Target version for compact; default preserves existing compact version (0.1.0 -> 0.1.1)")
    args = parser.parse_args(argv)
    try:
        document = read_json(args.file)
        if args.action == "expand":
            if args.version is not None:
                raise ValueError("expand uses the version in the document; --version is for compact")
            if args.source is None:
                raise ValueError("expand requires --source; no input discovery is performed")
            source = read_json(args.source)
            result = expand(document, source.get("source", source) if isinstance(source, dict) else source)
        else:
            if args.source is not None:
                raise ValueError("compact takes its source from the canonical input")
            result = compact(document, version=args.version)
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
        return 0
    except (ValueError, OSError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
