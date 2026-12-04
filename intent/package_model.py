#!/usr/bin/env python
"""Pack the trained intent student into files a CPU can run.

  1. merge the LoRA adapter into the base model            -> OUT/hf/
  2. convert to GGUF for llama.cpp (Q8_0, no build needed) -> OUT/<name>-q8_0.gguf
     (and Q4_K_M too when llama.cpp's llama-quantize binary is built)
  3. write the exact prompt the model was trained with     -> OUT/prompt.json
     (system instructions, JSON schema, decoding settings: Biodes and the app send exactly this)
  4. a model card                                          -> OUT/README.md

OUT must not exist yet (outputs are never overwritten). Runs on CPU in a few minutes for 1.5B.
"""
import argparse, hashlib, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common  # noqa: E402


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def merge(base, adapter, out_hf):
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    print(f"== merging {adapter} into {base}", flush=True)
    model = AutoModelForCausalLM.from_pretrained(base, torch_dtype=torch.bfloat16)
    model = PeftModel.from_pretrained(model, adapter).merge_and_unload()
    model.save_pretrained(out_hf, safe_serialization=True)
    AutoTokenizer.from_pretrained(base).save_pretrained(out_hf)


def convert(llama, out_hf, gguf, outtype):
    script = os.path.join(llama, "convert_hf_to_gguf.py")
    if not os.path.exists(script):
        sys.exit(f"!! {script} not found: clone llama.cpp on the login node first (see package.slurm)")
    env = dict(os.environ, PYTHONPATH=os.path.join(llama, "gguf-py") + os.pathsep + os.environ.get("PYTHONPATH", ""))
    print(f"== GGUF {outtype}: {gguf}", flush=True)
    subprocess.run([sys.executable, script, out_hf, "--outtype", outtype, "--outfile", gguf], check=True, env=env)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", required=True, help="file stem, e.g. biodes-intent-1.5b-r2")
    ap.add_argument("--llama", required=True, help="llama.cpp source folder")
    ap.add_argument("--instructions", default=None, help="instructions version the model was trained with (r1, r2: v2; r3: v3; default: current)")
    a = ap.parse_args()

    if os.path.exists(a.out):
        sys.exit(f"!! {a.out} exists; outputs are never overwritten. Pick a new --out.")
    os.makedirs(a.out)
    out_hf = os.path.join(a.out, "hf")
    merge(a.base, a.adapter, out_hf)

    files = []
    q8 = os.path.join(a.out, f"{a.name}-q8_0.gguf")
    convert(a.llama, out_hf, q8, "q8_0")
    files.append(q8)
    quant = os.path.join(a.llama, "build", "bin", "llama-quantize")
    if os.path.exists(quant):
        f16 = os.path.join(a.out, f"{a.name}-f16.gguf")
        convert(a.llama, out_hf, f16, "f16")
        q4 = os.path.join(a.out, f"{a.name}-q4_k_m.gguf")
        subprocess.run([quant, f16, q4, "Q4_K_M"], check=True)
        os.remove(f16)
        files.append(q4)
    else:
        print(f"(no {quant}: Q8_0 only; that is fine)", flush=True)

    schema = json.load(open(os.path.join(HERE, "intent_schema.json")))
    train_info = {}
    p = os.path.join(a.adapter, "biodes_train.json")
    if os.path.exists(p):
        train_info = json.load(open(p))
    prompt = {
        "model": a.name,
        "base": a.base,
        "instructions_version": a.instructions or common.INSTRUCTIONS_VERSION,
        "schema_version": schema.get("version"),
        "system": common.INSTRUCTIONS_BY_VERSION[a.instructions or common.INSTRUCTIONS_VERSION],
        "schema": schema,
        "decoding": {"temperature": 0.0, "max_tokens": 900},
        "usage": "messages = [{role: system, content: system}, {role: user, content: <question>}]; "
                 "response constrained to `schema`; no examples (shots) in the prompt.",
        "packed": time.strftime("%Y-%m-%d %H:%M:%S"),
        "train": train_info,
    }
    json.dump(prompt, open(os.path.join(a.out, "prompt.json"), "w"), indent=1)

    sums = {os.path.basename(f): sha256(f) for f in files}
    json.dump(sums, open(os.path.join(a.out, "sha256.json"), "w"), indent=1)
    sizes = "\n".join(f"| `{os.path.basename(f)}` | {os.path.getsize(f) / 1e9:.2f} GB |" for f in files)

    card = f"""---
license: apache-2.0
base_model: {a.base}
language: [en]
tags: [biology, experimental-design, gguf, llama.cpp]
---
# {a.name}

Reads a researcher's description of an experiment and returns what the question asks for, as JSON:
the analysis goal (treatment effect, interaction, time course, survival, association, QTL mapping, ...),
the factors in the goal and their roles, the response, and what is missing.
It is the intent reader of [Biodes](https://github.com/nirwan1265/BioDesignGPT), part of the
Biodes / Simitall / Bioana suite ([BioCore](https://github.com/nirwan1265/BioCore)).

- Base: `{a.base}` (Apache 2.0) with a LoRA adapter trained on questions from published methods sections
  and generated minimal pairs, labelled by a larger teacher model and checked by rules.
- Prompt: `prompt.json` holds the exact system instructions ({a.instructions or common.INSTRUCTIONS_VERSION}), the JSON schema
  and the decoding settings. Send the question as the user message; constrain the answer to the schema.
- Scores and the training data: `intent/README.md` in the Biodes repository.

| file | size |
|---|---|
{sizes}

Run on a CPU with llama.cpp:

```
llama-server -m {os.path.basename(q8)} -c 4096 --port 8080
```

then POST to `/v1/chat/completions` with the system message from `prompt.json`, the question as the user
message, `temperature: 0`, and `response_format: {{"type": "json_schema", "json_schema": {{"schema": <schema>}}}}`.

A planning aid, not a statistician: Biodes checks every answer against the design and falls back to its rules.
"""
    open(os.path.join(a.out, "README.md"), "w").write(card)
    print(json.dumps(sums, indent=1))
    print(f"== DONE: {a.out}", flush=True)


if __name__ == "__main__":
    main()
