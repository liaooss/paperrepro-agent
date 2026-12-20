"""Dataset source discovery and generated download steps."""

from __future__ import annotations

import ast
import base64
import io
import json
import re
import sys
import tempfile
import unittest
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock

import helpers
from paperrepro.execute.datasets import (
    DatasetSource,
    _dataset_dest_from_code,
    _dir_has_real_file,
    _make_dir_link,
    _mentioned,
    align_user_data_paths,
    data_steps,
    remove_data_links,
    describe_datasets,
    discover_dataset_sources,
    resolve_dataset_plan,
)
from paperrepro.ingest.repo import scan_repo
from paperrepro.models import PaperDoc


def _paper(text: str) -> PaperDoc:
    return PaperDoc(path="paper.md", format="markdown", title="Test", text=text, sections={"Body": text})


class TestDiscovery(unittest.TestCase):
    def test_vendored_example_notebook_does_not_name_a_dataset(self):
        # MNIST named only in a bundled SageMaker demo must not trigger a
        # spurious download for an unrelated time-series paper.
        doc = _paper("We study time-series anomaly detection on TSB-AD.")
        repo = helpers.make_repo({
            "README.md": "# Repo\n",
            "eval.py": "if __name__ == '__main__':\n    pass\n",
            "models/vendor/services/examples/demo.ipynb": (
                '{"cells":[{"source":["use mnist for this demo"]}]}'
            ),
        })
        try:
            scan = scan_repo(str(repo))
            sources = discover_dataset_sources(doc, scan)
            names = {s.dataset for s in sources}
            self.assertNotIn("mnist", names)
        finally:
            helpers.cleanup(repo)

    def test_mnist1d_does_not_also_trigger_plain_mnist(self):
        doc = _paper("We study MNIST-1D classification.")
        repo = helpers.make_repo({"README.md": "# Repo\n"})
        try:
            mentioned = _mentioned(doc, scan_repo(str(repo)))
            self.assertIn("mnist1d", mentioned)
            self.assertNotIn("mnist", mentioned)
        finally:
            helpers.cleanup(repo)

    def test_dest_inferred_from_code_path(self):
        # Download target follows where the code reads the dataset from, not a
        # guessed conventional directory.
        doc = _paper("We evaluate on CIFAR-10 and report accuracy.")
        repo = helpers.make_repo({
            "README.md": "# Repo\n",
            "train.py": (
                "import torch\n"
                "base_dir = 'mydata/cifar10/'\n"
                "if __name__ == '__main__':\n    pass\n"
            ),
        })
        try:
            scan = scan_repo(str(repo))
            sources = discover_dataset_sources(doc, scan)
            cifar = [s for s in sources if s.dataset == "cifar10"]
            self.assertTrue(cifar)
            self.assertEqual(cifar[0].dest, "mydata")
            self.assertIn("code path", cifar[0].evidence)
        finally:
            helpers.cleanup(repo)

    def test_checkpoint_path_is_not_inferred_as_data_root(self):
        repo = helpers.make_repo({
            "README.md": "# Repo\n",
            "train.py": "ckpt = 'checkpoints/cifar10/best.pt'\n",
        })
        try:
            scan = scan_repo(str(repo))
            self.assertEqual(_dataset_dest_from_code(scan, "cifar10"), "")
        finally:
            helpers.cleanup(repo)

    def test_absolute_code_path_is_not_rebased_under_repo(self):
        # An absolute path in code must be ignored: rebasing it under the repo
        # root would create a nonsense link/cache location.
        doc = _paper("We evaluate on CIFAR-10.")
        repo = helpers.make_repo({
            "README.md": "# Repo\n",
            "train.py": "base_dir = 'E:/mydata/cifar10/'\n",
        })
        try:
            scan = scan_repo(str(repo))
            sources = discover_dataset_sources(doc, scan)
            cifar = [s for s in sources if s.dataset == "cifar10"]
            self.assertTrue(cifar)
            self.assertNotIn("E:", cifar[0].dest)
        finally:
            helpers.cleanup(repo)

    def test_known_source_only_for_named_dataset(self):
        doc = _paper("We evaluate on CIFAR-10 and report accuracy.")
        repo = helpers.make_repo({"README.md": "# Repo\n"})
        try:
            scan = scan_repo(str(repo))
            sources = discover_dataset_sources(doc, scan)
        finally:
            helpers.cleanup(repo)
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0].dataset, "cifar10")
        self.assertIn("cifar-10-python", sources[0].url)

    def test_no_source_for_unmentioned_dataset(self):
        doc = _paper("A purely theoretical result with no datasets.")
        repo = helpers.make_repo({"README.md": "# Repo\n"})
        try:
            sources = discover_dataset_sources(doc, scan_repo(str(repo)))
        finally:
            helpers.cleanup(repo)
        self.assertEqual(sources, [])

    def test_explicit_readme_url_wins(self):
        doc = _paper("Evaluated on SST-2.")
        repo = helpers.make_repo({
            "README.md": """
            # Repo
            wget -O "data/SST-2.zip" "https://dl.fbaipublicfiles.com/glue/data/SST-2.zip"
            """
        })
        try:
            sources = discover_dataset_sources(doc, scan_repo(str(repo)))
        finally:
            helpers.cleanup(repo)
        self.assertTrue(sources)
        self.assertEqual(sources[0].dest, "data")
        self.assertEqual(sources[0].evidence, "README/script URL")

    def test_foreign_host_is_refused(self):
        doc = _paper("Evaluated on SST-2.")
        repo = helpers.make_repo({
            "README.md": 'curl -o data/x.zip "https://evil.example.com/SST-2.zip"'
        })
        try:
            sources = discover_dataset_sources(doc, scan_repo(str(repo)))
        finally:
            helpers.cleanup(repo)
        self.assertFalse(any("evil.example" in s.url for s in sources))


