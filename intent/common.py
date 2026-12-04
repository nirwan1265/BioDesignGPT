"""Shared pieces of the intent extractor: the instructions, the worked examples, and the label check.

The same messages() is used to label with the teacher (Qwen2.5-32B) and to train and run the student, so a
label and a prediction always come from the same instructions.
"""
import json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = json.load(open(os.path.join(HERE, "intent_schema.json"), encoding="utf-8"))
SHOTS = [json.loads(l) for l in open(os.path.join(HERE, "shots.jsonl"), encoding="utf-8") if l.strip()]

GOALS = SCHEMA["properties"]["analysis_goal"]["enum"]
ROLES = SCHEMA["properties"]["goal_terms"]["items"]["properties"]["role"]["enum"]
REQUESTS = SCHEMA["properties"]["request"]["items"]["enum"]
MISSING = SCHEMA["properties"]["missing"]["items"]["enum"]
STATUS = SCHEMA["properties"]["evidence_status"]["enum"]

INSTRUCTIONS = """You read a researcher's description of an experiment and say what their question asks for.
Answer with one JSON object and nothing else, with these keys:

request: what they want from us, any of design, sample_size, analysis, other.
analysis_goal: the comparison or estimate that answers their scientific question, one of:
  treatment_effect  does the outcome differ between levels of a treatment or group (each level vs a reference)
  interaction       does the effect of one factor differ across levels of another (also: does a time trajectory
                    differ between groups; does a genotype change how plants respond to a treatment)
  time_course       does the outcome change over time at all
  trend             a slope along a numeric dose, concentration or gradient
  survival          time to an event (germination, death, flowering day, failure) between groups
  regression        slope of the outcome on measured continuous predictors
  association       markers associated with a trait (GWAS, eQTL)
  qtl_mapping       QTL in an experimental cross
  genomic_prediction, variance_components (heritability), ranking (which entries are best),
  differential_abundance, community_composition, alpha_diversity (microbiome), cell_composition,
  transcript_usage, biomarker_classification, coexpression_network,
  correlation (between two measured variables), agreement (between raters or methods),
  expected_ratio (counts against an expected ratio such as 3:1),
  none_stated       nothing is compared and no factor is named,
  unsupported       a clear goal that is not in this list; then give unsupported_label.
secondary_goals: other goals the question also asks for (may be empty).
evidence_status: explicit (the question states the comparison), implied (a factor or treatment is named but no
  comparison words: a named treatment implies treatment_effect), not_stated.
goal_terms: the factors the goal involves, each {factor, role, levels, evidence}. role is treatment, modifier
  (the factor that changes another's effect), time, dose, group, covariate, adjustment (adjusted for, not
  tested) or marker. levels only when the question names them. evidence is copied exactly from the question.
response: {name, evidence} of the measured outcome, or null.
requested_comparison: one plain sentence saying what is compared with what, or null.
missing: what the comparison needs that the question does not say, any of reference_level, factor_levels,
  replicates, outcome, experimental_unit, time_points, effect_size, variability, follow_up, covariates.

Conventions (follow them exactly, so the same kind of question always gets the same label):
- Many questions only describe the experiment and never say what they want to compare. Then the goal is
  treatment_effect, implied, on the factors the experimenter applies or compares (treatments, genotypes, tissues,
  groups). List every crossed factor as a goal term: applied ones as treatment, pre-existing ones (genotype,
  tissue, sex, population) as group, sampling times as time. Do NOT call it interaction or time_course just because
  two factors or several times are crossed.
- interaction only when the question says one factor's effect depends on another ("does the X effect differ
  between", "respond differently", "does the mutant change how ... responds", "genotype-specific response",
  "does the trajectory differ"); then the factor whose effect is changed is treatment (or time) and the factor
  that changes it is modifier.
- time_course only when the question asks about change over time itself ("which genes change over time", "how
  does it develop over the season").
- Blocks, cages, pens, litters, trays, batches, plots, replicates and subsamples are never goal terms.
- none_stated only when no factor or group is named at all; then goal_terms is empty.
- Some data types have their own implied goal (the same defaults Biodes uses): microbiome amplicon or
  metagenomics → differential_abundance (secondary community_composition); GWAS or eQTL panels → association;
  crosses and bulked segregant analysis → qtl_mapping; genomic prediction → genomic_prediction; time to an event
  → survival. Selection scans and pathway enrichment are unsupported.
- The same word can ask for different goals; decide by what is compared:
  testing a gene (a mutant, knockout, edited, transgenic or overexpression line against wild type, or "a new gene"
  for a trait) is treatment_effect with the genotype as treatment. Finding a gene is not testing one: finding,
  mapping or locating the gene(s) behind a trait by crossing, selfing or intercrossing parents and studying the
  progeny is qtl_mapping; by randomly mating or open-pollinating a set of founders, or by scanning many genotypes
  or markers in a panel or population, it is association. The trait (dwarfism, height, flowering time) is the
  response, never a goal term, and has no levels to compare.
  "best": which entries (lines, varieties, strains) rank highest → ranking; which level of an applied treatment
  works best → treatment_effect (trend when the levels are numeric doses or rates).
  "consistent" or "the same": a treatment effect the same across another factor → interaction; two methods,
  instruments or raters giving the same values → agreement; the same individuals ranking alike across years or
  repeated measurements → variance_components (repeatability).
  "predict": traits of untested lines from markers → genomic_prediction; which measured features tell groups apart
  → biomarker_classification; how an outcome changes with a measured continuous variable → regression.
  "how fast" or "how long": time until an event happens (death, wilting, germination, flowering) → survival; how a
  measured value changes over the days → time_course; "slower" or "smaller" in one group than another →
  treatment_effect (or interaction when the difference itself is compared across another factor).
- Copy every level the question names into levels ("low and high phosphorus" → ["low phosphorus", "high
  phosphorus"]; "wild type vs knockout" → ["wild type", "knockout"]).
- Read only the question. Never invent levels, numbers or factors. Copy evidence from the question; if the factor
  is named in pieces (e.g. "edited embryos (n = 8) vs control embryos") you may join the pieces with "vs" or "and"."""


