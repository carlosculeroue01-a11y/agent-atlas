"""CLI `atlas`: memoria en grafo + análisis de APKs.

Uso:
    atlas init
    atlas concept add --name X --kind module [--summary ...]
    atlas concept list
    atlas concept search <texto>
    atlas concept link --from A --to B --type depends_on
    atlas map export [--out atlas-map.md]
    atlas apk fingerprint <apk>
    atlas apk apis <apk> [--md informe.md]
"""

import argparse
import json
import os
import sys

from atlas.memory import ConceptGraph
from atlas.apk import analyze_apk, fingerprint_apk, to_markdown

DEFAULT_DB = os.path.join(".atlas", "atlas.db")
DEFAULT_MAP = "atlas-map.md"


def _open_graph(db_path):
    parent = os.path.dirname(os.path.abspath(db_path))
    os.makedirs(parent, exist_ok=True)
    return ConceptGraph(db_path)


def _fail(message):
    print(f"atlas: error: {message}", file=sys.stderr)
    return 1


def _cmd_init(args):
    graph = _open_graph(args.db)
    graph.close()
    print(f"atlas listo en {args.db}")
    return 0


def _cmd_concept_add(args):
    graph = _open_graph(args.db)
    try:
        graph.add_concept(args.name, args.kind, args.summary or "")
    except ValueError as exc:
        return _fail(str(exc))
    finally:
        graph.close()
    print(f"concepto guardado: {args.name} ({args.kind})")
    return 0


def _cmd_concept_list(args):
    graph = _open_graph(args.db)
    try:
        concepts = graph.list_concepts()
    finally:
        graph.close()
    if not concepts:
        print("(sin conceptos — agrega uno con `atlas concept add`)")
        return 0
    for concept in concepts:
        summary = concept["summary"] or "(sin resumen)"
        print(f"{concept['name']} ({concept['kind']}) — {summary}")
    return 0


def _cmd_concept_search(args):
    graph = _open_graph(args.db)
    try:
        results = graph.search(args.query)
    finally:
        graph.close()
    if not results:
        print("(sin resultados)")
        return 0
    for concept in results:
        summary = concept["summary"] or "(sin resumen)"
        print(f"{concept['name']} ({concept['kind']}) — {summary}")
    return 0


def _cmd_concept_link(args):
    graph = _open_graph(args.db)
    try:
        graph.link(args.from_name, args.to_name, args.type)
    except ValueError as exc:
        return _fail(str(exc))
    finally:
        graph.close()
    print(f"{args.from_name} --{args.type}--> {args.to_name}")
    return 0


def _cmd_map_export(args):
    graph = _open_graph(args.db)
    try:
        graph.export_mind_map(args.out)
    finally:
        graph.close()
    print(f"mapa mental escrito en {args.out}")
    return 0


def _cmd_apk_fingerprint(args):
    try:
        result = fingerprint_apk(args.apk)
    except (ValueError, FileNotFoundError) as exc:
        return _fail(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _cmd_apk_apis(args):
    try:
        report = analyze_apk(args.apk)
    except (ValueError, FileNotFoundError) as exc:
        return _fail(str(exc))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    md_path = args.md
    if md_path is None:
        stem = os.path.splitext(os.path.basename(args.apk))[0]
        md_path = f"{stem}.atlas-report.md"
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(to_markdown(report))
    print(f"informe Markdown en {md_path}", file=sys.stderr)
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="atlas",
        description="Atlas de un agente: memoria en grafo + ingeniería inversa de Android.",
    )
    parser.add_argument("--version", action="version", version="atlas 0.1.0")
    db_parser = argparse.ArgumentParser(add_help=False)
    db_parser.add_argument("--db", default=DEFAULT_DB, help="ruta de la base SQLite")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", parents=[db_parser], help="crea la base de conceptos")
    p_init.set_defaults(func=_cmd_init)

    p_concept = sub.add_parser("concept", help="gestiona conceptos")
    csub = p_concept.add_subparsers(dest="concept_command", required=True)

    p_add = csub.add_parser("add", parents=[db_parser], help="agrega un concepto")
    p_add.add_argument("--name", required=True)
    p_add.add_argument("--kind", required=True)
    p_add.add_argument("--summary", default="")
    p_add.set_defaults(func=_cmd_concept_add)

    p_list = csub.add_parser("list", parents=[db_parser], help="lista conceptos")
    p_list.set_defaults(func=_cmd_concept_list)

    p_search = csub.add_parser("search", parents=[db_parser], help="busca conceptos")
    p_search.add_argument("query")
    p_search.set_defaults(func=_cmd_concept_search)

    p_link = csub.add_parser("link", parents=[db_parser], help="une dos conceptos")
    p_link.add_argument("--from", dest="from_name", required=True)
    p_link.add_argument("--to", dest="to_name", required=True)
    p_link.add_argument("--type", required=True)
    p_link.set_defaults(func=_cmd_concept_link)

    p_map = sub.add_parser("map", help="mapa mental")
    msub = p_map.add_subparsers(dest="map_command", required=True)
    p_export = msub.add_parser(
        "export", parents=[db_parser], help="exporta el mapa mental a Markdown"
    )
    p_export.add_argument("--out", default=DEFAULT_MAP)
    p_export.set_defaults(func=_cmd_map_export)

    p_apk = sub.add_parser("apk", help="análisis de APKs")
    asub = p_apk.add_subparsers(dest="apk_command", required=True)
    p_fp = asub.add_parser("fingerprint", help="huella del APK (frameworks, ofuscación)")
    p_fp.add_argument("apk")
    p_fp.set_defaults(func=_cmd_apk_fingerprint)
    p_apis = asub.add_parser("apis", help="URLs, endpoints y manifiesto del APK")
    p_apis.add_argument("apk")
    p_apis.add_argument("--md", default=None)
    p_apis.set_defaults(func=_cmd_apk_apis)

    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