class TestVisibility(unittest.TestCase):
    def test_cache_scan_tolerates_permission_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(Path, "rglob", side_effect=OSError("denied")):
                self.assertFalse(_dir_has_real_file(Path(tmp), {"readme"}))

    def test_public_dataset_is_marked_public(self):
        doc = _paper("We evaluate on CIFAR-10.")
        repo = helpers.make_repo({"README.md": "# Repo\n"})
        try:
            records = describe_datasets(doc, scan_repo(str(repo)))
        finally:
            helpers.cleanup(repo)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].visibility, "public")
        self.assertIn("cifar-10-python", records[0].source)

    def test_gated_dataset_is_marked_non_public(self):
        doc = _paper("We use MIMIC-III for clinical prediction.")
        repo = helpers.make_repo({"README.md": "# Repo\n"})
        try:
            records = describe_datasets(doc, scan_repo(str(repo)))
        finally:
            helpers.cleanup(repo)
        by_name = {r.name: r for r in records}
        self.assertEqual(by_name["mimic3"].visibility, "non_public")
        self.assertIn("PhysioNet", by_name["mimic3"].reason)

    def test_unknown_dataset_is_not_claimed_public(self):
        doc = _paper("Results on our new dataset.")
        repo = helpers.make_repo({"README.md": "# Repo\nno public data\n"})
        try:
            # No recognised dataset name means no records at all.
            records = describe_datasets(doc, scan_repo(str(repo)))
        finally:
            helpers.cleanup(repo)
        self.assertEqual(records, [])

    def test_restricted_readme_marks_named_dataset_non_public(self):
        doc = _paper("We evaluate on ImageNet.")
        repo = helpers.make_repo({
            "README.md": "# Repo\nDataset requires request access; contact the authors."
        })
        try:
            records = describe_datasets(doc, scan_repo(str(repo)))
        finally:
            helpers.cleanup(repo)
        by_name = {r.name: r for r in records}
        self.assertEqual(by_name["imagenet"].visibility, "non_public")


