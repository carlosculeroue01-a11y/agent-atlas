"""Análisis de APKs escrito desde cero (solo stdlib).

Qué hace:
- Abre el APK como ZIP y lee AndroidManifest.xml (binario AXML o texto).
- Huella (fingerprint): detecta Flutter / React Native / Kotlin y heurística
  de ofuscación (descriptores de clase de una sola letra, estilo R8).
- Extrae URLs y endpoints con regex sobre las cadenas de classes*.dex
  (pase básico, sin descompilador).
- Si el manifiesto binario no se puede parsear y existe `aapt`, usa
  `aapt dump xmltree` como respaldo. Si existe `jadx` se reporta en
  `tools` (la descompilación completa es un paso posterior).

Inspiración (conceptos, no código): el workflow de
android-reverse-engineering-skill — fingerprint (Phase 0) primero,
después extraer APIs — adaptado aquí a stdlib y sin descompilador.
"""

import os
import re
import shutil
import struct
import subprocess
import zipfile
import xml.etree.ElementTree as ET

ANDROID_NS_URI = "http://schemas.android.com/apk/res/android"
COMPONENT_TYPES = {"activity", "service", "receiver", "provider", "activity-alias"}

# Tipos de valor tipado (Res_value.dataType)
_TYPE_STRING = 0x03
_TYPE_INT_DEC = 0x10
_TYPE_INT_HEX = 0x11
_TYPE_INT_BOOLEAN = 0x12
_TYPE_REFERENCE = 0x01

_URL_RE = re.compile(r"https?://[^\s\"'<>\\]+")
_ENDPOINT_RE = re.compile(r"^/[\w\-./]+$")
_OBFUSCATED_RE = re.compile(r"L[a-z](/[a-z]){1,3};")
_PRINTABLE_RE = re.compile(rb"[\x20-\x7e]{4,}")


def detect_tools():
    """Herramientas externas opcionales presentes en el sistema."""
    return {
        "aapt": bool(shutil.which("aapt") or shutil.which("aapt2")),
        "jadx": bool(shutil.which("jadx")),
    }


# ---------------------------------------------------------------------------
# Parser de AndroidManifest.xml binario (AXML)
# ---------------------------------------------------------------------------

def _read_utf16_len(data, pos):
    first = struct.unpack_from("<H", data, pos)[0]
    pos += 2
    if first & 0x8000:
        second = struct.unpack_from("<H", data, pos)[0]
        pos += 2
        return ((first & 0x7FFF) << 16) | second, pos
    return first, pos


def _read_utf8_len(data, pos):
    first = data[pos]
    pos += 1
    if first & 0x80:
        second = data[pos]
        pos += 1
        return ((first & 0x7F) << 8) | second, pos
    return first, pos


def _parse_string_pool(data, start, size):
    """Parsea un chunk string-pool (tipo 0x0001) y devuelve [str, ...]."""
    if size < 28:
        raise ValueError("string-pool corrupto: tamaño < 28")
    count, _styles, flags, strings_start, _styles_start = struct.unpack_from(
        "<IIIII", data, start + 8
    )
    utf8 = bool(flags & 0x100)
    offsets = [
        struct.unpack_from("<I", data, start + 28 + 4 * i)[0] for i in range(count)
    ]
    strings = []
    for off in offsets:
        pos = start + strings_start + off
        if utf8:
            _utf16_len, pos = _read_utf8_len(data, pos)
            byte_len, pos = _read_utf8_len(data, pos)
            strings.append(data[pos : pos + byte_len].decode("utf-8", "replace"))
        else:
            char_len, pos = _read_utf16_len(data, pos)
            raw = data[pos : pos + char_len * 2]
            strings.append(raw.decode("utf-16-le", "replace"))
    return strings


def _typed_value(pool, raw_value, data_type, data):
    if data_type == _TYPE_STRING:
        return pool[data] if 0 <= data < len(pool) else ""
    if data_type == _TYPE_INT_BOOLEAN:
        return bool(data)
    if data_type == _TYPE_INT_HEX:
        return hex(data)
    if data_type == _TYPE_INT_DEC:
        return str(data)
    if data_type == _TYPE_REFERENCE:
        return f"@{data:#x}"
    if raw_value != 0xFFFFFFFF:
        return pool[raw_value] if 0 <= raw_value < len(pool) else ""
    return str(data)


