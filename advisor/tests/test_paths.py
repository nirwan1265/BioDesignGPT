"""Offline tests for study paths: card checks, the fake card job, and the path-based answer with the fake backend."""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
import paths  # noqa: E402
from test_advisor import TEXTS  # noqa: E402


class P(unittest.TestCase):
    def test_verify_drops_unquoted_steps_and_marks_outcome(self):
        src = "Title: t\n\nAbstract: Yield increased by 12% under low nitrogen.\n\nMethods: " + TEXTS["PMC1"]
        card = {"objective": "test_treatment", "approach": "treatment_trial", "topic": "nitrogen", "setting": "field",
                "start": {"what": "B73 and Mo17", "quote": "Maize inbred lines B73 and Mo17"},
                "steps": [{"step": "split plot", "quote": "split-plot design with nitrogen on main plots"},
                          {"step": "invented", "quote": "a lattice with nine replicates was used"}],
                "outcome": {"measure": "yield", "direction": "increased", "what": "+12%", "quote": "Yield increased by 12% under low nitrogen"}}
        v = paths.verify(card, src)
        self.assertEqual(len(v["steps"]), 1)
        self.assertEqual(len(v["checks"]), 1)
        self.assertTrue(v["start"]["verified"] and v["outcome"]["verified"])

    def test_techniques_checked_and_linked(self):
        src = "Methods: " + TEXTS["PMC1"]
        t = {"layout": {"kind": "split_plot", "name": "split-plot", "replication": "", "allocation_unit": "plot", "measured_unit": "leaf",
                        "quote": "split-plot design with nitrogen on main plots"},
             "population": {"kind": "ril", "name": "RILs", "size": "200", "quote": "two hundred recombinant inbred lines"},
             "assays": [{"kind": "rnaseq", "name": "RNA-seq", "quote": "invented words not in the text"}],
             "analyses": [{"kind": "treatment_effect", "name": "ANOVA", "software": "", "quote": "Maize inbred lines B73"}]}
        checks = []
        v = paths.verify_techniques(t, src, checks)
        self.assertEqual(v["layout"]["links"], {"studyforge": "split", "simitall": "outcome_continuous", "bioana": "outcome"})
        self.assertFalse(v["population"]["verified"])
        self.assertEqual(v["population"]["links"], {})            # unverified: no links
        self.assertEqual(v["assays"], [])                          # quote not in the paper: dropped
        self.assertEqual(v["analyses"][0]["links"]["simitall"], "treatment_effect")
        self.assertEqual(len(checks), 1)

    def test_technique_table_is_complete(self):
        self.assertEqual(set(paths.TECH), {"layout", "population", "assay", "analysis"})
        for f in ("layout", "assay", "analysis"):
            self.assertIn("other", paths.VALUES[f])
        self.assertIn("not_stated", paths.VALUES["layout"])
        self.assertIn("not_applicable", paths.VALUES["population"])

    def test_pipeline_with_fake_backend(self):
        d = tempfile.mkdtemp()
        import gzip
        man, cand = os.path.join(d, "m.jsonl"), os.path.join(d, "c.jsonl.gz")
        with open(man, "w") as m, gzip.open(cand, "wt") as c:
            for pid, text in TEXTS.items():
                p = os.path.join(d, pid + ".txt"); open(p, "w").write(text)
                m.write(json.dumps({"pmcid": pid, "path": p, "title": f"title {pid}", "year": "2020"}) + "\n")
                c.write(json.dumps({"pmcid": pid, "title": f"maize title {pid}", "organism": "maize", "comparison": ""}) + "\n")
        ix = os.path.join(d, "ix")
        subprocess.run([sys.executable, os.path.join(ROOT, "retrieve.py"), "build", "--manifest", man, "--candidates", cand, "--out", ix], check=True, capture_output=True)
        ab = os.path.join(d, "ab.jsonl")
        with open(ab, "w") as f:
            for pid in ("PMC1", "PMC3"):
                f.write(json.dumps({"pmcid": pid, "pmid": "", "title": "", "abstract": "Yield increased."}) + "\n")
        cards = os.path.join(d, "cards.jsonl")
        r = subprocess.run([sys.executable, os.path.join(ROOT, "paths.py"), "--index", ix, "--abstracts", ab, "--out", cards, "--backend", "fake"],
                           capture_output=True, text=True, check=True)
        s = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual((s["cards"], s["steps_kept"]), (2, 0))
        c1 = json.loads(open(cards).readline())
        self.assertEqual([g["name"] for g in c1["genes"]], ["B73"])        # ZmFAKE1 is not in the paper: dropped
        self.assertTrue(c1["organism"]["verified"])
        self.assertEqual([a["kind"] for a in c1["techniques"]["assays"]], ["rnaseq"])   # qPCR quote invented: dropped
        self.assertEqual(c1["techniques"]["layout"]["links"].get("studyforge"), "rcbd")
        # a timed-out shard: keep the first card, resume adds only the missing one
        part = os.path.join(d, "part.jsonl"); open(part, "w").write(open(cards).readline())
        run = [sys.executable, os.path.join(ROOT, "paths.py"), "--index", ix, "--abstracts", ab, "--out", part, "--backend", "fake", "--chunk", "1"]
        self.assertNotEqual(subprocess.run(run, capture_output=True, text=True).returncode, 0)   # no --resume: refused
        r = subprocess.run(run + ["--resume"], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1])["papers"], 1)
        self.assertEqual(sorted(json.loads(l)["pmcid"] for l in open(part)), ["PMC1", "PMC3"])
        # a failed card is tried again on resume; --pmcids cards only the listed papers
        bad = os.path.join(d, "bad.jsonl"); open(bad, "w").write(json.dumps({"pmcid": "PMC1", "error": "the card is not valid JSON"}) + "\n")
        r = subprocess.run(run[:7] + [bad, "--backend", "fake", "--resume"], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1])["papers"], 2)
        ids = os.path.join(d, "ids.txt"); open(ids, "w").write("PMC3\n")
        only = os.path.join(d, "only.jsonl")
        subprocess.run(run[:7] + [only, "--backend", "fake", "--pmcids", ids], capture_output=True, text=True, check=True)
        self.assertEqual([json.loads(l)["pmcid"] for l in open(only)], ["PMC3"])
        q = os.path.join(d, "q.txt"); open(q, "w").write("how much nitrogen for maize yield\n")
        r = subprocess.run([sys.executable, os.path.join(ROOT, "advise.py"), "--paths", cards, "--index", ix, "--questions", q,
                            "--out-root", d, "--job-id", "t", "--backend", "fake"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        out = os.path.join(d, "paths_q_t")
        rep = open(os.path.join(out, "report.md")).read()
        self.assertIn("2 studies", rep)                         # the two agreeing cards are grouped (approach, direction)
        self.assertIn("add a drought factor *(BioCore's suggestion)*", rep)   # step the judge did not find in its path
        self.assertIn("grow B73 at two N rates *(S1", rep)
        self.assertIn("**Route A: treatment trial**", rep)              # one plan per approach
        self.assertNotIn("Experimental design", rep)                    # a step with no concrete value is dropped
        self.assertIn("### Numbers the studies report", rep)
        self.assertNotIn("999 kg", rep)                                 # a value whose quote is not in the path is dropped
        s = json.load(open(os.path.join(out, "summary.json")))
        self.assertEqual((s["plan_steps_dropped_no_value"], s["values_reported"]), (1, 1))
        # the slim pack for the advisor Space answers the same as the full index
        pack = os.path.join(d, "pack")
        subprocess.run([sys.executable, os.path.join(ROOT, "export_cards.py"), "--paths", cards, "--index", ix, "--out", pack],
                       check=True, capture_output=True)
        import advise, gzip as gz
        slim = [json.loads(l) for l in gz.open(os.path.join(pack, "cards.jsonl.gz"), "rt")]
        self.assertNotIn("checks", slim[0])
        self.assertTrue(os.path.exists(os.path.join(pack, "code", "advise.py")))
        qs = [l.strip() for l in open(q) if l.strip()]
        full = advise.answer_all(qs, [json.loads(l) for l in open(cards)], advise.retrieve.Index(ix), advise.Fake())
        small = advise.answer_all(qs, slim, advise.IdfTable(os.path.join(pack, "idf.json")), advise.Fake())
        self.assertEqual([[k["card"]["pmcid"] for k in r["kept"]] for r in full], [[k["card"]["pmcid"] for k in r["kept"]] for r in small])
        self.assertIn("Route A", advise.report_text(small, {"version": "v", "cards": 2, "job": "t"}))
        # several questions in one run (a reused name once broke the second question)
        two = advise.answer_all(qs * 2, slim, advise.IdfTable(os.path.join(pack, "idf.json")), advise.Fake())
        self.assertEqual(len(two), 2)
        # widening: with fewer than n_widen studies kept, the topic's rules.tsv terms are searched
        advise._TOPIC_TERMS = [({"nitrogen"}, ["nitrate supply"])]
        w = advise.answer_all(qs, slim, advise.IdfTable(os.path.join(pack, "idf.json")), advise.Fake(), n_widen=99)
        self.assertEqual(w[0].get("widened"), ["nitrate supply"])
        self.assertIn("search was widened to: nitrate supply", advise.report_text(w, {"version": "v", "cards": 2, "job": "t"}))
        advise._TOPIC_TERMS = None
        # design draft per route: checked card fields; model factors only when quoted from a cited card
        d = small[0]["routes"][0]["draft"]
        self.assertEqual((d["fields"].get("design.chosen"), d["fields"].get("design.reps"), d["fields"].get("experimental_unit"),
                          d["fields"].get("measurement_unit")), ("rcbd", 3, "plot", "plant"))
        self.assertEqual(d["factors"], [])                               # levels 0/150 are not in the quote; S9 not cited
        self.assertIn("Design draft for Biodes", advise.report_text(small, {"version": "v", "cards": 2, "job": "t"}))


class Draft(unittest.TestCase):
    def test_factor_levels_checked_against_quote(self):
        import advise
        card = {"title": "t", "topic": "", "start": {}, "outcome": {},
                "steps": [{"step": "N rates", "quote": "nitrogen was applied at 0, 150 and 225 kg ha-1 to tolerant and sensitive lines"}]}
        f = advise.check_factors([{"name": "N rate", "levels": ["0", "150", "225", "300"], "from": "S1",
                                   "quote": "nitrogen was applied at 0, 150 and 225 kg ha-1"},
                                  {"name": "line", "levels": ["tolerant line", "sensitive line"], "from": "S1",
                                   "quote": "to tolerant and sensitive lines"},
                                  {"name": "x", "levels": ["1", "2"], "from": "S1", "quote": "not in the card"}], {"S1": card})
        self.assertEqual([(x["name"], x["levels"]) for x in f], [("N rate", ["0", "150", "225"]), ("line", ["tolerant line", "sensitive line"])])
        self.assertEqual((advise.first_number("three replicates"), advise.first_number("4 blocks"), advise.first_number("")), (3, 4, None))


if __name__ == "__main__":
    unittest.main()
