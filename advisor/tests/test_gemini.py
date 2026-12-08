"""gemini.py without the internet: batching, the array answer, short batches, schema refusal, rate limits."""
import json, os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import gemini  # noqa: E402

SC = {"type": "object", "additionalProperties": False, "required": ["n"], "properties": {"n": {"type": "string", "pattern": "[0-9]+"}}}


def reply(obj):
    return 200, json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(obj)}]}}],
                            "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5}})


class T(unittest.TestCase):
    def test_batches_and_order(self):
        seen = []
        def post(body):
            seen.append(body)
            user = body["contents"][0]["parts"][0]["text"]
            items = [x.split("\n", 1)[1] for x in user.split("=== Item ")[1:]] or [user]
            ans = [{"n": it.split()[-1]} for it in items]
            return reply({"answers": ans} if len(items) > 1 or "Item" in user else ans[0])
        g = gemini.Gemini(rpm=6000, transport=post); g.params[id(SC)] = 1000      # 3 per request
        out = g.run([("sys", f"question {i}", SC) for i in range(10)] + [("other", "solo 99", SC)])
        self.assertEqual([json.loads(o)["n"] for o in out], [str(i) for i in range(10)] + ["99"])
        self.assertEqual(len(seen), 5)                                  # 3+3+3+1 items, then the other instruction alone
        self.assertEqual(seen[0]["generationConfig"]["responseJsonSchema"]["properties"]["answers"]["maxItems"], 3)

    def test_short_batch_falls_back_to_single(self):
        def post(body):
            user = body["contents"][0]["parts"][0]["text"]
            if "=== Item" in user:
                return reply({"answers": [{"n": "x"}]})                # one answer for several items
            return reply({"n": user.split()[-1]})
        g = gemini.Gemini(rpm=6000, transport=post)
        out = g.run([("s", "a 1", SC), ("s", "a 2", SC)])
        self.assertEqual([json.loads(o)["n"] for o in out], ["1", "2"])

    def test_schema_refused_then_rate_limited(self):
        calls = []
        def post(body):
            calls.append(body)
            if len(calls) == 1:
                return 400, '{"error": {"message": "Invalid JSON schema: pattern"}}'
            if len(calls) == 2:
                return 429, '{"error": {"details": [{"retryDelay": "0s"}]}}'
            return reply({"n": "5"})
        g = gemini.Gemini(rpm=6000, transport=post)
        self.assertEqual(json.loads(g.run([("s", "q", SC)])[0])["n"], "5")
        self.assertNotIn("pattern", json.dumps(calls[-1]["generationConfig"]["responseJsonSchema"]))
        self.assertEqual(g.usage()["requests"], 3)


class Cache(unittest.TestCase):
    def test_second_run_from_cache(self):
        import tempfile
        d = tempfile.mkdtemp(); n = []
        def post(body):
            n.append(1); return reply({"n": body["contents"][0]["parts"][0]["text"].split()[-1]})
        jobs = [("s", "a 1", SC)]
        a = gemini.Gemini(rpm=6000, transport=post, cache=d).run(jobs)
        g = gemini.Gemini(rpm=6000, transport=post, cache=d)
        self.assertEqual(g.run(jobs), a)
        self.assertEqual((len(n), g.usage()["from_cache"], g.usage()["requests"]), (1, 1, 0))


class Quota(unittest.TestCase):
    def test_daily_quota_stops_at_once(self):
        g = gemini.Gemini(rpm=6000, transport=lambda body: (429, '{"error": {"details": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}}'))
        with self.assertRaises(SystemExit) as e:
            g.run([("s", "q", SC)])
        self.assertIn("daily quota", str(e.exception))
        self.assertEqual(g.usage()["requests"], 1)


if __name__ == "__main__":
    unittest.main()
