"""Claim extraction from tables and prose."""

import unittest

import helpers
from paperrepro.extract.claims import _ALIASES, _clean_result_value, extract_claims
from paperrepro.ingest.paper import load_paper
from paperrepro.models import PaperDoc, PaperTable


class TestResultCleaning(unittest.TestCase):
    def test_scientific_notation_and_repeated_annotations(self):
        self.assertEqual(_clean_result_value("1e-3"), "1e-3")
        self.assertEqual(_clean_result_value("85.5 (64) (95% CI)"), "85.5")
        self.assertEqual(_clean_result_value("[81.0]"), "81.0")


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


class TestInferredTableMetrics(unittest.TestCase):
    def test_alias_order_is_deterministic(self):
        self.assertEqual(_ALIASES, sorted(_ALIASES, key=lambda a: (-len(a), a)))

    def test_methods_as_columns(self):
        doc = PaperDoc(
            path="mnist1d.html",
            format="html",
            title="Scaling Down Deep Learning with MNIST-1D",
            sections={"Introduction": "Table 1: Test accuracies (in %) of common classifiers."},
            tables=[
                PaperTable(
                    id="Table 1",
                    header=["Dataset", "Logistic regression", "MLP", "CNN", "GRU"],
                    rows=[
                        ["MNIST-1D", "32", "68", "94", "91"],
                        ["MNIST", "94", "99", "99", "99"],
                    ],
                )
            ],
        )
        claims = extract_claims(doc)
        self.assertTrue(any(c.metric == "accuracy" for c in claims))
        self.assertTrue(
            any(
                c.value == "94" and c.raw_metric == "CNN" and c.row_label == "MNIST-1D"
                for c in claims
            )
        )
        self.assertTrue(
            any(c.value == "94" and c.row_label == "MNIST-1D" and c.role == "paper" for c in claims)
        )
        self.assertFalse(any(c.row_label == "MNIST" and c.role == "paper" for c in claims))

    def test_first_mentioned_metric_wins_in_context(self):
        doc = PaperDoc(
            path="multi.html",
            format="html",
            title="A Method",
            sections={"Results": "Table 1: We report F1 and accuracy on the test set."},
            tables=[PaperTable(id="Table 1", header=["Ours", "Cora"], rows=[["81.0", "80.0"]])],
        )
        claims = extract_claims(doc)
        self.assertTrue(any(c.metric == "f1" for c in claims))
        self.assertFalse(any(c.metric == "accuracy" for c in claims))

    def test_inferred_table_keeps_split_and_context_metric(self):
        doc = PaperDoc(
            path="split.html",
            format="html",
            title="A Graph Model",
            sections={"Results": "Table 3: Test accuracy (%) on Cora."},
            tables=[
                PaperTable(
                    id="Table 3",
                    header=["Method", "Cora"],
                    rows=[["Ours", "85.5"]],
                )
            ],
        )
        claims = extract_claims(doc)
        self.assertTrue(any(c.split == "test" for c in claims))
        self.assertTrue(any(c.raw_metric != "accuracy from Table 3" for c in claims))

    def test_ambiguous_rows_are_not_all_promoted_to_paper(self):
        doc = PaperDoc(
            path="ambiguous.html",
            format="html",
            title="Graph Models Revisited",
            sections={"Results": "Table 1: Test accuracy (%) on Cora."},
            tables=[
                PaperTable(
                    id="Table 1",
                    header=["Method", "Cora"],
                    rows=[["GCN", "81.5"], ["GCNII", "85.5"]],
                )
            ],
        )
        claims = extract_claims(doc)
        self.assertFalse(any(c.row_label == "GCN" and c.role == "paper" for c in claims))

    def test_single_method_column_table_is_extracted(self):
        doc = PaperDoc(
            path="single.html",
            format="html",
            title="A Method for Small Data",
            sections={"Results": "Table 2: Test accuracy (%) on benchmark datasets."},
            tables=[
                PaperTable(
                    id="Table 2",
                    header=["Dataset", "Ours"],
                    rows=[["CIFAR-10", "95.3"], ["MNIST", "99.1"]],
                )
            ],
        )
        claims = extract_claims(doc)
        self.assertTrue(
            any(
                c.metric == "accuracy" and c.value == "95.3" and c.role == "paper"
                for c in claims
            )
        )

    def test_metric_context_can_come_from_a_later_section(self):
        doc = PaperDoc(
            path="repeat.html",
            format="html",
            title="A Graph Model",
            sections={
                "Introduction": "Table 3 illustrates the pipeline in the appendix.",
                "Results": "Table 3: classification accuracy (%) results.",
            },
            tables=[
                PaperTable(
                    id="Table 3",
                    header=["Method", "Cora"],
                    rows=[["Ours", "85.5"]],
                )
            ],
        )
        claims = extract_claims(doc)
        self.assertTrue(any(c.metric == "accuracy" and c.value == "85.5" for c in claims))

    def test_methods_as_rows_with_dataset_columns(self):
        doc = PaperDoc(
            path="gcnii.html",
            format="html",
            title="Simple and Deep Graph Convolutional Networks",
            sections={"Results": "Table 3: Summary of classification accuracy (%) results."},
            tables=[
                PaperTable(
                    id="Table 3",
                    header=["Method", "Cora", "Citeseer", "Pubmed"],
                    rows=[
                        ["GCN", "81.5", "71.1", "79.0"],
                        ["GCNII", "85.5 ± 0.5 (64)", "73.4 ± 0.6 (32)", "80.2 ± 0.4 (16)"],
                    ],
                )
            ],
        )
        claims = extract_claims(doc)
        self.assertTrue(
            any(
                c.metric == "accuracy" and c.value == "85.5" and c.dataset == "cora"
                for c in claims
            )
        )

    def test_speedup_columns_are_not_accuracy_claims(self):
        doc = PaperDoc(
            path="sgc-speedup.html",
            format="html",
            title="Simplifying Graph Convolutional Networks",
            sections={"Results": "Table 2: Test accuracy (%) on Cora."},
            tables=[
                PaperTable(
                    id="Table 2",
                    header=["Dataset", "2-hop Acc. ↑", "3-hop Acc. ↑", "Acc."],
                    rows=[["Cora", "10.0", "2.4", "81.0"]],
                )
            ],
        )
        claims = extract_claims(doc)
        self.assertTrue(any(c.metric == "accuracy" and c.value == "81.0" for c in claims))
        self.assertFalse(any(c.value in {"10.0", "2.4"} for c in claims))

    def test_equation_table_without_metric_context_is_ignored(self):
        doc = PaperDoc(
            path="sgc.html",
            format="html",
            title="Simplifying Graph Convolutional Networks",
            sections={"Appendix": "Table 8: Algebraic identity used in the proof."},
            tables=[
                PaperTable(
                    id="Table 8",
                    header=["", "x^T Δ x", ""],
                    rows=[["", "1.0", ""]],
                )
            ],
        )
        self.assertEqual(extract_claims(doc), [])


