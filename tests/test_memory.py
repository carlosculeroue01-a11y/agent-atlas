"""Tests for atlas.memory — concept graph on SQLite (TDD slice 1)."""
import os
import tempfile
import unittest

from atlas.memory import (
    KINDS,
    EDGE_TYPES,
    ConceptGraph,
)


class MemoryTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "atlas.db")
        self.graph = ConceptGraph(self.db)

    def tearDown(self):
        self.tmp.cleanup()


class TestConcepts(MemoryTestBase):
    def test_add_and_get_concept(self):
        self.graph.add_concept("Draftea", "module", "Bot de apuestas con EV")
        got = self.graph.get_concept("Draftea")
        self.assertEqual(got["name"], "Draftea")
        self.assertEqual(got["kind"], "module")
        self.assertEqual(got["summary"], "Bot de apuestas con EV")

    def test_invalid_kind_rejected(self):
        with self.assertRaises(ValueError):
            self.graph.add_concept("X", "nonsense", "")

    def test_duplicate_name_rejected(self):
        self.graph.add_concept("Draftea", "module", "")
        with self.assertRaises(ValueError):
            self.graph.add_concept("Draftea", "module", "")

    def test_update_concept_summary(self):
        self.graph.add_concept("Draftea", "module", "viejo")
        self.graph.update_concept("Draftea", summary="nuevo")
        self.assertEqual(self.graph.get_concept("Draftea")["summary"], "nuevo")

    def test_get_unknown_returns_none(self):
        self.assertIsNone(self.graph.get_concept("NoExiste"))


class TestEdgesAndRoots(MemoryTestBase):
    def test_link_and_list_roots(self):
        self.graph.add_concept("App", "component", "")
        self.graph.add_concept("DB", "module", "")
        self.graph.link("App", "DB", "depends_on")
        roots = [c["name"] for c in self.graph.list_roots()]
        self.assertEqual(roots, ["App"])

    def test_invalid_edge_type_rejected(self):
        self.graph.add_concept("A", "module", "")
        self.graph.add_concept("B", "module", "")
        with self.assertRaises(ValueError):
            self.graph.link("A", "B", "come_de")

    def test_link_unknown_concept_rejected(self):
        self.graph.add_concept("A", "module", "")
        with self.assertRaises(ValueError):
            self.graph.link("A", "Fantasma", "depends_on")

    def test_kinds_and_edge_types_are_the_documented_sets(self):
        self.assertEqual(
            KINDS,
            {"feature", "module", "pattern", "decision", "config", "component"},
        )
        self.assertEqual(
            EDGE_TYPES,
            {"connects_to", "depends_on", "implements", "calls", "configured_by"},
        )


class TestSearch(MemoryTestBase):
    def test_search_ranks_name_match_before_summary_match(self):
        self.graph.add_concept("Otro", "module", "habla de draftea aquí")
        self.graph.add_concept("Draftea", "module", "bot")
        names = [c["name"] for c in self.graph.search("draftea")]
        self.assertEqual(names, ["Draftea", "Otro"])

    def test_search_no_results(self):
        self.graph.add_concept("Draftea", "module", "bot")
        self.assertEqual(self.graph.search("zzz-no-existe"), [])

    def test_search_is_case_insensitive(self):
        self.graph.add_concept("Draftea", "module", "bot")
        self.assertEqual(len(self.graph.search("DRAFTEA")), 1)


class TestMindMapExport(MemoryTestBase):
    def test_export_contains_roots_and_obsidian_links(self):
        self.graph.add_concept("App", "component", "")
        self.graph.add_concept("DB", "module", "")
        self.graph.add_concept("Elo", "pattern", "")
        self.graph.link("App", "DB", "depends_on")
        self.graph.link("DB", "Elo", "implements")
        out = os.path.join(self.tmp.name, "mapa.md")
        text = self.graph.export_mind_map(out)
        self.assertIn("# Atlas", text)
        self.assertIn("[[App]]", text)
        self.assertIn("[[DB]]", text)
        self.assertIn("[[Elo]]", text)
        # DB nested under App, Elo nested under DB (indented bullets)
        lines = text.splitlines()
        app_i = next(i for i, ln in enumerate(lines) if "[[App]]" in ln)
        db_i = next(i for i, ln in enumerate(lines) if "[[DB]]" in ln)
        elo_i = next(i for i, ln in enumerate(lines) if "[[Elo]]" in ln)
        self.assertLess(app_i, db_i)
        self.assertLess(db_i, elo_i)
        self.assertTrue(lines[db_i].startswith("  - "))
        self.assertTrue(lines[elo_i].startswith("    - "))
        with open(out, encoding="utf-8") as fh:
            self.assertEqual(text, fh.read())


if __name__ == "__main__":
    unittest.main()
