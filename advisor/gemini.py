"""Gemini as the advisor's model (the small, shareable version; the full one is Qwen2.5-72B on a GPU).

Same interface as answer.Teacher: run([(system, user, schema)]) -> [json text]. Jobs that share an instruction and
a schema (all the study judgements of one question, all the step checks) go to Gemini together, several per
request, as one array answer; so a question takes a handful of requests instead of a hundred, which fits the
free tier's request limits. Everything the advisor checks in code (quotes found in the cards, cited studies among
the candidates, steps with values) is checked the same way whichever model answered.

Every answer is saved in a cache folder (BIODES_GEMINI_CACHE, or the caller's), keyed by model, instruction,
text and schema, so a run stopped by Google's limits or overload continues where it stopped when started again.

Key: GEMINI_API_KEY (never written anywhere by this code). Model: BIODES_GEMINI_MODEL (default
gemini-flash-latest). Requests per minute: BIODES_GEMINI_RPM (default 8). The schema is sent as
responseJsonSchema; if refused (HTTP 400) it is sent simplified (no patterns, lengths or additionalProperties),
then not at all (JSON only, schema in the instructions).
"""
import hashlib, json, os, re, sys, time, urllib.error, urllib.request

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
OUT_BUDGET = 3000          # output tokens one request may plan for, from the callers' per-answer budgets
MAX_ITEMS = 10             # small requests: an overloaded model drops long ones first


def simplify(schema):
    """The schema without keywords Gemini's JSON-schema subset may refuse."""
    if isinstance(schema, dict):
        return {k: simplify(v) for k, v in schema.items()
                if k not in ("pattern", "additionalProperties", "maxLength", "minLength")}
    if isinstance(schema, list):
        return [simplify(x) for x in schema]
    return schema


class Gemini:
    def __init__(self, model=None, rpm=None, transport=None, cache=None, key=None):
        self.key = key or os.environ.get("GEMINI_API_KEY", "")
        if not self.key and transport is None:
            raise SystemExit("no Gemini key (GEMINI_API_KEY or key=)")
        self.model = model or os.environ.get("BIODES_GEMINI_MODEL", "gemini-flash-latest")
        self.gap = 60.0 / float(rpm or os.environ.get("BIODES_GEMINI_RPM", "8"))
        self.params, self.last = {}, 0.0
        self.post = transport or self._post
        self.requests = self.tokens_in = self.tokens_out = 0
        self.schema_mode = 0       # 0 full schema, 1 simplified, 2 none; kept once a level is refused
        self.cache = cache or os.environ.get("BIODES_GEMINI_CACHE", "")
        self.cached = 0
        if self.cache:
            os.makedirs(self.cache, exist_ok=True)

    # answer.Teacher compatibility: callers register an output budget per schema
    def _mk(self, schema, n, **_):
        return n

    def _post(self, body):
        req = urllib.request.Request(URL.format(model=self.model), data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "x-goog-api-key": self.key})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return 200, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(errors="replace")
        except Exception as e:      # network
            return 0, str(e)

    def _call(self, system, user, schema):
        f = None
        if self.cache:
            h = hashlib.sha256(json.dumps([self.model, system, user, schema], sort_keys=True).encode()).hexdigest()
            f = os.path.join(self.cache, h + ".json")
            if os.path.exists(f):
                self.cached += 1
                return json.load(open(f))["text"]
        text = self._ask(system, user, schema)
        if f and text:
            tmp = f + ".tmp"
            json.dump({"text": text}, open(tmp, "w")); os.replace(tmp, f)
        return text

    def _ask(self, system, user, schema):
        for attempt in range(8):
            wait = self.gap - (time.time() - self.last)
            if wait > 0:
                time.sleep(wait)
            cfg = {"responseMimeType": "application/json", "temperature": 0}
            if self.schema_mode < 2:
                cfg["responseJsonSchema"] = schema if self.schema_mode == 0 else simplify(schema)
            sys_text = system if self.schema_mode < 2 else system + "\n\nAnswer as JSON matching this schema:\n" + json.dumps(simplify(schema))
            body = {"systemInstruction": {"parts": [{"text": sys_text}]},
                    "contents": [{"role": "user", "parts": [{"text": user}]}], "generationConfig": cfg}
            self.last = time.time()
            code, text = self.post(body)
            self.requests += 1
            if code == 200:
                j = json.loads(text)
                u = j.get("usageMetadata", {})
                self.tokens_in += u.get("promptTokenCount", 0); self.tokens_out += u.get("candidatesTokenCount", 0)
                try:
                    return j["candidates"][0]["content"]["parts"][0]["text"]
                except (KeyError, IndexError):
                    return ""        # blocked or empty: the caller's fallback
            if code == 400 and self.schema_mode < 2 and "schema" in text.lower():
                self.schema_mode += 1
                msg = re.sub(r"\s+", " ", text)[:400]
                print(f"  Gemini refused the schema ({msg}); trying with schema level {self.schema_mode}", flush=True)
                continue
            if code == 429 and "PerDay" in text:     # the key's free daily quota is used up: waiting will not help
                raise SystemExit("Gemini's free daily quota for this key is used up (try again tomorrow, or use another key)")
            if code in (429, 500, 502, 503, 504, 0):
                m = re.search(r'"retryDelay":\s*"(\d+)', text)
                delay = int(m.group(1)) + 1 if m else min(120, 10 * 2 ** attempt)
                why = re.sub(r"\s+", " ", text)[:120] if code == 0 else ""
                print(f"  Gemini {code}{' (' + why + ')' if why else ''}; waiting {delay} s", flush=True)
                time.sleep(delay)
                continue
            raise SystemExit(f"Gemini request failed ({code}): {text[:300]}")
        raise SystemExit(f"Gemini kept refusing requests; {self.requests} done, answers so far are cached"
                         + (f" in {self.cache}; run the same command again later to continue" if self.cache else "; try later"))

    def run(self, jobs):
        out = [""] * len(jobs)
        groups = {}
        for i, (sy, us, sc) in enumerate(jobs):
            groups.setdefault((sy, id(sc)), []).append(i)
        for (sy, _), idx in groups.items():
            sc = jobs[idx[0]][2]
            per = max(1, min(MAX_ITEMS, OUT_BUDGET // max(1, self.params.get(id(sc), 250))))
            for b in range(0, len(idx), per):
                part = idx[b:b + per]
                if len(part) == 1:
                    out[part[0]] = self._call(sy, jobs[part[0]][1], sc)
                    continue
                many = {"type": "object", "required": ["answers"],
                        "properties": {"answers": {"type": "array", "minItems": len(part), "maxItems": len(part), "items": sc}}}
                system = (sy + f"\n\nThere are {len(part)} separate items below. Answer each one on its own, as if it "
                          "were the only one, and give the answers in order as the elements of 'answers'.")
                user = "\n\n".join(f"=== Item {k} ===\n{jobs[i][1]}" for k, i in enumerate(part, 1))
                try:
                    ans = json.loads(self._call(system, user, many)).get("answers") or []
                except (ValueError, AttributeError):
                    ans = []
                if len(ans) != len(part):        # a short or broken batch: these items one at a time
                    for i in part:
                        out[i] = self._call(sy, jobs[i][1], sc)
                    continue
                for i, x in zip(part, ans):
                    out[i] = json.dumps(x)
        return out

    def usage(self):
        return {"model": self.model, "requests": self.requests, "from_cache": self.cached,
                "tokens_in": self.tokens_in, "tokens_out": self.tokens_out}