class TestRealPaperTableShapes(unittest.TestCase):
    """Minimal inline tables from the four real-paper regression cases."""

    def test_headline_accuracy_is_extracted(self):
        cases = [
            (
                "MNIST-1D", "Table 1",
                "Scaling Down Deep Learning with MNIST-1D",
                "Table 1: Test accuracy (%) of common classifiers.",
                ["Dataset", "CNN"], [["MNIST-1D", "94"]], "94", "mnist1d",
            ),
            (
                "APPNP", "Table 3",
                "Predict then Propagate: Graph Neural Networks meet Personalized PageRank",
                "Table 3: Classification accuracy (%) results.",
                ["Method", "Cora", "Citeseer", "Pubmed"],
                [["APPNP", "85.09", "79.7", "90.3"]], "85.09", "cora",
            ),
            (
                "SGC", "Table 2",
                "Simplifying Graph Convolutional Networks",
                "Table 2: Our experiments, accuracy (%) on Cora.",
                ["Method", "Cora"], [["SGC", "81.0"]], "81.0", "cora",
            ),
            (
                "GCNII", "Table 4",
                "Simple and Deep Graph Convolutional Networks",
                "Table 4: Classification accuracy (%) results.",
                ["Method", "Cora"], [["GCNII", "85.5"]], "85.5", "cora",
            ),
        ]
        for name, table_id, title, prose, header, rows, value, dataset in cases:
            with self.subTest(case=name):
                doc = PaperDoc(
                    path=name + ".html",
                    format="html",
                    title=title,
                    sections={"Results": prose},
                    tables=[PaperTable(id=table_id, header=header, rows=rows)],
                )
                claims = extract_claims(doc)
                self.assertTrue(
                    any(
                        c.metric == "accuracy" and c.value == value and c.dataset == dataset
                        for c in claims
                    ),
                    [(c.metric, c.value, c.dataset) for c in claims],
                )


if __name__ == "__main__":
    unittest.main()
