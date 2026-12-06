import json, os, subprocess, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import relabel, paths  # noqa: E402


class R(unittest.TestCase):
    def test_apply_and_files(self):
        card = {"pmcid": "PMC1", "title": "t", "checks": [], "techniques": {
            "assays": [{"kind": "genotyping", "name": "genome assembly", "quote": "q", "links": {"bioana": "genotypes"}}],
            "analyses": [{"kind": "association", "name": "GO enrichment", "quote": "q", "links": {}},
                         {"kind": "enrichment", "name": "KEGG", "quote": "q", "links": {}}]}}
        d = tempfile.mkdtemp(); f = os.path.join(d, "c.jsonl")
        open(f, "w").write(json.dumps(card) + "\n" + json.dumps({"pmcid": "PMC2", "error": "x"}) + "\n")
        r = subprocess.run([sys.executable, os.path.join(ROOT, "relabel.py"), "--cards", f, "--backend", "fake"],
                           capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1])["kinds_changed"], 2)   # KEGG already enrichment
        rows = [json.loads(l) for l in open(os.path.join(d, "c_relabeled.jsonl"))]
        self.assertEqual(len(rows), 2)                                                        # failed rows kept as they were
        t = rows[0]["techniques"]
        self.assertEqual(t["assays"][0]["kind"], "sequencing_assembly")
        self.assertEqual(t["assays"][0]["links"], paths.LINKS[("assay", "sequencing_assembly")])
        self.assertEqual(t["assays"][0]["name"], "genome assembly")                          # name and quote unchanged
        self.assertIn("association -> enrichment", " ".join(rows[0]["checks"]))
        self.assertNotEqual(subprocess.run([sys.executable, os.path.join(ROOT, "relabel.py"), "--cards", f, "--backend", "fake"],
                                           capture_output=True).returncode, 0)                   # never overwritten


if __name__ == "__main__":
    unittest.main()