class TestDataRoot(unittest.TestCase):
    def test_user_root_skips_matching_download(self):
        doc = _paper("We evaluate on CIFAR-10.")
        repo = helpers.make_repo({"README.md": "# Repo\n"})
        try:
            with tempfile.TemporaryDirectory() as root:
                (Path(root) / "cifar-10-batches-py").mkdir()
                records, sources, provided, _ = resolve_dataset_plan(
                    doc, scan_repo(str(repo)), root
                )
        finally:
            helpers.cleanup(repo)
        self.assertEqual(records[0].visibility, "user_provided")
        self.assertIn("cifar10", provided)
        self.assertEqual(sources, [])

    def test_missing_dataset_is_downloaded_from_public_source(self):
        doc = _paper("We evaluate on CIFAR-10 and SST-2.")
        repo = helpers.make_repo({"README.md": "# Repo\n"})
        try:
            with tempfile.TemporaryDirectory() as root:
                (Path(root) / "cifar-10-batches-py").mkdir()
                records, sources, provided, _ = resolve_dataset_plan(
                    doc, scan_repo(str(repo)), root
                )
        finally:
            helpers.cleanup(repo)
        by_name = {record.name: record for record in records}
        self.assertEqual(by_name["cifar10"].visibility, "user_provided")
        self.assertEqual(by_name["sst2"].visibility, "public")
        self.assertEqual({source.dataset for source in sources}, {"sst2"})
        self.assertEqual(set(provided), {"cifar10"})

    def test_verified_cache_is_reused_without_download(self):
        doc = _paper("We evaluate on SST-2.")
        repo = helpers.make_repo({
            "README.md": "# Repo\n",
            "data/SST-2/dev.tsv": "sentence\tlabel\n",
        })
        try:
            records, sources, _, cached = resolve_dataset_plan(doc, scan_repo(str(repo)))
        finally:
            helpers.cleanup(repo)
        self.assertEqual(records[0].reason, "verified cache present; download skipped")
        self.assertIn("sst2", cached)
        self.assertEqual(sources, [])

    def test_misaligned_user_data_is_linked_to_code_path(self):
        # When --data points elsewhere than the code's data root, a directory
        # link makes the code find the data without copying or editing source.
        doc = _paper("We evaluate on CIFAR-10.")
        repo = helpers.make_repo({
            "README.md": "# Repo\n",
            "train.py": (
                "base_dir = 'mydata/cifar10/'\n"
                "if __name__ == '__main__':\n    pass\n"
            ),
        })
        user = Path(tempfile.mkdtemp(prefix="paperrepro-userdata-"))
        try:
            (user / "cifar-10-batches-py").mkdir()
            scan = scan_repo(str(repo))
            notes = align_user_data_paths(str(repo), str(user), doc, scan)
            linked = repo / "mydata"
            self.assertTrue(linked.exists(), notes)
            self.assertTrue((linked / "cifar-10-batches-py").is_dir())
            self.assertTrue(any("mydata" in note for note in notes), notes)
        finally:
            helpers.cleanup(repo)
            helpers.cleanup(user)

    def test_temporary_data_link_is_removed_without_touching_target(self):
        repo = helpers.make_repo({"README.md": "# Repo\n"})
        user = Path(tempfile.mkdtemp(prefix="paperrepro-userdata-"))
        link = repo / "linked"
        try:
            (user / "sample.txt").write_text("keep me", encoding="utf-8")
            _make_dir_link(link, user)
            remove_data_links([link])
            self.assertFalse(link.exists())
            self.assertTrue((user / "sample.txt").exists())
        finally:
            helpers.cleanup(repo)
            helpers.cleanup(user)

    def test_existing_code_path_is_not_overwritten(self):
        # Safety: never replace a real directory already at the code path.
        doc = _paper("We evaluate on CIFAR-10.")
        repo = helpers.make_repo({
            "README.md": "# Repo\n",
            "train.py": "base_dir = 'mydata/cifar10/'\n",
            "mydata/sentinel.txt": "keep me\n",
        })
        user = Path(tempfile.mkdtemp(prefix="paperrepro-userdata-"))
        try:
            notes = align_user_data_paths(str(repo), str(user), doc, scan_repo(str(repo)))
            self.assertTrue((repo / "mydata" / "sentinel.txt").exists())
            self.assertTrue(any("already exists" in note for note in notes), notes)
        finally:
            helpers.cleanup(repo)
            helpers.cleanup(user)

    @unittest.skipIf(not helpers.IS_WINDOWS, "mklink is Windows-only")
    def test_dir_link_with_non_ascii_path_does_not_raise(self):
        # mklink prints localized text; decoding it as strict UTF-8 used to
        # raise UnicodeDecodeError, which is not an OSError and aborted runs.
        base = Path(tempfile.mkdtemp(prefix="paperrepro 空格 space-"))
        try:
            target = base / "用户数据"
            target.mkdir()
            link = base / "代码目录" / "datasets"
            note = _make_dir_link(link, target)
            self.assertIn("junction", note)
            self.assertTrue(link.exists())
        finally:
            helpers.cleanup(base)

    def test_gated_dataset_found_at_code_path_is_reused(self):
        # A gated dataset already placed where the code reads it is recognised
        # from local evidence, not reported as an impossible download.
        doc = _paper("We use MIMIC-III for clinical prediction.")
        repo = helpers.make_repo({
            "README.md": "# Repo\n",
            "train.py": "base_dir = 'data/mimic3/'\n",
            "data/mimic3/note.txt": "already downloaded\n",
        })
        try:
            records, sources, provided, cached = resolve_dataset_plan(doc, scan_repo(str(repo)))
        finally:
            helpers.cleanup(repo)
        by_name = {r.name: r for r in records}
        self.assertEqual(by_name["mimic3"].visibility, "user_provided")
        self.assertIn("mimic3", cached)
        self.assertEqual(sources, [])

    def test_empty_placeholder_dir_is_not_treated_as_data(self):
        # An empty tracked directory must not be mistaken for a gated dataset
        # the user already has; that would hide the credential requirement.
        doc = _paper("We use MIMIC-III for clinical prediction.")
        repo = helpers.make_repo({
            "README.md": "# Repo\n",
            "train.py": "base_dir = 'data/mimic3/'\n",
            "data/mimic3/.gitkeep": "",
        })
        try:
            records, sources, provided, cached = resolve_dataset_plan(doc, scan_repo(str(repo)))
        finally:
            helpers.cleanup(repo)
        by_name = {r.name: r for r in records}
        self.assertEqual(by_name["mimic3"].visibility, "non_public")
        self.assertNotIn("mimic3", cached)