def _parse_binary_manifest(data):
    """Parsea un AndroidManifest.xml binario. Devuelve el nodo raíz.

    Nodo: {"name": str, "attrs": {nombre_local: valor}, "children": [...]}.
    """
    if len(data) < 8 or struct.unpack_from("<H", data, 0)[0] != 0x0003:
        raise ValueError("no es un AndroidManifest.xml binario (magic 0x0003)")
    pool = []
    root = None
    stack = []
    pos = 8
    while pos + 8 <= len(data):
        chunk_type, _header_size, chunk_size = struct.unpack_from("<HHI", data, pos)
        if chunk_size < 8 or pos + chunk_size > len(data):
            raise ValueError(f"chunk corrupto en offset {pos}: size={chunk_size}")
        if chunk_type == 0x0001:  # string pool
            pool = _parse_string_pool(data, pos, chunk_size)
        elif chunk_type == 0x0102:  # start element
            ns, name_idx = struct.unpack_from("<II", data, pos + 16)
            attr_start, attr_size, attr_count = struct.unpack_from(
                "<HHH", data, pos + 24
            )
            if attr_size < 20:
                raise ValueError("atributo corrupto: attributeSize < 20")
            attrs = {}
            base = pos + 16 + attr_start
            for i in range(attr_count):
                off = base + i * attr_size
                a_ns, a_name, raw = struct.unpack_from("<III", data, off)
                _vsize, _res0, data_type, value = struct.unpack_from(
                    "<HBBI", data, off + 12
                )
                key = pool[a_name] if 0 <= a_name < len(pool) else f"attr{i}"
                attrs[key] = _typed_value(pool, raw, data_type, value)
            node = {
                "name": pool[name_idx] if 0 <= name_idx < len(pool) else "?",
                "attrs": attrs,
                "children": [],
            }
            if stack:
                stack[-1]["children"].append(node)
            else:
                root = node
            stack.append(node)
        elif chunk_type == 0x0103:  # end element
            if stack:
                stack.pop()
        # 0x0100/0x0101 namespaces, 0x0104 texto, 0x0180 mapa: se saltan.
        pos += chunk_size
    if root is None:
        raise ValueError("manifiesto binario sin elemento raíz")
    return root


def _et_to_node(element):
    def local(tag):
        return tag.rsplit("}", 1)[-1] if "}" in tag else tag

    return {
        "name": local(element.tag),
        "attrs": {local(k): v for k, v in element.attrib.items()},
        "children": [_et_to_node(child) for child in element],
    }


def _parse_text_manifest(data):
    try:
        return _et_to_node(ET.fromstring(data.decode("utf-8")))
    except ET.ParseError as exc:
        raise ValueError(f"manifiesto XML inválido: {exc}") from exc


def _parse_aapt_xmltree(text):
    """Parsea la salida de `aapt dump xmltree` a nodos planos."""
    element_re = re.compile(r"^E:\s+(\S+)")
    attr_re = re.compile(
        r"^\s*A:\s+(?:android:)?([\w.:]+)(?:\(0x[0-9a-fA-F]+\))?=\"([^\"]*)\""
    )
    elements = []
    current = None
    for line in text.splitlines():
        m = element_re.match(line)
        if m:
            current = {"name": m.group(1), "attrs": {}, "children": []}
            elements.append(current)
            continue
        m = attr_re.match(line)
        if m and current is not None:
            current["attrs"][m.group(1)] = m.group(2)
    if not elements:
        raise ValueError("aapt no devolvió elementos")
    root = elements[0]
    root["children"] = elements[1:]
    return root


def _run_aapt(apk_path):
    """Respaldo: `aapt dump xmltree` sobre el manifiesto."""
    if shutil.which("aapt"):
        cmd = ["aapt", "dump", "xmltree", apk_path, "AndroidManifest.xml"]
    elif shutil.which("aapt2"):
        cmd = ["aapt2", "dump", "xmltree", apk_path, "--file", "AndroidManifest.xml"]
    else:
        raise ValueError("aapt no está instalado")
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise ValueError(f"aapt falló: {proc.stderr.strip()[:200]}")
    return _parse_aapt_xmltree(proc.stdout)


def _manifest_root(apk_path, zf):
    """Lee el manifiesto: binario stdlib -> texto -> aapt -> None."""
    try:
        raw = zf.read("AndroidManifest.xml")
    except KeyError:
        return None
    if raw[:1] == b"<":
        return _parse_text_manifest(raw)
    try:
        return _parse_binary_manifest(raw)
    except ValueError:
        # Último recurso: herramienta externa.
        return _run_aapt(apk_path)


# ---------------------------------------------------------------------------
# Cadenas DEX, URLs y endpoints
# ---------------------------------------------------------------------------

def _dex_strings(zf):
    strings = []
    for name in zf.namelist():
        base = os.path.basename(name)
        if base.startswith("classes") and base.endswith(".dex"):
            data = zf.read(name)
            for match in _PRINTABLE_RE.finditer(data):
                strings.append(match.group(0).decode("ascii"))
    return strings


# URIs de espacios de nombres: constantes presentes en casi cualquier APK,
# no son endpoints reales.
_NAMESPACE_URLS = ("schemas.android.com", "www.w3.org")


def extract_urls(strings):
    found = []
    for s in strings:
        for url in _URL_RE.findall(s):
            cleaned = url.rstrip(".,;)")
            if any(host in cleaned for host in _NAMESPACE_URLS):
                continue
            if cleaned not in found:
                found.append(cleaned)
    return sorted(found)