_V3_ADDED = '- The same word can ask for different goals; decide by what is compared:\n  testing a gene (a mutant, knockout, edited, transgenic or overexpression line against wild type, or "a new gene"\n  for a trait) is treatment_effect with the genotype as treatment. Finding a gene is not testing one: finding,\n  mapping or locating the gene(s) behind a trait by crossing, selfing or intercrossing parents and studying the\n  progeny is qtl_mapping; by randomly mating or open-pollinating a set of founders, or by scanning many genotypes\n  or markers in a panel or population, it is association. The trait (dwarfism, height, flowering time) is the\n  response, never a goal term, and has no levels to compare.\n  "best": which entries (lines, varieties, strains) rank highest → ranking; which level of an applied treatment\n  works best → treatment_effect (trend when the levels are numeric doses or rates).\n  "consistent" or "the same": a treatment effect the same across another factor → interaction; two methods,\n  instruments or raters giving the same values → agreement; the same individuals ranking alike across years or\n  repeated measurements → variance_components (repeatability).\n  "predict": traits of untested lines from markers → genomic_prediction; which measured features tell groups apart\n  → biomarker_classification; how an outcome changes with a measured continuous variable → regression.\n  "how fast" or "how long": time until an event happens (death, wilting, germination, flowering) → survival; how a\n  measured value changes over the days → time_course; "slower" or "smaller" in one group than another →\n  treatment_effect (or interaction when the difference itself is compared across another factor).\n- Copy every level the question names into levels ("low and high phosphorus" → ["low phosphorus", "high\n  phosphorus"]; "wild type vs knockout" → ["wild type", "knockout"]).\n'
INSTRUCTIONS_VERSION = "v4"
# round 4 (v4) splits finding a gene (qtl_mapping / association, trait = response) from testing one (treatment_effect);
# v3 is rebuilt exactly from it so r3 is scored with its own prompt
_V3_GENE = '  testing a gene (a mutant, knockout, edited, transgenic or overexpression line against wild type, or "a new gene"\n  for a trait) is treatment_effect with the genotype as treatment; association only when many genotypes or markers\n  in a panel or population are scanned for links to a trait; qtl_mapping only for a cross.\n'
_V4_GENE = '  testing a gene (a mutant, knockout, edited, transgenic or overexpression line against wild type, or "a new gene"\n  for a trait) is treatment_effect with the genotype as treatment. Finding a gene is not testing one: finding,\n  mapping or locating the gene(s) behind a trait by crossing, selfing or intercrossing parents and studying the\n  progeny is qtl_mapping; by randomly mating or open-pollinating a set of founders, or by scanning many genotypes\n  or markers in a panel or population, it is association. The trait (dwarfism, height, flowering time) is the\n  response, never a goal term, and has no levels to compare.\n'
_INSTRUCTIONS_V3 = INSTRUCTIONS.replace(_V4_GENE, _V3_GENE)
_V3_ADDED_V3 = _V3_ADDED.replace(_V4_GENE, _V3_GENE)
# the instructions each student was trained with (r1, r2: v2; r3: v3), so a model is scored with its own prompt
INSTRUCTIONS_BY_VERSION = {"v2": _INSTRUCTIONS_V3.replace(_V3_ADDED_V3, ""), "v3": _INSTRUCTIONS_V3, "v4": INSTRUCTIONS}

