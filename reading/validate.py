#!/usr/bin/env python3
"""Validate an explicitly supplied study reading. No model, extraction or StudySpec writes."""
import argparse
import json
import math
import re
from decimal import Decimal
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA_PATH = Path(__file__).parent / "schemas/study_reading.v0.1.0.schema.json"


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def read_json(path):
    def bad_constant(value):
        raise ValueError(f"non-finite JSON number: {value}")
    with Path(path).open(encoding="utf-8") as stream:
        return json.load(stream, object_pairs_hook=_unique_object, parse_constant=bad_constant)


def pointer(parts):
    return "/" + "/".join(str(p).replace("~", "~0").replace("/", "~1") for p in parts)


def resolve_pointer(value, path):
    for part in path[1:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            if not re.fullmatch(r"0|[1-9][0-9]*", part):
                raise ValueError("array index must be a nonnegative canonical integer")
            value = value[int(part)]
        else:
            value = value[part]
    return value


def is_fact(value):
    return isinstance(value, dict) and set(value) == {"value", "status", "evidence"}


def facts(value, path=()):
    if is_fact(value):
        yield path, value
    elif isinstance(value, dict):
        for key, child in value.items():
            yield from facts(child, path + (key,))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from facts(child, path + (index,))


def evidence_span(text, evidence):
    """1-based occurrence, counting overlapping exact Unicode substrings."""
    quote = evidence["quote"]
    start = -1
    for _ in range(evidence["occurrence"]):
        start = text.find(quote, start + 1)
        if start < 0:
            return None
    return {"start": start, "end": start + len(quote), "quote": quote}


def validate(document):
    """Return errors, review flags and resolved evidence. Valid is not semantic approval."""
    version = document.get("schema_version") if isinstance(document, dict) else None
    report = {"schema_version": version, "valid": False, "review_required": False,
              "errors": [], "review": [], "missing_fields": [], "evidence_spans": []}

    def error(code, path, message):
        report["errors"].append({"code": code, "path": path, "message": message})

    def review(code, path, message):
        report["review"].append({"code": code, "path": path, "message": message})

    schema_path = (SCHEMA_PATH.parent / f"study_reading.v{version}.schema.json") if version in ("0.1.1", "0.1.2", "0.1.3") else SCHEMA_PATH
    schema = read_json(schema_path)
    Draft202012Validator.check_schema(schema)
    for issue in Draft202012Validator(schema).iter_errors(document):
        error("schema", pointer(issue.absolute_path), issue.message)
    if report["errors"]:
        return report  # never run structural assumptions against an invalid shape

    text = document["source"]["text"]

    def check_evidence(evidence, path):
        resolved = []
        for i, piece in enumerate(evidence):
            p = f"{path}/{i}"
            span = evidence_span(text, piece)
            if span is None:
                error("evidence_not_found", p, "Exact quote/occurrence does not exist in source.text.")
            else:
                resolved.append(span)
                report["evidence_spans"].append({"path": p, **span})
        return resolved

    for path_parts, fact in facts(document):
        path = pointer(path_parts)
        if fact["status"] == "not_stated":
            report["missing_fields"].append(path)
            continue
        if fact["status"] == "implied":
            review("interpretation", path, "Evidence exists; the interpretation needs human review.")
        spans = check_evidence(fact["evidence"], path + "/evidence")
        value = fact["value"]
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if not math.isfinite(value):
                error("nonfinite_number", path, "Number must be finite.")
                continue
            if version in ("0.1.1", "0.1.2", "0.1.3"):
                if version in ("0.1.2", "0.1.3"):
                    import normalization_v2 as numeric_rules
                else:
                    import normalization as numeric_rules
                study = document["readings"][path_parts[1]]["study"]
                options = numeric_rules.candidates(text, fact["evidence"], numeric_rules.is_proportion(study, path_parts[3:]))
                matching = [c for c in options if c["value"] == Decimal(str(value))]
                if options and not matching:
                    error("number_not_supported", path, "Value does not match the cited arithmetic under this field's quantity/proportion semantics.")
                elif not options:
                    if (version in ("0.1.2", "0.1.3") and fact["status"] == "explicit"
                            and not numeric_rules.has_numeric_expression(text, fact["evidence"])):
                        error("number_without_evidence", path, "An explicit numeric fact requires a numeric expression in its own quoted evidence. Omit the value or mark a genuine interpretation implied for review.")
                    elif version == "0.1.1":
                        review("number_not_verified", path, "Numeric expression is outside the frozen arithmetic grammar (for example filial notation).")
                    else:
                        review("number_not_verified", path, "Numeric expression is unsupported, or this is an implied numeric interpretation; human review is required.")
                elif len(matching) != 1:
                    review("number_ambiguous", path, "Cite the particular numeric expression supporting this value.")
                continue
            # Only validate generic numeric literals in the cited spans, never scan
            # elsewhere in the question for a matching number or guess what it counts.
            literals = []
            for span in spans:
                for match in re.finditer(r"(?<![\w.])[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?(?![\w.]|,\d)", span["quote"]):
                    a, b = span["start"] + match.start(), span["start"] + match.end()
                    if a and (text[a-1].isalnum() or text[a-1] in "_.,"):
                        continue
                    if b < len(text) and (text[b].isalnum() or text[b] == "_"):
                        continue
                    literals.append(Decimal(match.group()))
            if literals and Decimal(str(value)) not in literals:
                error("number_not_supported", path, "Value is not a numeric literal in its cited evidence; record conversions separately for review.")
            elif not literals:
                review("number_not_verified", path, "No standalone numeric literal in evidence. Written numbers, filial notation and conversions require review; no number-word rules are used.")

    reading_ids = [r["id"] for r in document["readings"]]
    if len(reading_ids) != len(set(reading_ids)):
        error("duplicate_reading_id", "/readings", "Reading IDs must be unique.")
    if len(reading_ids) == 2 and not document["ambiguities"]:
        error("missing_ambiguity", "/ambiguities", "Two readings require a grounded ambiguity and clarification question.")
    if len(reading_ids) == 2 and document["readings"][0]["study"] == document["readings"][1]["study"]:
        error("duplicate_reading", "/readings", "Alternatives must describe different studies.")
    for i, ambiguity in enumerate(document["ambiguities"]):
        p = f"/ambiguities/{i}"
        check_evidence(ambiguity["evidence"], p + "/evidence")
        if set(ambiguity["alternatives"]) != set(reading_ids):
            error("ambiguity_references", p, "Alternatives must identify the two supplied readings.")
        review("ambiguity", p, ambiguity["question"])

    for i, reading in enumerate(document["readings"]):
        s = reading["study"]
        base = f"/readings/{i}/study"
        groups = {key: {x["id"]: x for x in s[key]} for key in
                  ("organisms", "units", "factors", "responses", "assays", "counts", "stages", "power_inputs", "constraints")}
        groups["goals"] = {x["id"]: x for x in s["analysis"]["goals"]}
        ids = [x["id"] for key in groups if key != "goals" for x in s[key]] + [x["id"] for x in s["analysis"]["goals"]]
        if len(ids) != len(set(ids)):
            error("duplicate_entity_id", base, "Entity IDs must be unique within one reading, across entity types.")

        def link(fact, targets, path):
            value = fact["value"]
            if value is not None and not any(value in groups[t] for t in targets):
                error("reference", base + path, f"Unknown or wrong-kind reference {value!r}; expected {targets}.")

        for j, u in enumerate(s["units"]):
            link(u["organism"], ["organisms"], f"/units/{j}/organism")
            link(u["parent"], ["units"], f"/units/{j}/parent")
        for j, f in enumerate(s["factors"]):
            p = f"/factors/{j}"
            link(f["applied_to"], ["units"], p + "/applied_to")
            link(f["observed_on"], ["units"], p + "/observed_on")
            levels = [v["value"] for v in f["levels"]]
            if None in levels:
                error("unnamed_level", base + p, "Use an empty/partial levels list, not null level entries.")
            if len(levels) != len(set(levels)):
                error("duplicate_level", base + p, "Named levels must be unique.")
            for k, level in enumerate(f["levels"]):
                quotes = [e["quote"] for e in level["evidence"]]
                if level["value"] not in quotes and level["value"] != " ".join(quotes):
                    error("level_not_copied", base + p + f"/levels/{k}", "Level must copy a quote or concatenate its exact fragments with spaces.")
            n = f["n_levels"]["value"]
            if n is not None and (n < len(levels) or (f["levels_complete"]["value"] is True and n != len(levels))):
                error("level_count", base + p, "Named levels and stated count disagree.")
            if f["role"]["value"] != "applied" and f["applied_to"]["value"] is not None:
                error("factor_application", base + p, "Only an applied factor has an allocation unit; grouping/measurement is not application.")
        for collection, field, targets in (("responses", "measured_on", ["units"]), ("responses", "stage", ["stages"]),
                ("assays", "sample_unit", ["units"]), ("assays", "stage", ["stages"]),
                ("counts", "unit", ["units"]), ("counts", "stage", ["stages"]),
                ("power_inputs", "scope", ["factors", "responses", "goals", "units"])):
            for j, item in enumerate(s[collection]):
                link(item[field], targets, f"/{collection}/{j}/{field}")
        for j, count in enumerate(s["counts"]):
            scope = count["scope"]["value"]
            per = count["per"]
            if scope == "total" and per:
                error("count_scope", base + f"/counts/{j}", "A total cannot also be per another entity.")
            if scope in {"per_group", "per_combination", "per_unit", "per_stage"} and (not per or any(x["value"] is None for x in per)):
                error("count_scope", base + f"/counts/{j}", "A per-* count must identify its denominator(s); otherwise leave scope not_stated.")
            targets = {"per_group": ["factors"], "per_combination": ["factors"], "per_unit": ["units"], "per_stage": ["stages"]}.get(scope, ["factors", "units", "stages"])
            for k, f in enumerate(per):
                link(f, targets, f"/counts/{j}/per/{k}")
            selected = []
            for k, condition in enumerate(count["at_levels"]):
                link(condition["factor"], ["factors"], f"/counts/{j}/at_levels/{k}/factor")
                fid, level = condition["factor"]["value"], condition["level"]["value"]
                selected.append(fid)
                known = groups["factors"].get(fid)
                if level is None or (known and level not in [x["value"] for x in known["levels"]]):
                    error("count_level", base + f"/counts/{j}/at_levels/{k}", "A group-specific count must reference a named level of its factor.")
            if len(selected) != len(set(selected)):
                error("count_level", base + f"/counts/{j}/at_levels", "Select at most one level per factor in a count record.")
        for j, stage in enumerate(s["stages"]):
            for k, f in enumerate(stage["after"]):
                link(f, ["stages"], f"/stages/{j}/after/{k}")
            for k, f in enumerate(stage["participants"]):
                link(f, ["units"], f"/stages/{j}/participants/{k}")

        def check_cycles(collection, field, multiple=False):
            visiting, done = set(), set()
            def visit(key):
                if key in visiting:
                    return True
                if key in done or key not in groups[collection]:
                    return False
                visiting.add(key)
                value = groups[collection][key][field]
                edges = value if multiple else [value]
                cyclic = any(visit(x["value"]) for x in edges if x["value"] is not None)
                visiting.remove(key)
                done.add(key)
                return cyclic
            if any(visit(key) for key in groups[collection]):
                error("cycle", base + "/" + collection, "Hierarchy/stage dependencies must be acyclic.")
        check_cycles("units", "parent")
        check_cycles("stages", "after", multiple=True)

        if sum(r["primary"]["value"] is True for r in s["responses"]) > 1:
            error("multiple_primary_responses", base + "/responses", "This version permits at most one stated primary response.")
        link(s["analysis"]["primary_goal"], ["goals"], "/analysis/primary_goal")
        for j, g in enumerate(s["analysis"]["goals"]):
            p = f"/analysis/goals/{j}"
            link(g["response"], ["responses"], p + "/response")
            for k, t in enumerate(g["terms"]):
                link(t["factor"], ["factors"], p + f"/terms/{k}/factor")
            tested = [t for t in g["terms"] if t["role"]["value"] != "adjustment" and t["factor"]["value"] is not None]
            if g["goal"]["value"] == "interaction" and len({t["factor"]["value"] for t in tested}) < 2:
                error("goal_terms", base + p, "Interaction requires two distinct tested factors.")
            if g["goal"]["value"] == "time_course" and not any(t["role"]["value"] == "time" for t in tested):
                error("goal_terms", base + p, "Time course requires a time term.")
            if g["goal"]["value"] == "trend" and not any(groups["factors"].get(t["factor"]["value"], {}).get("scale", {}).get("value") == "numeric" for t in tested):
                error("goal_terms", base + p, "Trend requires a numeric factor.")
            if g["goal"]["value"] == "none_stated" and g["terms"]:
                error("goal_terms", base + p, "none_stated cannot also assert goal terms.")
            if g["goal"]["value"] in {"none_stated", "unsupported"}:
                review("goal_unresolved", base + p, "No supported analysis goal has been established.")

        pop = s["population"]
        if pop:
            link(pop["stage"], ["stages"], "/population/stage")
            n = pop["n_founders"]["value"]
            if n is not None and len(pop["parents"]) > n:
                error("founder_count", base + "/population", "More named parents than stated founders.")
            if pop["generations"]["value"] is not None and pop["generation_basis"]["value"] is None:
                review("generation_basis", base + "/population", "Clarify cycles versus a filial generation label.")
            if pop["mating"]["value"] in {"selfing", "ril", "sib_mating", "inbreeding_unspecified"} and pop["starting_material"]["value"] is None:
                review("starting_material", base + "/population", "Starting material is unstated; do not introduce an F1 cross.")
            if pop["mating"]["value"] in {"inbreeding_unspecified", "other"}:
                review("mating_unresolved", base + "/population", "Clarify the mating method before choosing a simulator.")
            line_count = pop["n_lines"]["value"]
            population_stage = pop["stage"]["value"]
            same_stage_totals = [
                c["amount"]["value"] for c in s["counts"]
                if population_stage is not None and c["stage"]["value"] == population_stage
                and c["kind"]["value"] == "lines" and c["scope"]["value"] == "total"
                and not c["at_levels"]
            ]
            if line_count is not None and any(v is not None and v != line_count for v in same_stage_totals):
                error("line_count", base + "/population/n_lines", "Population and same-stage total line count disagree.")
        for j, p in enumerate(s["power_inputs"]):
            if p["name"]["value"] in {"alpha", "target_power", "p_reference", "p_treatment", "attrition", "event_probability"}:
                value = p["amount"]["value"]
                if value is not None and not 0 <= value <= 1:
                    error("probability_range", base + f"/power_inputs/{j}/amount", "Probabilities must be proportions in [0, 1].")
        for j, m in enumerate(s["missing"]):
            try:
                target = resolve_pointer(s, m["path"])
                if target is not None and target != [] and not (is_fact(target) and target["value"] is None):
                    error("missing_not_empty", base + f"/missing/{j}", "Missing pointer targets an already supplied value.")
            except (KeyError, IndexError, TypeError, ValueError):
                error("missing_pointer", base + f"/missing/{j}", "Missing pointer must resolve within this study.")
        for j, _ in enumerate(s["unsupported"]):
            review("unsupported", base + f"/unsupported/{j}", "Retain this request; do not substitute a supported workflow.")

    if version in ("0.1.1", "0.1.2", "0.1.3"):
        if version in ("0.1.2", "0.1.3"):
            import normalization_v2 as numeric_rules
        else:
            import normalization as numeric_rules
        expected = numeric_rules.expected_records(document)
        supplied = sorted(document["normalizations"], key=lambda n: n["path"])
        if supplied != expected:
            error("normalization_provenance", "/normalizations", "Derived normalization records must exactly match recomputed evidence, arithmetic, spans and target paths.")
    report["valid"] = not report["errors"]
    report["review_required"] = bool(report["review"])
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help="Explicit JSON files only; no discovery or split loading")
    parser.add_argument("--strict", action="store_true", help="Exit 2 for review flags as well as invalid documents")
    args = parser.parse_args(argv)
    failed = False
    for path in args.files:
        try:
            result = validate(read_json(path))
        except (OSError, ValueError) as exc:
            result = {"valid": False, "review_required": False, "errors": [{"code": "input", "path": "/", "message": str(exc)}]}
        print(json.dumps({"file": str(path), **result}, ensure_ascii=False, allow_nan=False))
        failed |= not result["valid"] or (args.strict and result["review_required"])
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
