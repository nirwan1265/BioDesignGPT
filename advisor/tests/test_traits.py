"""traits.py on a small invented ontology: the rules (own prefix, filler words by count, head word, headings by
coverage) must work from the file alone."""
import os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import traits  # noqa: E402

OBO = """format-version: 1.2

[Term]
id: XO:0
name: thing trait

[Term]
id: XO:1
name: harvest trait
is_a: XO:0

[Term]
id: XO:2
name: berry harvest trait
is_a: XO:1

[Term]
id: XO:3
name: twig harvest trait
synonym: "stick harvest" EXACT []
is_a: XO:1

[Term]
id: XO:4
name: twig length trait
is_a: XO:0

[Term]
id: XO:5
name: berry colour trait
is_a: XO:0

[Term]
id: XO:6
name: zinc level trait
is_a: XO:0

[Term]
id: XO:7
name: old thing
is_obsolete: true

[Term]
id: OTHER:1
name: berry harvest
"""


class TestTraits(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp(); self.f = os.path.join(d, "x.obo"); open(self.f, "w").write(OBO)
        # max_cover 0.5: XO:0 covers every term, so it is never a heading; XO:1 covers 2 of 7
        self.tr = traits.Traits([self.f], filler_share=0.5, max_cover=0.5)

    def test_own_prefix_and_obsolete(self):
        self.assertTrue(all(t.startswith("XO:") for t in self.tr.T))
        self.assertNotIn("XO:7", self.tr.T)

    def test_head_word_and_synonym(self):
        m = lambda s: self.tr.name(self.tr.match(s)) if self.tr.match(s) else None
        self.assertEqual(m("fresh berry harvest"), "berry harvest trait")
        self.assertEqual(m("stick harvest"), "twig harvest trait")       # EXACT synonym
        self.assertEqual(m("leaf harvest"), "harvest trait")            # broader term, same head word
        self.assertEqual(m("twig length"), "twig length trait")
        self.assertIsNone(m("zinc use efficiency"))                    # head word 'efficiency' in no label

    def test_group_under_heading(self):
        out, other = self.tr.group([("S1", "berry harvest and twig harvest"), ("S2", "berry harvest"),
                                    ("S3", "twig length"), ("S4", "net benefit")])
        self.assertEqual(out[0][0], "harvest trait")
        self.assertEqual(out[0][1], 2)
        self.assertEqual(other, {"S4": ["net benefit"]})
        line = traits.summary(self.tr, [("S1", "berry harvest"), ("S2", "twig harvest")])
        self.assertTrue(line.startswith("harvest trait (2): "))

    def test_without_ontology(self):
        self.assertEqual(traits.summary(None, [("S1", "a"), ("S2", "a"), ("S3", "b")]), "a; b")


if __name__ == "__main__":
    unittest.main()


class TestTopicShown(unittest.TestCase):
    def test_topic_must_show_outside_methods_steps(self):
        import advise
        card = {"title": "Accessible chromatin in teosinte", "topic": "chromatin accessibility", "start": {"what": "seedlings", "quote": "seedlings"},
                "steps": [{"step": "tissue frozen", "quote": "frozen in liquid nitrogen"}],
                "outcome": {"measure": "ACRs", "what": "more ACRs", "quote": "more ACRs"}}
        self.assertFalse(advise.found_in("liquid nitrogen", advise.core_text(card)))    # only in a step: not the topic
        self.assertTrue(advise.found_in("liquid  Nitrogen", advise.all_text(card)))     # but a value may quote a step
        self.assertFalse(advise.found_in("", advise.core_text(card)))
