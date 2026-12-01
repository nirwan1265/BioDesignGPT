"""Explicit XGrammar r1 projection; canonical 0.1.3 remains authoritative."""
import copy
from pathlib import Path
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
CANONICAL = ROOT / "schemas/study_reading.compact.v0.1.3.schema.json"
DECODER = ROOT / "schemas/study_reading.decoder.v0.1.3.xgrammar-r1.schema.json"
PROFILE = ROOT / "DECODER.v0.1.3.xgrammar-r1.json"
UNIQUE_PATH = "/$defs/ambiguity/properties/alternatives"


def types(node, root, visited=()):
    if "$ref" in node:
        ref = node["$ref"]
        if not ref.startswith("#/$defs/") or ref in visited:
            raise ValueError("Cannot prove external or cyclic union types")
        return types(root["$defs"][ref.split("/")[-1]], root, visited + (ref,))
    if "oneOf" in node:
        return set().union(*(types(b, root, visited) for b in node["oneOf"]))
    t = node.get("type")
    if t == "number":
        return {"integer", "noninteger_number"}
    if t in ("string", "object", "array", "integer", "boolean", "null"):
        return {t}
    raise ValueError("Union type disjointness is not proven")


def derive(canonical):
    """Only two permitted transformations, with a proof/allowlist audit."""
    decoder = copy.deepcopy(canonical)
    conversions, deferred = [], []

    def visit(node, path=""):
        if isinstance(node, dict):
            if "oneOf" in node:
                branches = [types(b, canonical) for b in node["oneOf"]]
                if any(a & b for i, a in enumerate(branches) for b in branches[i + 1:]):
                    raise ValueError("Overlapping oneOf branches: " + path)
                conversions.append({"path": path, "branch_types": [sorted(t) for t in branches],
                                    "reason": "Disjoint JSON types prove oneOf equals anyOf here"})
                # Preserve the position of the union key as well as all branches.
                items = [("anyOf" if k == "oneOf" else k, v) for k, v in node.items()]
                node.clear()
                node.update(items)
            if "uniqueItems" in node:
                if path != UNIQUE_PATH or node["uniqueItems"] is not True:
                    raise ValueError("Unapproved deferred constraint: " + path)
                del node["uniqueItems"]
                deferred.append({"path": path + "/uniqueItems", "canonical_value": True,
                                 "decoder_enforced": False, "post_generation": "hard_rejection"})
            for key, child in node.items():
                visit(child, path + "/" + key)
        elif isinstance(node, list):
            for i, child in enumerate(node):
                visit(child, path + "/" + str(i))

    visit(decoder)
    if len(deferred) != 1:
        raise ValueError("Expected exactly the declared alternatives uniqueness check")
    decoder["$id"] = "urn:biodes:study-reading-decoder:0.1.3:xgrammar-r1"
    decoder["title"] = "Biodes decoder profile 0.1.3 xgrammar-r1; canonical validation required"
    Draft202012Validator.check_schema(decoder)
    return decoder, {"schema_version": "0.1.3", "decoder_profile": "xgrammar-r1",
                     "equivalent_unions": conversions, "deferred_constraints": deferred,
                     "serialization": "properties order; canonical validation remains order-independent"}


def ordered(value, schema, root=None):
    """Order input fixtures/witnesses for generation. NEVER repair generated text."""
    root = root or schema
    if "$ref" in schema:
        return ordered(value, root["$defs"][schema["$ref"].split("/")[-1]], root)
    for key in ("oneOf", "anyOf"):
        if key in schema:
            for branch in schema[key]:
                wrapped = {"$defs": root.get("$defs", {}), **branch}
                if Draft202012Validator(wrapped).is_valid(value):
                    return ordered(value, branch, root)
            return copy.deepcopy(value)  # preserve invalid diagnostic probes
    if isinstance(value, dict) and schema.get("type") == "object":
        props = schema.get("properties", {})
        result = {k: ordered(value[k], child, root) for k, child in props.items() if k in value}
        result.update({k: copy.deepcopy(v) for k, v in value.items() if k not in props})
        return result
    if isinstance(value, list) and "items" in schema:
        return [ordered(v, schema["items"], root) for v in value]
    return copy.deepcopy(value)
