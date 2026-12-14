"""Claim extraction from tables and prose."""

import unittest

import helpers
from paperrepro.extract.claims import extract_claims
from paperrepro.ingest.paper import load_paper


class TestLatexClaims(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.claims = extract_claims(load_paper(helpers.TEX_PAPER))

    def test_ids_are_unique(self):
        ids = [c.id for c in self.claims]
        self.assertEqual(len(ids), len(set(ids)))

    def test_table_rows_become_claims(self):
        values = {c.value for c in self.claims}
        self.assertIn("95.3", values)  # ours
        self.assertIn("94.1", values)  # baseline

    def test_roles_split_paper_and_reference(self):
        paper = [c for c in self.claims if c.role == "paper"]
        reference = [c for c in self.claims if c.role == "reference"]
        self.assertTrue(any(c.value == "95.3" for c in paper))
        self.assertTrue(any(c.value == "94.1" for c in reference))

    def test_dataset_from_caption(self):
        table_claims = [c for c in self.claims if c.row_label in ("Ours", "ResNet-18")]
        self.assertTrue(table_claims)
        for claim in table_claims:
            self.assertEqual(claim.dataset, "cifar10")

    def test_every_claim_has_paper_evidence(self):
        for claim in self.claims:
            self.assertTrue(claim.evidence, claim.id)
            self.assertEqual(claim.evidence[0].kind, "paper")


class TestMarkdownClaims(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.claims = extract_claims(load_paper(helpers.DEMO_PAPER))

    def test_table_claims(self):
        pairs = {(c.metric, c.value) for c in self.claims}
        self.assertIn(("accuracy", "72.3"), pairs)
        self.assertIn(("zero_shot_accuracy", "45.1"), pairs)

    def test_prose_claim_is_extracted(self):
        map_claims = [c for c in self.claims if c.metric == "map"]
        self.assertEqual(len(map_claims), 1)
        self.assertEqual(map_claims[0].value, "0.41")
        self.assertEqual(map_claims[0].dataset, "coco")

    def test_no_duplicates(self):
        keys = [(c.metric, c.value, c.dataset) for c in self.claims]
        self.assertEqual(len(keys), len(set(keys)))

    def test_baseline_rows_are_context_only(self):
        reference = [c for c in self.claims if c.role == "reference"]
        self.assertEqual(len(reference), 2)
        self.assertTrue(all(c.value in {"68.3", "43.3"} for c in reference))


class TestPdfClaims(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from paperrepro.ingest.paper import _parse_pdf_tables
        from paperrepro.models import PaperDoc

        flattened = """\
Table 1. Performance of TimeRCD against baselines.
Metric Model IOPS MGAB NAB 1st 2nd
Zero-Shot Models
Affiliation-F1
TimeRCD 86.98 74.54 93.81 07 04
DADA 89.37 67.66 86.56 03 03
F1-T
TimeRCD 45.39 9.05 50.49 11 03
VUS-PR
TimeRCD 42.98 3.09 44.65 10 03
"""
        tables, _ = _parse_pdf_tables(flattened)
        doc = PaperDoc(
            path="TimeRCD.pdf",
            format="pdf",
            title="TimeRCD",
            tables=tables,
            text="",
        )
        cls.claims = extract_claims(doc)

    def test_method_from_title_is_the_paper_row(self):
        paper = [c for c in self.claims if c.role == "paper"]
        self.assertTrue(paper)
        self.assertTrue(all(c.row_label == "TimeRCD" for c in paper))

    def test_all_metric_groups_are_kept(self):
        self.assertEqual(
            {c.metric for c in self.claims},
            {"affiliation_f1", "f1_t", "vus_pr"},
        )

    def test_values_keep_their_dataset(self):
        pairs = {(c.metric, c.value, c.dataset) for c in self.claims}
        self.assertIn(("affiliation_f1", "86.98", "iops"), pairs)
        self.assertIn(("vus_pr", "42.98", "iops"), pairs)


if __name__ == "__main__":
    unittest.main()
