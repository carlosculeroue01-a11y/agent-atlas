"""Tests for atlas.cli — the `atlas` command line (TDD slice 3).

The CLI is exercised as a real subprocess (`python -m atlas.cli`) in a
temporary working directory, so the entrypoint is tested end to end.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from tests.test_apk import build_apk, build_manifest_axml  # noqa: E402


class CliTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        env = dict(os.environ)
        env["PYTHONPATH"] = REPO_ROOT
        return subprocess.run(
            [sys.executable, "-m", "atlas.cli", *args],
            cwd=self.cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )


class TestInitAndConcepts(CliTestBase):
    def test_init_creates_db(self):
        result = self.run_cli("init")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.cwd, ".atlas", "atlas.db")))

    def test_concept_add_list_search(self):
        self.run_cli("init")
        add = self.run_cli(
            "concept", "add", "--name", "Draftea", "--kind", "module",
            "--summary", "Bot de apuestas",
        )
        self.assertEqual(add.returncode, 0, add.stderr)
        listed = self.run_cli("concept", "list")
        self.assertIn("Draftea (module)", listed.stdout)
        found = self.run_cli("concept", "search", "draftea")
        self.assertIn("Draftea", found.stdout)
        missing = self.run_cli("concept", "search", "zzz-no-existe")
        self.assertIn("sin resultados", missing.stdout)

    def test_concept_add_invalid_kind_exits_nonzero(self):
        self.run_cli("init")
        result = self.run_cli("concept", "add", "--name", "X", "--kind", "nonsense")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("kind", result.stderr.lower())

    def test_concept_link_then_map_export(self):
        self.run_cli("init")
        self.run_cli("concept", "add", "--name", "App", "--kind", "component")
        self.run_cli("concept", "add", "--name", "DB", "--kind", "module")
        link = self.run_cli(
            "concept", "link", "--from", "App", "--to", "DB", "--type", "depends_on"
        )
        self.assertEqual(link.returncode, 0, link.stderr)
        out = os.path.join(self.cwd, "mapa.md")
        result = self.run_cli("map", "export", "--out", out)
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(out, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("[[App]]", text)
        self.assertIn("[[DB]]", text)


class TestApkCommands(CliTestBase):
    def _make_apk(self):
        apk = os.path.join(self.cwd, "test.apk")
        build_apk(apk, manifest=build_manifest_axml())
        return apk

    def test_apk_fingerprint_prints_json(self):
        apk = self._make_apk()
        result = self.run_cli("apk", "fingerprint", apk)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["kotlin"])
        self.assertTrue(data["obfuscated"])

    def test_apk_apis_prints_json_and_writes_markdown(self):
        apk = self._make_apk()
        result = self.run_cli("apk", "apis", apk)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["package"], "com.example.test")
        self.assertIn("https://api.ejemplo.com/v1/users", data["urls"])
        report = os.path.join(self.cwd, "test.atlas-report.md")
        self.assertTrue(os.path.exists(report))
        with open(report, encoding="utf-8") as fh:
            self.assertIn("# APK: com.example.test", fh.read())

    def test_apk_missing_file_exits_nonzero(self):
        result = self.run_cli("apk", "fingerprint", "/no/existe.apk")
        self.assertNotEqual(result.returncode, 0)


class TestEntrypoint(unittest.TestCase):
    def test_cli_module_imports_and_main_is_callable(self):
        env = dict(os.environ)
        env["PYTHONPATH"] = REPO_ROOT
        result = subprocess.run(
            [sys.executable, "-c", "import atlas.cli; assert callable(atlas.cli.main)"],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
