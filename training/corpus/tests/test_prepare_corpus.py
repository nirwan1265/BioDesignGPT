import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "prepare_corpus.py")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class PrepareCorpusTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        r = os.path.join(self.tmp, "harvest")
        long = "Plants were grown in pots. " * 60
        # PMC1 in two topics (duplicate), PMC2 held out by pmcid, PMC3 held out by doi, PMC4 short, PMC5 used in train
        write(f"{r}/mouse/papers.tsv", "pmcid\tpmid\tdoi\tyear\ttitle\tjournal\n"
              "PMC1\t1\t10.1/a\t2024\tT1\tJ\nPMC2\t2\t10.1/b\t2024\tT2\tJ\nPMC3\t3\thttps://doi.org/10.1/C\t2024\tT3\tJ\n")
        write(f"{r}/mouse/methods_text/PMC1.txt", long)
        write(f"{r}/mouse/methods_text/PMC2.txt", long + "x")
        write(f"{r}/mouse/methods_text/PMC3.txt", long + "y")
        write(f"{r}/dose_response/papers.tsv", "pmcid\tpmid\tdoi\tyear\ttitle\tjournal\nPMC1\t1\t10.1/a\t2024\tT1\tJ\n"
              "PMC4\t4\t10.1/d\t2023\tT4\tJ\nPMC5\t5\t10.1/e\t2022\tT5\tJ\n")
        write(f"{r}/dose_response/methods_text/PMC1.txt", long + " longer copy")
        write(f"{r}/dose_response/methods_text/PMC4.txt", "too short")
        write(f"{r}/dose_response/methods_text/PMC5.txt", long + "z")
        write(f"{r}/_logs/x.log", "ignored")
        s = os.path.join(self.tmp, "splits")
        write(f"{s}/dev.jsonl", json.dumps({"id": "pq_1", "pmcid": "PMC2", "doi": "10.1/zz"}) + "\n")
        write(f"{s}/test.jsonl", json.dumps({"id": "pq_2", "pmcid": "PMC999", "doi": "10.1/c"}) + "\n")
        write(f"{s}/train.jsonl", json.dumps({"id": "pq_3", "pmcid": "PMC5", "doi": "10.1/e"}) + "\n")
        self.root, self.splits = r, s

    def run_script(self, out, *extra):
        return subprocess.run([sys.executable, SCRIPT, "--root", self.root, "--splits", self.splits, "--out", out, *extra],
                              capture_output=True, text=True)

    def test_dedup_exclusion_and_flags(self):
        out = os.path.join(self.tmp, "out1")
        p = self.run_script(out)
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = {json.loads(l)["pmcid"]: json.loads(l) for l in open(os.path.join(out, "manifest.jsonl"))}
        self.assertEqual(sorted(rows), ["PMC1", "PMC4", "PMC5"])
        self.assertEqual(rows["PMC1"]["topics"], ["dose_response", "mouse"])
        self.assertTrue(rows["PMC1"]["path"].endswith("dose_response/methods_text/PMC1.txt"))  # longest copy
        self.assertIn("short_text", rows["PMC4"]["flags"])
        self.assertIn("already_used_for_training_questions", rows["PMC5"]["flags"])
        excluded = open(os.path.join(out, "excluded.tsv")).read()
        self.assertIn("PMC2\theld_out_pmcid", excluded)
        self.assertIn("PMC3\theld_out_doi", excluded)          # doi matched after normalising case and URL prefix
        rep = json.load(open(os.path.join(out, "report.json")))
        self.assertEqual(rep["unique_papers"], 5)
        self.assertEqual(rep["excluded_held_out"], 2)
        self.assertEqual(rep["kept_in_more_than_one_topic"], 1)

    def test_extra_exclude_file_and_no_overwrite(self):
        ex = os.path.join(self.tmp, "private_ids.txt")
        write(ex, "# private test papers\nPMC4\n")
        out = os.path.join(self.tmp, "out2")
        p = self.run_script(out, "--exclude-ids", ex)
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = [json.loads(l)["pmcid"] for l in open(os.path.join(out, "manifest.jsonl"))]
        self.assertNotIn("PMC4", rows)
        again = self.run_script(out)
        self.assertNotEqual(again.returncode, 0)
        self.assertIn("refusing to overwrite", again.stderr + again.stdout)


if __name__ == "__main__":
    unittest.main()
