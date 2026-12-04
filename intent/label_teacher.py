#!/usr/bin/env python3
"""Label paper questions with the teacher model (Qwen2.5-32B on the cluster), twice, and check every label.

Pass A uses the worked examples in order; pass B uses them in reverse order. A question whose two passes
disagree, or whose label fails intent/common.check(), goes to the review queue (intent/review_queue.py).

    python intent/label_teacher.py --splits train dev dev2 --out intent/labels
    python intent/label_teacher.py --backend shots --splits dev --out /tmp/x     # no GPU: pipeline test only

Output: one file per split, intent/labels/teacher_<instructions version>_<split>_<run>.jsonl (run = SLURM job id
or local time; files are never overwritten), rows {id, split, prompt, a, b, a_raw, b_raw, a_problems, b_problems, agree}.
"""
import argparse, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

SPLITS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "training", "paper_questions", "splits")


def schema_params(max_tokens):
    """SamplingParams that force the schema when this vLLM version supports it, else plain greedy."""
    from vllm import SamplingParams
    try:   # vLLM >= 0.10
        from vllm.sampling_params import StructuredOutputsParams
        return SamplingParams(temperature=0.0, max_tokens=max_tokens, structured_outputs=StructuredOutputsParams(json=common.SCHEMA)), "structured_outputs"
    except Exception:
        pass
    try:   # vLLM 0.6 - 0.9
        from vllm.sampling_params import GuidedDecodingParams
        return SamplingParams(temperature=0.0, max_tokens=max_tokens, guided_decoding=GuidedDecodingParams(json=common.SCHEMA)), "guided_decoding"
    except Exception:
        return SamplingParams(temperature=0.0, max_tokens=max_tokens), "none"


class VLLM:
    def __init__(self, model, adapter=None, tp=1, max_len=8192, constrain=True):
        os.environ.setdefault("VLLM_ATTENTION_BACKEND", "FLASH_ATTN")
        os.environ.setdefault("VLLM_USE_FLASHINFER_SAMPLER", "0")
        from vllm import LLM
        kw = {"enable_lora": True, "max_lora_rank": 64} if adapter else {}
        self.llm = LLM(model=model, dtype="bfloat16", max_model_len=max_len, tensor_parallel_size=tp, gpu_memory_utilization=0.90, **kw)
        self.tok = self.llm.get_tokenizer()
        if constrain:
            self.params, how = schema_params(900)   # v5 labels carry a population block
        else:
            from vllm import SamplingParams
            self.params, how = SamplingParams(temperature=0.0, max_tokens=900), "none"
        print(f"schema-constrained decoding: {how}", flush=True)
        self.lora = None
        if adapter:
            from vllm.lora.request import LoRARequest
            self.lora = LoRARequest("intent", 1, os.path.abspath(adapter))

    def generate(self, msg_lists):
        prompts = [self.tok.apply_chat_template(m, tokenize=False, add_generation_prompt=True) for m in msg_lists]
        outs = self.llm.generate(prompts, self.params, lora_request=self.lora)
        return [o.outputs[0].text for o in outs]


class ShotsBackend:
    """No model: answers a worked example's label when the question is one, else none_stated. Tests the pipeline."""
    def __init__(self):
        self.known = {s["prompt"]: s["label"] for s in common.SHOTS}

    def generate(self, msg_lists):
        out = []
        for m in msg_lists:
            q = m[-1]["content"]
            out.append(json.dumps(self.known.get(q, {"request": ["design"], "analysis_goal": "none_stated", "evidence_status": "not_stated",
                                                     "goal_terms": [], "response": None, "requested_comparison": None, "missing": []})))
        return out


def with_reversed_shots(question):
    msgs = common.messages(question, shots=True)
    sysm, body, last = msgs[0], msgs[1:-1], msgs[-1]
    pairs = [body[i:i + 2] for i in range(0, len(body), 2)][::-1]
    return [sysm] + [x for p in pairs for x in p] + [last]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.environ.get("TEACHER", "Qwen/Qwen2.5-32B-Instruct"))
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--backend", default="vllm", choices=["vllm", "shots"])
    ap.add_argument("--splits", nargs="*", default=["train", "dev", "dev2"])
    ap.add_argument("--files", nargs="*", default=[], help="other jsonl files with id + prompt")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tp", type=int, default=1)
    ap.add_argument("--no-constrain", action="store_true", help="plain decoding (no schema enforcement)")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--tag", default=None, help="run tag in the file names (default: SLURM job id or local time)")
    a = ap.parse_args()
    tag = a.tag or common.run_tag()
    os.makedirs(a.out, exist_ok=True)
    forbidden = {"test", "test_draw4", "test_draw5", "test_heldout", "test_newkinds"}
    if forbidden & set(a.splits):
        sys.exit("test splits are never labelled by the teacher; they get human labels for final scoring only")
    jobs = [(s, os.path.join(SPLITS, f"{s}.jsonl")) for s in a.splits] + [(os.path.splitext(os.path.basename(f))[0], f) for f in a.files]
    be = ShotsBackend() if a.backend == "shots" else VLLM(a.model, a.adapter, a.tp, constrain=not a.no_constrain)
    for name, path in jobs:
        rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
        if a.limit:
            rows = rows[:a.limit]
        qs = [r["prompt"] for r in rows]
        ra = be.generate([common.messages(q) for q in qs])
        rb = be.generate([with_reversed_shots(q) for q in qs])
        out = os.path.join(a.out, f"teacher_{common.INSTRUCTIONS_VERSION}_{name}_{tag}.jsonl")
        n_ok = n_agree = 0
        with common.new_file(out) as f:
            for r, q, xa, xb in zip(rows, qs, ra, rb):
                la, lb = common.parse(xa), common.parse(xb)
                pa, pb = common.check(la, q), common.check(lb, q)
                agree = common.same(la, lb)
                n_ok += not pa
                n_agree += agree
                f.write(json.dumps({"id": r.get("id"), "split": name, "prompt": q, "a": la, "b": lb, "a_raw": xa if la is None else None,
                                    "b_raw": xb if lb is None else None, "a_problems": pa, "b_problems": pb, "agree": agree},
                                   ensure_ascii=False) + "\n")
        print(f"{name}: {len(rows)} questions, pass A valid {n_ok}, A = B {n_agree} -> {out}", flush=True)


if __name__ == "__main__":
    main()
