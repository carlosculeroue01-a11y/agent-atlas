# agent-atlas

**Atlas de un agente: memoria en grafo + ingeniería inversa de Android, para que un agente entienda un proyecto sin leerlo todo y pueda desarmar APKs.**

`agent-atlas` son dos herramientas en una, escritas desde cero en Python 3.12 con solo la biblioteca estándar:

1. **Memoria en grafo** — un grafo de conceptos en SQLite: el agente consulta conceptos antes de leer archivos, y exporta el proyecto como mapa mental Markdown compatible con Obsidian.
2. **Ingeniería inversa de Android** — análisis de APKs sin descompilador: huella del framework (Flutter / React Native / Kotlin), permisos y componentes del manifiesto, y extracción de URLs y endpoints desde las cadenas DEX.

## Instalación

```bash
git clone https://github.com/carlosculeroue01-a11y/agent-atlas.git
cd agent-atlas
python3 -m pip install -e .
```

No hay dependencias: solo Python 3.12+.

## Uso rápido

```bash
# Memoria: crea la base y guarda conceptos
atlas init
atlas concept add --name Draftea --kind module --summary "Bot de apuestas con EV"
atlas concept add --name Elo --kind pattern --summary "Rating con blend w=0.20"
atlas concept link --from Draftea --to Elo --type implements
atlas concept search draftea        # consulta ANTES de leer archivos
atlas map export --out atlas-map.md # mapa mental para Obsidian

# APK: huella y APIs de una app
atlas apk fingerprint app.apk
atlas apk apis app.apk              # JSON en stdout + informe Markdown
```

## La memoria: understand → work → update

1. **Understand** — al empezar una sesión, `atlas concept list` o `atlas concept search <tema>` para orientarse. Si el concepto existe, no se leen los archivos.
2. **Work** — se hace la tarea con el mínimo contexto necesario.
3. **Update** — al terminar, `atlas concept add` o `update` con lo que se construyó, y `link` para las relaciones nuevas.

Reglas de ahorro de tokens (ver `skills/atlas-memory/SKILL.md`):
- Consultar el grafo antes de leer archivos.
- Conceptos cortos: una línea de resumen, no párrafos.
- El grafo guarda conceptos y decisiones, no código.

Tipos de concepto: `feature`, `module`, `pattern`, `decision`, `config`, `component`.
Tipos de relación: `connects_to`, `depends_on`, `implements`, `calls`, `configured_by`.

## Ingeniería inversa de Android

Workflow (ver `skills/android-reverse-engineering/SKILL.md`):

0. **Fingerprint** — `atlas apk fingerprint` detecta el framework y la ofuscación antes de gastar tiempo en un análisis profundo.
1. **Manifiesto** — `atlas apk apis` lista permisos y componentes desde `AndroidManifest.xml` (parser binario AXML propio; si es XML de texto o si `aapt` está instalado, se usan como respaldo).
2. **URLs y endpoints** — regex sobre las cadenas de `classes*.dex`, sin descompilador.
3. **Escalar** — si hace falta descompilar, `jadx` (externo, no incluido) es el siguiente paso.

Solo para análisis autorizado: apps propias, con permiso, CTF o defensa. Nunca se extraen credenciales ni tokens de un APK para compartirlos.

## Estructura

```
agent-atlas/
├── atlas/
│   ├── memory.py   # grafo de conceptos en SQLite + export a mapa mental
│   ├── apk.py      # parser AXML, huella, URLs/endpoints, informe Markdown
│   └── cli.py      # CLI `atlas`
├── skills/
│   ├── android-reverse-engineering/SKILL.md
│   └── atlas-memory/SKILL.md
├── tests/          # unittest, TDD (ver disciplina-codigo-estricta)
├── README.md
├── LICENSE
└── pyproject.toml
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Inspiración

Todo el código de este repositorio es original, escrito desde cero. Las ideas vienen de estos proyectos (conceptos, no código — nada fue copiado):

- [SimoneAvogadro/android-reverse-engineering-skill](https://github.com/SimoneAvogadro/android-reverse-engineering-skill) (Apache 2.0) — el workflow fingerprint → descompilar → recuperar nombres Kotlin → extraer APIs → trazar flujos.
- [artem3010/mind-map-context](https://github.com/artem3010/mind-map-context) — mapas mentales compatibles con Obsidian para que un agente navegue un proyecto sin leer todos los archivos.
- [0xK3vin/MegaMemory](https://github.com/0xK3vin/MegaMemory) (MIT) — el loop understand → work → update y el grafo de conceptos persistente con búsqueda semántica.

## Licencia

MIT — ver [LICENSE](LICENSE).

---

## English

**Atlas of an agent: graph memory + Android reverse engineering, so an agent can understand a project without reading it all, and can take APKs apart.**

`agent-atlas` is two tools in one, written from scratch in Python 3.12 using only the standard library:

1. **Graph memory** — a concept graph in SQLite: the agent queries concepts before reading files, and exports the project as an Obsidian-compatible Markdown mind map.
2. **Android reverse engineering** — APK analysis without a decompiler: framework fingerprinting (Flutter / React Native / Kotlin), manifest permissions and components, and URL/endpoint extraction from DEX strings.

```bash
pip install -e .
atlas init
atlas concept add --name Draftea --kind module --summary "Betting bot with EV filter"
atlas concept search draftea
atlas map export --out atlas-map.md
atlas apk fingerprint app.apk
atlas apk apis app.apk
```

See the Spanish sections above for the full workflow, the token-saving rules, and the inspiration credits. All code here is original; the projects listed under "Inspiración" inspired the concepts only — nothing was copied.

License: MIT.