class TestGeneratedCommand(unittest.TestCase):
    def test_command_decodes_to_self_contained_script(self):
        source = DatasetSource("sst2", "https://dl.fbaipublicfiles.com/glue/data/SST-2.zip", "data", "SST-2", "test")
        cmd = data_steps([source])[0]
        self.assertTrue(cmd.startswith('{python} -c "import base64;'))
        payload = re.search(r"b64decode\('([^']+)'\)", cmd).group(1)
        script = base64.b64decode(payload).decode("utf-8")
        self.assertIn("urllib.request", script)
        self.assertIn("MANIFEST.txt", script)
        self.assertIn("https://dl.fbaipublicfiles.com/glue/data/SST-2.zip", script)

    def test_fetch_script_downloads_extracts_and_is_idempotent(self):
        """Execute the generated script against a local HTTP server."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("SST-2/dev.tsv", "sentence\tlabel\nhello\t1\n")
        payload = buf.getvalue()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *_args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/SST-2.zip"
            source = DatasetSource("sst2", url, "data", "SST-2", "test")
            cmd = data_steps([source])[0]
            script_b64 = re.search(r"b64decode\('([^']+)'\)", cmd).group(1)
            script = base64.b64decode(script_b64).decode("utf-8")

            with tempfile.TemporaryDirectory() as tmp:
                # Patch the spec embedded in the script to point at the local server.
                import json as _json
                spec_match = re.search(r"spec = json\.loads\((.+?)\)\n", script)
                spec = ast.literal_eval(spec_match.group(1))
                if isinstance(spec, str):
                    spec = _json.loads(spec)
                spec["url"] = url
                spec["dest"] = "data"
                script = script.replace(spec_match.group(1), repr(_json.dumps(spec)))

                target = Path(tmp) / "data"
                code = compile(script, "<fetch>", "exec")
                import os
                old = os.getcwd()
                os.chdir(tmp)
                try:
                    exec(code, {"__name__": "__main__"})
                    self.assertTrue((target / "SST-2" / "dev.tsv").exists())
                    self.assertTrue((target / "MANIFEST.txt").exists())
                    # Second run is a no-op thanks to the manifest.
                    exec(code, {"__name__": "__main__"})
                finally:
                    os.chdir(old)
        finally:
            server.shutdown()
            server.server_close()

    def test_path_traversal_member_is_rejected(self):
        """A crafted zip with ../ members must not write outside dest."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("../escape.txt", "bad")
        payload = buf.getvalue()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *_args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            source = DatasetSource(
                "sst2", f"http://127.0.0.1:{server.server_port}/bad.zip", "data", "SST-2", "test"
            )
            cmd = data_steps([source])[0]
            script = base64.b64decode(re.search(r"b64decode\('([^']+)'\)", cmd).group(1)).decode("utf-8")
            import json as _json
            import os
            m = re.search(r"spec = json\.loads\((.+?)\)\n", script)
            spec = ast.literal_eval(m.group(1))
            if isinstance(spec, str):
                spec = _json.loads(spec)
            spec["url"] = source.url
            script = script.replace(m.group(1), repr(_json.dumps(spec)))
            with tempfile.TemporaryDirectory() as tmp:
                old = os.getcwd()
                os.chdir(tmp)
                try:
                    with self.assertRaises(SystemExit) as ctx:
                        exec(compile(script, "<fetch>", "exec"), {"__name__": "__main__"})
                    self.assertEqual(ctx.exception.code, 2)
                    self.assertFalse(Path(tmp).parent.joinpath("escape.txt").exists())
                finally:
                    os.chdir(old)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