# round 5 (v5): the population block, an interaction with only one factor named, population structure unsupported.
# v4 stays byte for byte in INSTRUCTIONS_BY_VERSION["v4"]; v5 is built from it by three replacements and one addition.
_V4_MISSING = """missing: what the comparison needs that the question does not say, any of reference_level, factor_levels,
  replicates, outcome, experimental_unit, time_points, effect_size, variability, follow_up, covariates."""
_V5_MISSING = """missing: what the comparison needs that the question does not say, any of reference_level, factor_levels,
  replicates, outcome, experimental_unit, time_points, effect_size, variability, follow_up, covariates,
  second_factor (an interaction is asked but only one factor is named).
population: only for a breeding, mapping or diversity population (crosses, RILs, a panel of lines, randomly mated
  founders); otherwise null. {founders, mating, generations, individuals}, each null unless the question states it:
  founders {n, evidence}: how many parents, founders or starting plants or animals ("50 poplar seedlings" -> 50);
  mating {type, evidence}: how the population is made, one of panel (existing lines or individuals, no new
  crosses), f2, biparental, backcross, ril, selfing, sib_mating, dh, nam, magic, random_mating (founders mated or
  open-pollinated at random);
  generations {n, evidence}: generations of mating, selfing or backcrossing;
  individuals {n, evidence}: how many offspring, lines or individuals are grown and measured ("200 F2 plants" -> 200).
  n is a number the evidence states (in digits or words); never a default."""
_V4_INTERACTION = """- interaction only when the question says one factor's effect depends on another"""
_V5_INTERACTION = """- An interaction asked with only one factor named ("the interacting effects of gene X"): interaction with that
  factor as treatment and second_factor in missing. Never invent the other factor.
- interaction only when the question says one factor's effect depends on another"""
_V4_UNSUPPORTED = "Selection scans and pathway enrichment are unsupported."
_V5_UNSUPPORTED = ("Selection scans, pathway enrichment and population structure (how populations,\n"
                   "  breeds or countries differ genetically, ancestry) are unsupported.")
_INSTRUCTIONS_V4 = INSTRUCTIONS
for _a, _b in ((_V4_MISSING, _V5_MISSING), (_V4_INTERACTION, _V5_INTERACTION), (_V4_UNSUPPORTED, _V5_UNSUPPORTED)):
    assert _INSTRUCTIONS_V4.count(_a) == 1, _a[:40]
INSTRUCTIONS = (_INSTRUCTIONS_V4.replace(_V4_MISSING, _V5_MISSING).replace(_V4_INTERACTION, _V5_INTERACTION)
                .replace(_V4_UNSUPPORTED, _V5_UNSUPPORTED))
INSTRUCTIONS_VERSION = "v5"
INSTRUCTIONS_BY_VERSION["v5"] = INSTRUCTIONS
MATINGS = SCHEMA["properties"]["population"]["properties"]["mating"]["properties"]["type"]["enum"]
_NUM_WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                         "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
_NUM_WORDS.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100,
                   "a hundred": 100, "one hundred": 100, "a thousand": 1000, "one thousand": 1000, "dozen": 12, "a dozen": 12})


def number_in(n, text):
    """True when the integer n is written in text, in digits (also with thousands commas) or as a number word."""
    t = (text or "").lower()
    digits = [int(x.replace(",", "")) for x in re.findall(r"(?<![a-z])\d[\d,]*", t) if x.replace(",", "").isdigit()]
    if n in digits:
        return True
    return any(v == n and re.search(rf"\b{re.escape(w)}\b", t) for w, v in _NUM_WORDS.items())


def run_tag():
    """Tag that makes every output file name unique: the SLURM job id on the cluster, else the local time."""
    import time
    return os.environ.get("SLURM_JOB_ID") or time.strftime("%Y%m%d-%H%M%S")