def extract_endpoints(strings):
    """Rutas tipo /api/login. Regla estricta: empieza por /letra, tiene al
    menos 2 minúsculas y un segundo '/' o un '.', para no tragar basura
    binaria como '/...' o '/7.87'. Se excluyen rutas de archivos fuente
    (.kt, .java...) y del sistema (/data/, /proc/...)."""
    found = []
    for s in strings:
        if not _ENDPOINT_RE.match(s) or len(s) < 4:
            continue
        if not s[1].isalpha():
            continue
        rest = s[1:]
        if sum(1 for c in rest if c.islower()) < 2:
            continue
        if "/" not in rest and "." not in rest:
            continue
        if s.endswith((".kt", ".java", ".class", ".xml", ".so", ".dex")):
            continue
        if s.startswith(("/data/", "/proc/", "/sys/", "/system/", "/dev/")):
            continue
        # Rutas de clase (terminan en nombre CamelCase o con __): no son APIs.
        # El último token se separa por '/' y por '.': las clases van con
        # puntos ('/androidx.compose.ui.AndroidComposeView').
        last = re.split(r"[/.]", s)[-1]
        if "__" in s or (last and last[0].isupper()):
            continue
        if s not in found:
            found.append(s)
    return sorted(found)


# ---------------------------------------------------------------------------
# Fingerprint y análisis completo
# ---------------------------------------------------------------------------

def fingerprint_apk(apk_path):
    """Huella del APK: frameworks, Kotlin, ofuscación."""
    try:
        zf = zipfile.ZipFile(apk_path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ValueError(f"no es un APK válido (ZIP): {exc}") from exc
    with zf:
        names = zf.namelist()
        strings = _dex_strings(zf)
    flutter = any("libflutter.so" in n or "flutter_assets" in n for n in names)
    react_native = any(
        "libreactnativejni.so" in n or "index.android.bundle" in n for n in names
    )
    kotlin = any(n.endswith(".kotlin_module") for n in names) or any(
        "kotlin/" in s or s.startswith("Lkotlin/") for s in strings
    )
    if not react_native:
        react_native = any("com/facebook/react" in s for s in strings)
    markers = sum(len(_OBFUSCATED_RE.findall(s)) for s in strings)
    return {
        "flutter": flutter,
        "react_native": react_native,
        "kotlin": kotlin,
        "obfuscated": markers > 0,
        "obfuscation_markers": markers,
    }


def _walk(node):
    yield node
    for child in node.get("children", []):
        yield from _walk(child)


def _as_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        if value.lower() == "true":
            return True
        if value.lower() == "false":
            return False
    return None


def analyze_apk(apk_path):
    """Análisis completo de un APK. Devuelve un dict estructurado."""
    try:
        zf = zipfile.ZipFile(apk_path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ValueError(f"no es un APK válido (ZIP): {exc}") from exc
    with zf:
        root = _manifest_root(apk_path, zf)
        strings = _dex_strings(zf)
    package = None
    permissions = []
    components = []
    if root is not None:
        package = root["attrs"].get("package")
        for node in _walk(root):
            if node["name"] == "uses-permission" and "name" in node["attrs"]:
                permissions.append(node["attrs"]["name"])
            elif node["name"] in COMPONENT_TYPES:
                components.append(
                    {
                        "type": node["name"],
                        "name": node["attrs"].get("name"),
                        "exported": _as_bool(node["attrs"].get("exported")),
                    }
                )
    return {
        "file": os.path.basename(apk_path),
        "package": package,
        "permissions": permissions,
        "components": components,
        "urls": extract_urls(strings),
        "endpoints": extract_endpoints(strings),
        "fingerprint": fingerprint_apk(apk_path),
        "tools": detect_tools(),
    }


def to_markdown(report):
    """Informe Markdown del análisis."""
    fp = report["fingerprint"]
    lines = [f"# APK: {report['package'] or report['file']}", ""]
    lines.append(f"Archivo: `{report['file']}`")
    lines.append("")
    lines.append("## Huella")
    lines.append("")
    lines.append(f"- Flutter: {'sí' if fp['flutter'] else 'no'}")
    lines.append(f"- React Native: {'sí' if fp['react_native'] else 'no'}")
    lines.append(f"- Kotlin: {'sí' if fp['kotlin'] else 'no'}")
    lines.append(f"- Ofuscado: {'sí' if fp['obfuscated'] else 'no'}"
                 f" ({fp['obfuscation_markers']} marcadores)")
    lines.append("")
    lines.append("## Permisos")
    lines.append("")
    for perm in report["permissions"]:
        lines.append(f"- `{perm}`")
    if not report["permissions"]:
        lines.append("- (ninguno)")
    lines.append("")
    lines.append("## Componentes")
    lines.append("")
    for comp in report["components"]:
        exported = comp["exported"]
        exp = "exported" if exported else ("no exported" if exported is False else "")
        lines.append(f"- {comp['type']}: `{comp['name']}` {exp}".rstrip())
    if not report["components"]:
        lines.append("- (ninguno)")
    lines.append("")
    lines.append("## URLs")
    lines.append("")
    for url in report["urls"]:
        lines.append(f"- `{url}`")
    if not report["urls"]:
        lines.append("- (ninguna)")
    lines.append("")
    lines.append("## Endpoints")
    lines.append("")
    for ep in report["endpoints"]:
        lines.append(f"- `{ep}`")
    if not report["endpoints"]:
        lines.append("- (ninguno)")
    lines.append("")
    return "\n".join(lines)
