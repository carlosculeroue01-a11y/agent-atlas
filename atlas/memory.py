"""Grafo de conceptos en SQLite.

La memoria del agente: conceptos (features, módulos, patrones, decisiones,
configuración, componentes) unidos por relaciones tipadas. El agente consulta
el grafo ANTES de leer archivos, para no tener que leerlo todo.

Inspiración (conceptos, no código): el loop understand -> work -> update y el
grafo de conceptos persistente de MegaMemory, y los mapas mentales compatibles
con Obsidian de mind-map-context.
"""

import sqlite3

KINDS = {"feature", "module", "pattern", "decision", "config", "component"}
EDGE_TYPES = {"connects_to", "depends_on", "implements", "calls", "configured_by"}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS concepts (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS edges (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES concepts(id),
    target_id INTEGER NOT NULL REFERENCES concepts(id),
    type TEXT NOT NULL,
    UNIQUE(source_id, target_id, type)
);
CREATE INDEX IF NOT EXISTS idx_concepts_name ON concepts(name);
"""


class ConceptGraph:
    """Grafo de conceptos persistido en SQLite."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def close(self):
        self._conn.close()

    def add_concept(self, name, kind, summary=""):
        if kind not in KINDS:
            raise ValueError(f"kind inválido: {kind!r}. Válidos: {sorted(KINDS)}")
        try:
            self._conn.execute(
                "INSERT INTO concepts (name, kind, summary) VALUES (?, ?, ?)",
                (name, kind, summary),
            )
        except sqlite3.IntegrityError:
            raise ValueError(f"ya existe un concepto llamado {name!r}")
        self._conn.commit()
        return self.get_concept(name)

    def get_concept(self, name):
        row = self._conn.execute(
            "SELECT * FROM concepts WHERE name = ?", (name,)
        ).fetchone()
        return dict(row) if row else None

    def update_concept(self, name, summary=None, kind=None):
        if self.get_concept(name) is None:
            raise ValueError(f"no existe el concepto {name!r}")
        if kind is not None and kind not in KINDS:
            raise ValueError(f"kind inválido: {kind!r}. Válidos: {sorted(KINDS)}")
        if summary is not None:
            self._conn.execute(
                "UPDATE concepts SET summary = ?, updated_at = datetime('now')"
                " WHERE name = ?",
                (summary, name),
            )
        if kind is not None:
            self._conn.execute(
                "UPDATE concepts SET kind = ?, updated_at = datetime('now')"
                " WHERE name = ?",
                (kind, name),
            )
        self._conn.commit()
        return self.get_concept(name)

    def list_concepts(self):
        rows = self._conn.execute(
            "SELECT * FROM concepts ORDER BY name"
        ).fetchall()
        return [dict(r) for r in rows]

    def link(self, source, target, edge_type):
        if edge_type not in EDGE_TYPES:
            raise ValueError(
                f"tipo de relación inválido: {edge_type!r}. "
                f"Válidos: {sorted(EDGE_TYPES)}"
            )
        src = self.get_concept(source)
        dst = self.get_concept(target)
        if src is None:
            raise ValueError(f"no existe el concepto origen {source!r}")
        if dst is None:
            raise ValueError(f"no existe el concepto destino {target!r}")
        self._conn.execute(
            "INSERT OR IGNORE INTO edges (source_id, target_id, type)"
            " VALUES (?, ?, ?)",
            (src["id"], dst["id"], edge_type),
        )
        self._conn.commit()

    def _children(self, concept_id):
        rows = self._conn.execute(
            "SELECT c.* FROM concepts c JOIN edges e ON e.target_id = c.id"
            " WHERE e.source_id = ? ORDER BY c.name",
            (concept_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def list_roots(self):
        """Conceptos sin aristas entrantes: los puntos de entrada del mapa."""
        rows = self._conn.execute(
            "SELECT * FROM concepts WHERE id NOT IN"
            " (SELECT target_id FROM edges) ORDER BY name"
        ).fetchall()
        return [dict(r) for r in rows]

    def search(self, query, limit=10):
        """Búsqueda por palabra clave con ranking simple.

        Coincidencia en el nombre pesa más que en el resumen; coincidencia
        al inicio del nombre pesa más que en cualquier parte.
        """
        q = query.strip().lower()
        if not q:
            return []
        like = f"%{q}%"
        rows = self._conn.execute(
            "SELECT * FROM concepts"
            " WHERE lower(name) LIKE ? OR lower(summary) LIKE ?",
            (like, like),
        ).fetchall()

        def score(concept):
            name = concept["name"].lower()
            summary = concept["summary"].lower()
            points = 0
            if name.startswith(q):
                points += 3
            elif q in name:
                points += 2
            if q in summary:
                points += 1
            return points

        ranked = sorted(
            (dict(r) for r in rows),
            key=lambda c: (-score(c), c["name"]),
        )
        return ranked[:limit]

    def export_mind_map(self, path):
        """Exporta el grafo como mapa mental Markdown compatible con Obsidian.

        Lista anidada de enlaces [[Concepto]]; los plugins de mapa mental de
        Obsidian la renderizan como mapa. Devuelve el texto y lo escribe en
        `path`.
        """
        lines = ["# Atlas — mapa mental", ""]
        visited = set()

        def walk(concept, depth):
            lines.append(f"{'  ' * depth}- [[{concept['name']}]] ({concept['kind']})")
            visited.add(concept["id"])
            for child in self._children(concept["id"]):
                if child["id"] not in visited:
                    walk(child, depth + 1)

        for root in self.list_roots():
            walk(root, 0)
        # Conceptos huérfanos (en ciclo sin raíz): también van al mapa.
        for concept in self.list_concepts():
            if concept["id"] not in visited:
                walk(concept, 0)
        text = "\n".join(lines) + "\n"
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return text
