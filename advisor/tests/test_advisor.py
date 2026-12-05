"""Offline tests: a tiny made-up corpus, the index, retrieval, and the answer checks with the fake backend."""
import gzip, json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import answer, retrieve  # noqa: E402

TEXTS = {
    "PMC1": "Maize inbred lines B73 and Mo17 were grown in the field under low and high nitrogen. The experiment was a "
            "split-plot design with nitrogen on main plots and genotypes on subplots in four blocks. Grain yield was measured.",
    "PMC2": "Rice seedlings were grown in a growth chamber under salt stress. Root length was measured after two weeks.",
    "PMC3": "A maize nested association mapping population was evaluated under nitrogen deficiency in two locations. "
            "Plant height and leaf chlorophyll were scored on 5000 lines.",
    "PMC4": "Mice were fed a high fat diet for eight weeks. Body weight was recorded weekly.",
}


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        man, cand = os.path.join(cls.d, "manifest.jsonl"), os.path.join(cls.d, "cand.jsonl.gz")
        with open(man, "w") as m, gzip.open(cand, "wt") as c:
            for pid, text in TEXTS.items():
                p = os.path.join(cls.d, pid + ".txt"); open(p, "w").write(text)
                m.write(json.dumps({"pmcid": pid, "path": p, "title": f"title {pid}", "year": "2020"}) + "\n")
                c.write(json.dumps({"pmcid": pid, "title": f"title {pid}", "organism": "", "comparison": ""}) + "\n")
        cls.idx = os.path.join(cls.d, "index")
        subprocess.run([sys.executable, os.path.join(ROOT, "retrieve.py"), "build", "--manifest", man, "--candidates", cand,
                        "--out", cls.idx], check=True, capture_output=True)

    def test_retrieval_ranks_the_maize_nitrogen_papers_first(self):
        hits = retrieve.retrieve(retrieve.Index(self.idx), "maize under nitrogen", 3)
        self.assertEqual({h["paper"]["pmcid"] for h in hits[:2]}, {"PMC1", "PMC3"})
        self.assertNotIn("PMC4", [h["paper"]["pmcid"] for h in hits])

    def test_a_paper_must_use_the_specific_terms(self):
        ix = retrieve.Index(self.idx)
        # 'measured' is in three of four papers (low idf), 'chlorophyll' in one: only chlorophyll is required
        req = {t for t, j in ix.vocab.items() if j in set(ix.required("chlorophyll measured"))}
        self.assertEqual(req, {"chlorophyll"})
        self.assertEqual([h["paper"]["pmcid"] for h in retrieve.retrieve(ix, "chlorophyll measured", 3)], ["PMC3"])

    def test_must_phrases_and_stemming(self):
        ix = retrieve.Index(self.idx)
        hits = retrieve.retrieve(ix, "how do lines compare", 4, must=[("maize Zea mays", "any"), ("nitrogen", "top")])
        self.assertEqual({h["paper"]["pmcid"] for h in hits}, {"PMC1", "PMC3"})
        self.assertEqual(retrieve.stem("compared"), retrieve.stem("compare"))
        self.assertEqual(retrieve.stem("lines"), "line")

    def test_index_is_never_overwritten(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "retrieve.py"), "build", "--manifest", "x", "--candidates", "y",
                            "--out", self.idx], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)

    def test_checks(self):
        ps = {"P1": TEXTS["PMC1"]}
        ans = {"published": [{"kind": "material", "what": "B73 and Mo17", "quote": "Maize inbred lines B73 and Mo17", "passage": "P1"},
                             {"kind": "layout", "what": "invented", "quote": "a randomized lattice with 9 reps", "passage": "P1"},
                             {"kind": "layout", "what": "wrong id", "quote": "four blocks", "passage": "P7"}],
               "options": [{"design": "NAM under low N", "why": "maps NUE", "basis": "published", "passages": []},
                           {"design": "add line PHZ51 as a check", "why": "x", "basis": "suggestion", "passages": []}],
               "decide": ["how many N levels"]}
        c = answer.check(ans, ps, "maize nitrogen")
        self.assertEqual(len(c["published"]), 1)
        self.assertEqual(len(c["dropped"]), 2)
        self.assertEqual(c["options"][0]["basis"], "suggestion")
        self.assertIn("PHZ51", c["unfound_names"])
        self.assertNotIn("B73", c["unfound_names"])
        # the judge: an unsupported fact is dropped, an option whose cited study used it for something else is a suggestion
        c2 = answer.apply_judgements(answer.check(ans, ps, "maize nitrogen"), [{"supports": False, "on_question": True}],
                                     [])
        self.assertEqual(c2["published"], [])
        c3 = answer.check(dict(ans, options=[{"design": "split plot", "why": "x", "basis": "published", "passages": ["P1"]}]), ps, "q")
        c3 = answer.apply_judgements(c3, [{"supports": True}], [{"used_there": False, "fits_question": True}])
        self.assertEqual(c3["options"][0]["basis"], "suggestion")
        # a suggestion whose parts contradict it is dropped
        c5 = answer.check(dict(ans, options=[{"design": "N rates", "material": "", "treatments": "salt", "layout": "", "replication": "",
                                               "why": "x", "basis": "suggestion", "passages": []}]), ps, "q")
        c5 = answer.apply_judgements(c5, [], [], [{"fits_question": True, "parts_consistent": False}])
        self.assertEqual(c5["options"], [])
        self.assertEqual(len(c5["dropped_options"]), 1)

    def test_verified_quote(self):
        ps = {"P1": TEXTS["PMC1"]}
        t = "Seeds were surface sterilized with 10% H 2 O 2 solution for 30 min and germinated on filter paper in the dark."
        self.assertEqual(answer.verified_quote("sterilized with 10% H2O2 solution for 30 min", t), "sterilized with 10% H2O2 solution for 30 min")
        cut = answer.verified_quote("germinated on filter paper in the dark at 28 degrees C and then", t)
        self.assertIsNone(cut)   # the matching opening is under 85% of the quote
        cut = answer.verified_quote("Seeds were surface sterilized with 10% H 2 O 2 solution for 30 min and germinated用于", t)
        self.assertTrue(cut.endswith("…") and "用" not in cut)
        self.assertIsNone(answer.verified_quote("not stated", t))
        # a quote taken from the title shown with the passage is accepted
        c4 = answer.check({"published": [{"kind": "setting", "what": "t", "quote": "nitrogen trial in maize", "passage": "P1"}]}, ps, "q", {"P1": "A nitrogen trial in maize"})
        self.assertEqual(len(c4["published"]), 1)

    def test_titles_with_markup_and_passage_numbers(self):
        c = answer.check({"published": [{"kind": "setting", "what": "t", "quote": "in maize (Zea mays L.) lines", "passage": "P1"}],
                          "options": [{"design": "as in P1, use B73", "why": "x", "basis": "suggestion", "passages": []}]},
                         {"P1": TEXTS["PMC1"]}, "q", {"P1": "N in maize (<i>Zea mays</i> L.) lines"})
        self.assertEqual(len(c["published"]), 1)
        self.assertNotIn("P1", c["unfound_names"])
        self.assertEqual(answer.unnumber("as in P1 and P2", {"P1": "PMC1"}), "as in PMC1 and P2")

    def test_fake_run_writes_report(self):
        q = os.path.join(self.d, "q.txt"); open(q, "w").write("# comment\nmaize nitrogen field experiment\n")
        subprocess.run([sys.executable, os.path.join(ROOT, "answer.py"), "--index", self.idx, "--questions", q,
                        "--out-root", self.d, "--job-id", "t", "--backend", "fake"], check=True, capture_output=True)
        out = os.path.join(self.d, "advisor_q_t")
        s = json.load(open(os.path.join(out, "summary.json")))
        self.assertEqual((s["n_questions"], s["published_kept"], s["published_dropped_quote"], s["options_published"]), (1, 1, 1, 0))
        self.assertEqual(s["papers_direct"], s["papers_judged"])
        rep = open(os.path.join(out, "report.md")).read()
        self.assertIn("BioCore's suggestion", rep)
        self.assertIn("XZ123", rep)   # flagged in the checks


if __name__ == "__main__":
    unittest.main()
