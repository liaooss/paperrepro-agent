"""Paper ingest: LaTeX, Markdown and HTML."""

import unittest
from pathlib import Path

import helpers
from paperrepro.ingest.paper import IngestError, _parse_pdf_tables, load_paper


class TestLatex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = load_paper(helpers.TEX_PAPER)

    def test_format_and_title(self):
        self.assertEqual(self.doc.format, "tex")
        self.assertIn("Repro Test Paper", self.doc.title)

    def test_table_recovered_with_header(self):
        self.assertEqual(len(self.doc.tables), 1)
        table = self.doc.tables[0]
        self.assertEqual(table.header, ["Method", "Accuracy", "F1"])
        self.assertEqual(len(table.rows), 2)
        self.assertEqual(table.rows[1][0], "Ours")
        self.assertIn("CIFAR-10", table.caption)

    def test_sections_are_named(self):
        joined = " ".join(self.doc.sections)
        self.assertIn("Method", joined)
        self.assertIn("Experiments", joined)
        self.assertIn("Main results", joined)

    def test_table_environment_stripped_from_prose(self):
        self.assertNotIn("\\begin{tabular}", self.doc.sections.get("Main results", ""))


class TestMarkdown(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = load_paper(helpers.DEMO_PAPER)

    def test_table(self):
        self.assertEqual(len(self.doc.tables), 1)
        table = self.doc.tables[0]
        self.assertEqual(table.header[0], "Method")
        self.assertEqual(len(table.rows), 2)
        self.assertEqual(table.rows[1][:2], ["TinyCLIP (ours)", "72.3"])

    def test_title_from_first_h1(self):
        self.assertIn("TinyCLIP", self.doc.title)


class TestHtml(unittest.TestCase):
    def test_headings_and_tables(self):
        import tempfile

        html = """
        <html><head><title>HTML Paper</title></head>
        <body>
        <h1>Main</h1><p>We report 91.2 accuracy on CIFAR-10.</p>
        <h2>Results</h2>
        <table><caption>Table one</caption>
          <tr><th>Method</th><th>Accuracy</th></tr>
          <tr><td>Ours</td><td>95.3</td></tr>
        </table>
        </body></html>
        """
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "paper.html"
            path.write_text(html, encoding="utf-8")
            doc = load_paper(path)
        self.assertEqual(doc.format, "html")
        self.assertEqual(doc.title, "HTML Paper")
        self.assertEqual(len(doc.tables), 1)
        self.assertEqual(doc.tables[0].header, ["Method", "Accuracy"])
        self.assertIn("Results", " ".join(doc.sections))


class TestErrors(unittest.TestCase):
    def test_missing_paper(self):
        with self.assertRaises(IngestError):
            load_paper("does-not-exist.tex")

    def test_empty_paper(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.md"
            path.write_text("", encoding="utf-8")
            with self.assertRaises(IngestError):
                load_paper(path)


class TestPdfTables(unittest.TestCase):
    """PDF tables reach us as flattened text, so test that representation."""

    ROW_GROUPS = """\
Table 1. Performance of baselines on three datasets.
Metric Model IOPS MGAB NAB 1st 2nd
Zero-Shot Models
Affiliation-F1
TimeRCD 86.98 74.54 93.81 07 04
DADA 89.37 67.66 86.56 03 03
F1-T
TimeRCD 45.39 9.05 50.49 11 03
Some prose after the table that is not a data row.
"""

    CONVENTIONAL = """\
Table 2. Weighted average across benchmarks.
Dataset Aff-F F1-T Std-F1 VUS-PR
Our Synthetic Data 0.878 0.569 0.523 0.478
"""

    def test_metric_row_groups_become_tables(self):
        tables, _ = _parse_pdf_tables(self.ROW_GROUPS)
        self.assertEqual([t.header for t in tables], [
            ["Model", "Dataset", "affiliation_f1"],
            ["Model", "Dataset", "f1_t"],
        ])
        self.assertEqual(tables[0].rows[0], ["TimeRCD", "IOPS", "86.98"])
        self.assertEqual(tables[0].rows[-1], ["DADA", "NAB", "86.56"])
        self.assertIn("Performance of baselines", tables[0].caption)

    def test_group_labels_are_not_metrics(self):
        tables, _ = _parse_pdf_tables(self.ROW_GROUPS)
        self.assertFalse(any("Zero-Shot" in t.header[2] for t in tables))

    def test_multiword_labels_stay_aligned(self):
        tables, _ = _parse_pdf_tables(self.CONVENTIONAL)
        self.assertEqual(len(tables), 1)
        self.assertEqual(tables[0].rows, [["Our Synthetic Data", "0.878", "0.569", "0.523", "0.478"]])

    WIDE_HEADER = (
        "Metric Model IOPS MGAB NAB NEK Power SED Stock TODS UCR WSD YAHOO "
        "MSL PSM SMAP SMD SWaT 1st 2nd"
    )
    WIDE_ROW = (
        "TimeRCD 86.98 74.54 93.81 83.95 85.02 88.99 41.31 84.86 "
        "84.34 91.00 95.94 84.66 82.31 86.01 91.75 69.43 07 04"
    )

    def test_dataset_names_are_not_mistaken_for_metrics(self):
        tables, _ = _parse_pdf_tables(
            f"Table 3. Wide results.\n{self.WIDE_HEADER}\nAffiliation-F1\n{self.WIDE_ROW}\n"
        )
        self.assertEqual(len(tables), 1)
        mapping = {dataset: value for _, dataset, value in tables[0].rows}
        self.assertEqual(len(mapping), 16)
        # "Power" and "SMAP" used to be dropped as metric aliases (wer/map),
        # shifting every later cell one column to the left.
        self.assertEqual(mapping["Power"], "85.02")
        self.assertEqual(mapping["SMAP"], "86.01")
        self.assertEqual(mapping["SWaT"], "69.43")

    def test_short_row_is_dropped_not_shifted(self):
        tables, warnings = _parse_pdf_tables(
            f"Table 4. Truncated.\n{self.WIDE_HEADER}\nAffiliation-F1\n"
            "TimeRCD 86.98 74.54 93.81\n"
        )
        self.assertEqual(tables, [])
        self.assertTrue(any("dropped" in warning for warning in warnings))

    def test_visual_cross_check_rejects_assembled_row(self):
        flattened = (
            "Table 5. Another table.\nMetric Model A B C D\nAffiliation-F1\n"
            "TimeRCD 86.98 74.54 93.81 83.95\n"
        )
        split_rows, warnings = _parse_pdf_tables(flattened, [["86.98", "74.54"], ["93.81", "83.95"]])
        self.assertEqual(split_rows, [])
        self.assertTrue(any("dropped" in warning for warning in warnings))

        whole_rows, _ = _parse_pdf_tables(flattened, [["86.98", "74.54", "93.81", "83.95"]])
        self.assertEqual(len(whole_rows), 1)
        self.assertEqual(len(whole_rows[0].rows), 4)

    def test_prose_row_is_rejected(self):
        from paperrepro.ingest.paper import _pdf_result_row

        self.assertIsNone(
            _pdf_result_row(
                "inference latency of 21.8 ms, corresponding to a speedup of 12.6x over DADA", 16
            )
        )
        self.assertIsNone(_pdf_result_row("TimeRCD 8.0 9.2 12.2 21.8", 16))
        self.assertEqual(_pdf_result_row(self.WIDE_ROW, 16)[1][0], "86.98")


if __name__ == "__main__":
    unittest.main()
