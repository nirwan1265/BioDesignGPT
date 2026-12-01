"""Shared, offline preparation helpers. No split discovery or model inference."""
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import re
import sys
from collections.abc import Mapping

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from codec import compact, expand
from validate import read_json
from decoder_profile_r2 import DECODER, PROFILE, derive, ordered

VERSION = "0.1.3"
PREP = "prep2"
PROMPT = ROOT / "PROMPT_PROPOSAL.v0.1.3.txt"
SCHEMA = ROOT / "schemas/study_reading.compact.v0.1.3.schema.json"
SELECTION = ROOT / "pilot/dev_questions.v0.1.2.prep1.json"
TOKENIZER_MANIFEST = ROOT / "pilot/tokenizer.v0.1.2.prep1.json"
ORIGINAL = ("ambiguous_nitrogen", "mouse_knockout_mating", "nested_repeated_units",
            "nitrogen_efficiency", "nitrogen_rate", "sorghum_explicit_selfing",
            "sorghum_inbreeding", "unnamed_levels")
NUMERIC = ("power_percentages", "dozen_plots", "thousands_lines_cells", "implied_pair")
SHOTS = ("nested_repeated_units", "sorghum_explicit_selfing")
TEACHER = "Qwen/Qwen2.5-32B-Instruct"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def write_json(path, obj):
    with Path(path).open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def run_tag(run_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise ValueError("run-id must use letters, digits, underscores or hyphens")
    return f"v{VERSION}_{PREP}_{run_id}"


def run_directory(out_root, run_id):
    return Path(out_root) / ("reading_prep_" + run_tag(run_id))


def artifact(directory, kind, run_id, suffix="json"):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", kind):
        raise ValueError("invalid artifact kind")
    return Path(directory) / f"{kind}_{run_tag(run_id)}.{suffix}"


def offline():
    # Set before importing Hugging Face or vLLM. Never fall back to a download.
    for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE", "VLLM_NO_USAGE_STATS"):
        os.environ[key] = "1"
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"


def versions():
    result = {"python": sys.version}
    for name in ("transformers", "tokenizers", "jsonschema", "huggingface-hub", "vllm", "xgrammar", "torch"):
        try:
            result[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            result[name] = "not installed"
    return result


def fixtures():
    result = []
    for name in ORIGINAL:
        p = ROOT / "examples" / (name + ".json")
        original = read_json(p)
        c = ordered(compact(original, version=VERSION), read_json(SCHEMA))
        result.append({"name": name, "source": original["source"], "compact": c,
                       "full": expand(c, original["source"]), "files": {str(p.relative_to(ROOT)): sha(p)}})
    for name in NUMERIC:
        base = ROOT / "examples/v0.1.2"
        paths = {form: base / f"{name}.{form}.json" for form in ("source", "compact", "full")}
        src, c, full = [read_json(paths[k]) for k in ("source", "compact", "full")]
        if expand(c, src) != full:
            raise ValueError(f"Stored full fixture differs from expansion: {name}")
        c = ordered(compact(full, version=VERSION), read_json(SCHEMA))
        full = expand(c, src)
        result.append({"name": name, "source": src, "compact": c, "full": full,
                       "files": {str(p.relative_to(ROOT)): sha(p) for p in paths.values()}})
    return result


def questions():
    selected = read_json(SELECTION)
    rows = selected["questions"]
    if len(rows) != 2 or {r["id"] for r in rows} != {"pq_0066", "pq_1486"}:
        raise ValueError("Preparation is limited to the two committed dev questions")
    for r in rows:
        if r["split"] != "dev" or digest(r["prompt"]) != r["prompt_sha256"]:
            raise ValueError("Invalid dev selection or question hash")
    return rows


def input_hashes():
    canonical = read_json(SCHEMA)
    decoder, policy = derive(canonical)
    if decoder != read_json(DECODER):
        raise ValueError("Decoder schema differs from deterministic projection")
    expected = read_json(PROFILE)
    if expected["policy"] != policy or expected["canonical_sha256"] != sha(SCHEMA) or expected["decoder_sha256"] != sha(DECODER):
        raise ValueError("Decoder profile/hash mismatch")
    paths = [PROMPT, SCHEMA, SELECTION, TOKENIZER_MANIFEST, DECODER, PROFILE, HERE / "decoder_profile.py", HERE / "decoder_profile_r2.py"]
    paths += [HERE / n for n in ("pilot_support_v013.py", "measure_pilot_tokens_v013.py", "schema_probes_v013.py", "dry_run_v013.py", "prepare.slurm")]
    paths += [ROOT / n for n in ("codec.py", "validate.py", "normalization.py", "normalization_v2.py")]
    for version in ("0.1.1", "0.1.2", "0.1.3"):
        p = ROOT / f"CONTRACT.v{version}.json"
        paths.append(p)
        for name, expected in read_json(p)["sha256"].items():
            f = ROOT / name
            if sha(f) != expected:
                raise ValueError("Frozen contract hash mismatch: " + name)
            paths.append(f)
    result = {str(p.relative_to(ROOT)): sha(p) for p in paths}
    for f in fixtures():
        result.update(f["files"])
    return result


def messages(question, shots=False):
    result = [{"role": "system", "content": PROMPT.read_text(encoding="utf-8")}]
    if shots:
        fs = {f["name"]: f for f in fixtures()}
        for name in SHOTS:
            f = fs[name]
            result.extend([{"role": "user", "content": f["source"]["text"]},
                           {"role": "assistant", "content": dumps(f["compact"])}])
    result.append({"role": "user", "content": question})
    return result


def count(tok, text):
    return len(tok.encode(text, add_special_tokens=False))


def chat_counts(tok, msgs, answer=None):
    rendered = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    input_ids = tok.encode(rendered, add_special_tokens=False)
    direct = tok.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True)
    if isinstance(direct, Mapping):
        direct = direct["input_ids"]
    if list(direct) != list(input_ids):
        raise ValueError("Chat tokenization differs between rendered and direct paths")
    result = {"input_tokens": len(input_ids), "input_sha256": digest(rendered),
              "input_framing_tokens": len(input_ids) - sum(count(tok, m["content"]) for m in msgs)}
    if answer is not None:
        full = tok.apply_chat_template(msgs + [{"role": "assistant", "content": answer}], tokenize=False, add_generation_prompt=False)
        result.update({"training_tokens": count(tok, full),
                       "training_framing_tokens": count(tok, full) - sum(count(tok, m["content"]) for m in msgs) - count(tok, answer)})
    return result


def p95(values):
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


def fingerprint_tokenizer(path):
    path = Path(path)
    expected = read_json(TOKENIZER_MANIFEST)
    files = {}
    for name in ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja"):
        actual = sha(path / name) if (path / name).is_file() else None
        wanted = expected["files"]["hf/" + name]["sha256"]
        files[name] = {"sha256": actual, "expected_sha256": wanted, "matches": actual == wanted}
    return {"path": str(path.resolve()), "repo": expected["repo"], "revision": expected["revision"],
            "matches": all(f["matches"] for f in files.values()), "files": files}


def tokenizer_candidates(explicit=None, pack_root=None):
    paths = [Path(explicit)] if explicit else sorted(Path(pack_root).glob("biodes-intent-1.5b-r3_*/hf"))
    return [fingerprint_tokenizer(p) for p in paths]


def load_tokenizer(path):
    offline()
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(str(path), local_files_only=True, trust_remote_code=False)
    template = tok.get_chat_template()  # Missing template is a blocking error.
    if not isinstance(template, str) or not template:
        raise ValueError("No explicit chat template in the tokenizer package")
    return tok, {"chat_template_sha256": digest(template), "chat_template": template}
