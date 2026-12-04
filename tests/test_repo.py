"""Tests for the repo itself: README, LICENSE, packaging, skills (TDD slice 4)."""
import os
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(relpath):
    with open(os.path.join(REPO_ROOT, relpath), encoding="utf-8") as fh:
        return fh.read()


class TestRepoFiles(unittest.TestCase):
    def test_readme_spanish_first_with_english_section(self):
        text = read("README.md")
        self.assertIn("Atlas de un agente", text)
        self.assertIn("agent-atlas", text)
        self.assertIn("atlas init", text)
        self.assertIn("atlas apk fingerprint", text)
        self.assertIn("## English", text)

    def test_readme_credits_inspiration_without_claiming_their_code(self):
        text = read("README.md")
        self.assertIn("android-reverse-engineering-skill", text)
        self.assertIn("mind-map-context", text)
        self.assertIn("MegaMemory", text)
        self.assertIn("Inspiración", text)

    def test_license_is_mit(self):
        text = read("LICENSE")
        self.assertIn("MIT License", text)
        self.assertIn("Permission is hereby granted, free of charge", text)

    def test_pyproject(self):
        text = read("pyproject.toml")
        self.assertIn('name = "agent-atlas"', text)
        self.assertIn('requires-python = ">=3.12"', text)
        self.assertIn('atlas = "atlas.cli:main"', text)

    def test_gitignore(self):
        text = read(".gitignore")
        self.assertIn("__pycache__", text)
        self.assertIn(".atlas/", text)

    def test_version_exposed(self):
        import atlas

        self.assertTrue(atlas.__version__.startswith("0."))

    def test_skill_android_reverse_engineering(self):
        text = read("skills/android-reverse-engineering/SKILL.md")
        self.assertIn("fingerprint", text.lower())
        self.assertIn("jadx", text.lower())
        self.assertIn("APK", text)

    def test_skill_atlas_memory(self):
        text = read("skills/atlas-memory/SKILL.md")
        self.assertIn("understand", text.lower())
        self.assertIn("update", text.lower())
        self.assertIn("token", text.lower())


if __name__ == "__main__":
    unittest.main()
