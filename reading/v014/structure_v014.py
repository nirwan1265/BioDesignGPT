"""0.1.4 structural checks, copied without relaxing 0.1.3 relationship rules."""
from validate import is_fact, resolve_pointer


def check_structure(document, error, review):
    reading_ids = [r["id"] for r in document["readings"]]
    if len(reading_ids) != len(set(reading_ids)):
        error("duplicate_reading_id", "/readings", "Reading IDs must be unique.")
    if len(reading_ids) == 2 and not document["ambiguities"]:
        error("missing_ambiguity", "/ambiguities", "Two readings require a grounded ambiguity and clarification question.")
    if len(reading_ids) == 2 and document["readings"][0]["study"] == document["readings"][1]["study"]:
        error("duplicate_reading", "/readings", "Alternatives must describe different studies.")
    for i, ambiguity in enumerate(document["ambiguities"]):
        p = f"/ambiguities/{i}"
        # Evidence is checked independently for every node by validate_v014.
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
