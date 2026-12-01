"""Deterministic schema witnesses and counterexamples, never training labels."""
import copy
from jsonschema import Draft202012Validator
from pilot_support_v013 import dumps, fixtures
from decoder_profile_r2 import ordered, CANONICAL_PATH_PATTERN, DECODER_PATH_PATTERN


def walk(value, path=""):
    if isinstance(value, dict):
        yield path, value
        # Only schema nodes: a properties map can itself contain a field named
        # "type", which is not a JSON Schema type declaration.
        for key in ("$defs", "properties"):
            for name, child in value.get(key, {}).items():
                yield from walk(child, path + "/" + key + "/" + name.replace("~", "~0").replace("/", "~1"))
        if isinstance(value.get("items"), dict):
            yield from walk(value["items"], path + "/items")
        for key in ("oneOf", "anyOf", "allOf"):
            for i, child in enumerate(value.get(key, [])):
                yield from walk(child, path + "/" + key + "/" + str(i))


def witness(node, root):
    if "$ref" in node:
        ref = node["$ref"]
        if not ref.startswith("#/$defs/"):
            raise ValueError("Only local contract references may be probed")
        return witness(root["$defs"][ref.split("/")[-1]], root)
    if "const" in node:
        return node["const"]
    if "enum" in node:
        return node["enum"][0]
    if "oneOf" in node or "anyOf" in node:
        return witness(node.get("oneOf", node.get("anyOf"))[0], root)
    kind = node.get("type")
    if kind == "object":
        return {k: witness(node["properties"][k], root) for k in node["properties"] if k in node.get("required", [])}
    if kind == "array":
        rows = [witness(node["items"], root) for _ in range(node.get("minItems", 0))]
        if node.get("uniqueItems"):
            # This contract uses uniqueness only for string reading IDs.
            if node["items"].get("type") != "string":
                raise ValueError("Add a reviewed witness for this uniqueItems type")
            rows = [f"a{i}" for i in range(len(rows))]
        return rows
    if kind == "string":
        pattern = node.get("pattern")
        if pattern not in (None, "^[a-z][a-z0-9_]*$", CANONICAL_PATH_PATTERN, DECODER_PATH_PATTERN):
            raise ValueError("Add a reviewed witness for the new pattern")
        return "/a" if pattern in (CANONICAL_PATH_PATTERN, DECODER_PATH_PATTERN) else "a" * max(1, node.get("minLength", 0))
    if kind in ("number", "integer"):
        return node.get("minimum", 1)
    if kind == "boolean":
        return True
    if kind == "null":
        return None
    raise ValueError(f"No witness for schema: {node}")


def build_probes(schema):
    """Compile the untouched full schema AND each union/reference/constraint.

    Subschema probes retain the original $defs; they are diagnostics, never a
    replacement decoder schema. Every expected result is independently checked.
    """
    probes = []

    def add(name, node, value, expected, feature, full=False, narrowing=False):
        target = schema if full else {"$schema": schema["$schema"], "$defs": schema["$defs"], **node}
        actual = Draft202012Validator(target).is_valid(value)
        if actual != expected:
            raise ValueError(f"Invalid probe expectation: {name}")
        probes.append({"name": name, "schema": target, "text": dumps(ordered(value, target)),
                       "expected": expected, "feature": feature, "full_schema": full,
                       "classification": "documented_decoder_narrowing" if narrowing else "decoder_enforcement"})
        if narrowing:
            canonical_node = {**node, "pattern": CANONICAL_PATH_PATTERN}
            probes[-1]["canonical_expected"] = Draft202012Validator(canonical_node).is_valid(value)

    for f in fixtures():
        add("fixture/" + f["name"], schema, f["compact"], True, "full_fixture", True)
    base = witness(schema, schema)
    add("full/minimal", schema, base, True, "full_minimal", True)
    for name, value in (("unknown_key", {**base, "unexpected": 1}),
                        ("wrong_version", {**base, "v": "9.9.9"}),
                        ("wrong_type", {**base, "r": "wrong"}),
                        ("missing_required", {"r": base["r"]})):
        add("full/" + name, schema, value, False, name, True)
    ambiguous = copy.deepcopy(next(f["compact"] for f in fixtures() if f["name"] == "ambiguous_nitrogen"))
    ambiguous["a"][0]["alternatives"] = ["r1", "r1"]
    if schema["$defs"]["ambiguity"]["properties"]["alternatives"].get("uniqueItems"):
        add("full/duplicate_alternatives", schema, ambiguous, False, "uniqueItems", True)

    for path, node in walk(schema):
        if "$ref" in node:
            add(path + "/valid_ref", node, witness(node, schema), True, "$ref")
        if "oneOf" in node or "anyOf" in node:
            union = "oneOf" if "oneOf" in node else "anyOf"
            for i, branch in enumerate(node[union]):
                add(path + f"/branch_{i}", node, witness(branch, schema), True, union)
            add(path + "/invalid_union", node, None, False, union)
        if "pattern" in node:
            add(path + "/valid_pattern", node, witness(node, schema), True, "pattern")
            add(path + "/invalid_pattern", node, "Bad-ID!", False, "pattern")
            if node["pattern"] in (CANONICAL_PATH_PATTERN, DECODER_PATH_PATTERN):
                narrowed = node["pattern"] == DECODER_PATH_PATTERN
                for i, value in enumerate(("/", "/a/b", "/é", "/a\nb", "/a\r\nb", "/a\\b", '/a"b')):
                    add(path + f"/edge_{i}", node, value, not narrowed or i < 2,
                        "path_narrowing" if narrowed else "path_edge", narrowing=narrowed)
        if "enum" in node:
            for i, value in enumerate(node["enum"]):
                add(path + f"/enum_{i}", node, value, True, "enum")
            add(path + "/invalid_enum", node, "__INVALID__", False, "enum")
        if "const" in node:
            add(path + "/invalid_const", node, "__INVALID__", False, "const")
        if "type" in node:
            add(path + "/wrong_type", node, "wrong" if node["type"] == "null" else None, False, "type")
        if node.get("additionalProperties") is False:
            value = witness(node, schema)
            value["unexpected"] = 1
            add(path + "/extra_property", node, value, False, "additionalProperties")
        for key in node.get("required", []):
            value = witness(node, schema)
            del value[key]
            add(path + "/missing_" + key, node, value, False, "required")
        if "minimum" in node:
            add(path + "/below_minimum", node, node["minimum"] - 1, False, "minimum")
        if "minLength" in node:
            add(path + "/short_string", node, "a" * (node["minLength"] - 1), False, "minLength")
        if "minItems" in node and node["minItems"]:
            add(path + "/short_array", node, [], False, "minItems")
        if "maxItems" in node:
            add(path + "/long_array", node, [witness(node["items"], schema)] * (node["maxItems"] + 1), False, "maxItems")
        if node.get("uniqueItems"):
            add(path + "/duplicate_items", node, ["r1", "r1"], False, "uniqueItems")
    return probes


def check_probes(probes, accepts):
    """Keep every failure, including exceptions; never turn a skip into a pass."""
    results = []
    for probe in probes:
        row = {k: v for k, v in probe.items() if k != "schema"}
        try:
            row["accepted"] = bool(accepts(probe["schema"], probe["text"]))
            row["passed"] = row["accepted"] == probe["expected"]
        except Exception as exc:
            row.update({"passed": False, "error": str(exc)})
        results.append(row)
    return results
