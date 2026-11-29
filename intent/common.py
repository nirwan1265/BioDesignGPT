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

Rules: read only the question. Never invent levels, numbers or factors. Every evidence string must appear in the
question exactly. "Does A differ between B" with A an effect or response is an interaction of A's factor with B."""


def messages(question, shots=True, answer=None):
    msgs = [{"role": "system", "content": INSTRUCTIONS}]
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
        if _norm(t.get("evidence")) not in q or not _norm(t.get("evidence")):
            p.append(f"evidence not in question: {t.get('evidence')!r}")
        for lv in t.get("levels") or []:
            if _norm(lv) not in q:
                p.append(f"level not in question: {lv!r}")
    r = label.get("response")
    if r is not None:
        if not isinstance(r, dict) or not r.get("name"):
            p.append("bad response")
        elif _norm(r.get("evidence")) not in q:
            p.append(f"response evidence not in question: {r.get('evidence')!r}")
    for m in label.get("missing") or []:
        if m not in MISSING:
            p.append(f"bad missing {m}")
    roles = [t.get("role") for t in terms if isinstance(t, dict)]
    tested = [r for r in roles if r not in ("adjustment", "covariate")]
    if g == "interaction" and len(tested) < 2:
        p.append("interaction needs two tested terms")
    if g == "interaction" and not any(r in ("modifier", "time") for r in roles):
        p.append("interaction needs a modifier or time term")
    if g == "time_course" and "time" not in roles:
        p.append("time_course needs a time term")
    if g == "trend" and "dose" not in roles:
        p.append("trend needs a dose term")
    if g == "none_stated" and terms:
        p.append("none_stated with goal terms")
    if g == "none_stated" and label["evidence_status"] != "not_stated":
        p.append("none_stated must be not_stated")
    return p


def summary(label):
    """Compact comparable form: goal + sorted (factor role) of tested terms."""
    if not isinstance(label, dict):
        return None
    terms = sorted((_norm(t.get("factor")), t.get("role")) for t in label.get("goal_terms") or []
                   if isinstance(t, dict) and t.get("role") not in ("adjustment",))
    return {"goal": label.get("analysis_goal"), "terms": terms}