def new_file(path):
    """Open a file for writing only if it does not exist yet: outputs are never overwritten."""
    if os.path.exists(path):
        raise SystemExit(f"{path} exists; outputs are never overwritten (pick another --tag or move the old file)")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    return open(path, "x", encoding="utf-8")


def messages(question, shots=True, answer=None, version=None):
    msgs = [{"role": "system", "content": INSTRUCTIONS_BY_VERSION[version] if version else INSTRUCTIONS}]
    if shots:
        for s in SHOTS:
            msgs.append({"role": "user", "content": s["prompt"]})
            msgs.append({"role": "assistant", "content": json.dumps(s["label"], ensure_ascii=False)})
    msgs.append({"role": "user", "content": question})
    if answer is not None:
        msgs.append({"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)})
    return msgs


def parse(text):
    """First JSON object in the model's text, or None."""
    if not text:
        return None
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    i = text.find("{")
    if i < 0:
        return None
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[i:j + 1])
                except json.JSONDecodeError:
                    return None
    return None


def _norm(s):
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def in_question(evidence, q_norm):
    """Evidence is in the question as a whole, or as pieces joined by vs / and / or / commas (each piece present)."""
    e = _norm(evidence)
    if not e:
        return False
    if e in q_norm:
        return True
    pieces = [x.strip(" .;:()") for x in re.split(r"\s+(?:vs\.?|versus|and|or|compared (?:to|with)|relative to|against)\s+|[,;]\s*", e)]
    pieces = [x for x in pieces if len(x) >= 2]
    return bool(pieces) and all(x in q_norm for x in pieces)


def check(label, question):
    """Problems with a label: schema, evidence not in the question, goal without the terms it needs."""
    if not isinstance(label, dict):
        return ["not a JSON object"]
    p = []
    q = _norm(question)
    for k in SCHEMA["required"]:
        if k not in label:
            p.append(f"missing key {k}")
    if p:
        return p
    if not isinstance(label["request"], list) or not label["request"] or any(r not in REQUESTS for r in label["request"]):
        p.append("bad request")
    g = label["analysis_goal"]
    if g not in GOALS:
        p.append(f"unknown goal {g}")
    if g == "unsupported" and not label.get("unsupported_label"):
        p.append("unsupported without unsupported_label")
    for s in label.get("secondary_goals") or []:
        if s not in GOALS:
            p.append(f"unknown secondary goal {s}")
    if label["evidence_status"] not in STATUS:
        p.append("bad evidence_status")
    terms = label["goal_terms"] if isinstance(label["goal_terms"], list) else []
    for t in terms:
        if not isinstance(t, dict) or not t.get("factor"):
            p.append("goal term without factor")
            continue
        if t.get("role") not in ROLES:
            p.append(f"bad role {t.get('role')}")
        if not in_question(t.get("evidence"), q):
            p.append(f"evidence not in question: {t.get('evidence')!r}")
        for lv in t.get("levels") or []:
            if _norm(lv) not in q:
                p.append(f"level not in question: {lv!r}")
    r = label.get("response")
    if r is not None:
        if not isinstance(r, dict) or not r.get("name"):
            p.append("bad response")
        elif not in_question(r.get("evidence"), q):
            p.append(f"response evidence not in question: {r.get('evidence')!r}")
    for m in label.get("missing") or []:
        if m not in MISSING:
            p.append(f"bad missing {m}")
    roles = [t.get("role") for t in terms if isinstance(t, dict)]
    tested = [r for r in roles if r not in ("adjustment", "covariate")]
    one_named = "second_factor" in (label.get("missing") or [])
    if g == "interaction" and len(tested) < 2 and not (one_named and len(tested) == 1):
        p.append("interaction needs two tested terms (or one, with second_factor in missing)")
    if g == "interaction" and not one_named and not any(r in ("modifier", "time") for r in roles):
        p.append("interaction needs a modifier or time term")
    if one_named and (g != "interaction" or len(tested) != 1):
        p.append("second_factor only for an interaction with one named factor")
    pop = label.get("population")
    if pop is not None:
        if not isinstance(pop, dict):
            p.append("bad population")
        else:
            for k in ("founders", "generations", "individuals"):
                v = pop.get(k)
                if v is None:
                    continue
                if not isinstance(v, dict) or not isinstance(v.get("n"), int) or v["n"] < 1:
                    p.append(f"bad population.{k}")
                elif not in_question(v.get("evidence"), q):
                    p.append(f"population.{k} evidence not in question: {v.get('evidence')!r}")
                elif not number_in(v["n"], v.get("evidence")):
                    p.append(f"population.{k} n {v['n']} not written in its evidence")
            m = pop.get("mating")
            if m is not None:
                if not isinstance(m, dict) or m.get("type") not in MATINGS:
                    p.append("bad population.mating")
                elif not in_question(m.get("evidence"), q):
                    p.append(f"population.mating evidence not in question: {m.get('evidence')!r}")
    if g == "time_course" and "time" not in roles:
        p.append("time_course needs a time term")
    if g == "trend" and "dose" not in roles:
        p.append("trend needs a dose term")
    if label["evidence_status"] == "implied" and g in ("interaction", "time_course"):
        p.append("implied goal cannot be interaction or time_course (convention: a description without comparison words is treatment_effect)")
    if g == "none_stated" and terms:
        p.append("none_stated with goal terms")
    if g == "none_stated" and label["evidence_status"] != "not_stated":
        p.append("none_stated must be not_stated")
    return p


ROLE_CLASS = {"treatment": "compared", "group": "compared", "modifier": "modifier", "time": "time", "dose": "dose",
              "covariate": "covariate", "adjustment": "adjustment", "marker": "marker"}
_STOP = {"vs", "and", "or", "the", "of", "a", "an", "with", "without", "at", "in", "on", "to"}


def _toks(s):
    return set(re.findall(r"[a-z0-9]+", (s or "").lower())) - _STOP


MAPPING_GOALS = ("qtl_mapping", "association")


def trait_as_factor(label):
    """True when a mapping label (qtl_mapping, association) also lists its measured trait as a goal term: under the
    v4 convention the trait is the response only. Matched by overlapping words between a term and the response,
    the same overlap rule as same()."""
    if not isinstance(label, dict) or label.get("analysis_goal") not in MAPPING_GOALS:
        return False
    r = label.get("response") if isinstance(label.get("response"), dict) else {}
    R = _toks(r.get("evidence")) | _toks(r.get("name"))
    if not R:
        return False
    for t in label.get("goal_terms") or []:
        if isinstance(t, dict):
            T = _toks(t.get("evidence"))
            if T and len(T & R) / len(T | R) >= 0.3:
                return True
    return False


def same(la, lb):
    """Two labels mean the same: same goal, and the tested terms pair up by overlapping evidence with the same role
    class (treatment and group count as one class; factor names are ignored)."""
    if not (isinstance(la, dict) and isinstance(lb, dict)) or la.get("analysis_goal") != lb.get("analysis_goal"):
        return False
    ta = [t for t in la.get("goal_terms") or [] if isinstance(t, dict) and t.get("role") != "adjustment"]
    tb = [t for t in lb.get("goal_terms") or [] if isinstance(t, dict) and t.get("role") != "adjustment"]
    if len(ta) != len(tb):
        return False
    used = set()
    for t in ta:
        A = _toks(t.get("evidence")) | _toks(t.get("factor"))
        hit = None
        for j, u in enumerate(tb):
            if j in used or ROLE_CLASS.get(t.get("role")) != ROLE_CLASS.get(u.get("role")):
                continue
            B = _toks(u.get("evidence")) | _toks(u.get("factor"))
            if A and B and len(A & B) / len(A | B) >= 0.3:
                hit = j
                break
        if hit is None:
            return False
        used.add(hit)
    return True


def summary(label):
    """Compact comparable form: goal + sorted (factor role) of tested terms."""
    if not isinstance(label, dict):
        return None
    terms = sorted((_norm(t.get("factor")), t.get("role")) for t in label.get("goal_terms") or []
                   if isinstance(t, dict) and t.get("role") not in ("adjustment",))
    return {"goal": label.get("analysis_goal"), "terms": terms}


def resolve(row, question):
    """The label to keep from the teacher's two passes: (label, status, problems).
    status: agreed (both pass the check and mean the same), one_valid (only one pass passes the check),
    disagree (both pass but differ), invalid (neither passes)."""
    la, lb = row.get("a"), row.get("b")
    pa, pb = check(la, question), check(lb, question)
    if not pa and not pb:
        return (la, "agreed", []) if same(la, lb) else (la, "disagree", [])
    if not pa:
        return la, "one_valid", pb
    if not pb:
        return lb, "one_valid", pa
    return la, "invalid", pa
