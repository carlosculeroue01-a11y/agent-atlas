"""Tests for atlas.apk — APK analysis written from scratch (TDD slice 2).

The fixture APKs are built by hand in this file: a minimal binary
AndroidManifest.xml (AXML, UTF-16 string pool) and a fake classes.dex.
No real APK is needed and nothing is copied from any other tool.
"""
import os
import stat
import struct
import tempfile
import unittest
import zipfile

from atlas.apk import analyze_apk, fingerprint_apk, to_markdown

ANDROID_NS = "http://schemas.android.com/apk/res/android"


# ---------------------------------------------------------------------------
# Fixture builders: minimal binary AndroidManifest.xml (AXML)
# ---------------------------------------------------------------------------

def _utf16_string_pool(strings):
    """String-pool chunk (type 0x0001), UTF-16 strings, no styles."""
    offsets = []
    data = b""
    for s in strings:
        offsets.append(len(data))
        data += struct.pack("<H", len(s)) + s.encode("utf-16-le") + struct.pack("<H", 0)
    header_size = 28
    strings_start = header_size + 4 * len(strings)
    total = strings_start + len(data)
    pad = (-total) % 4
    chunk = struct.pack("<HHI", 0x0001, header_size, total + pad)
    chunk += struct.pack("<IIIII", len(strings), 0, 0, strings_start, 0)
    chunk += b"".join(struct.pack("<I", o) for o in offsets)
    chunk += data + b"\x00" * pad
    return chunk


def _attr(ns_idx, name_idx, value_idx):
    """Attribute with a string typed value (dataType 0x03)."""
    return struct.pack("<III", ns_idx, name_idx, 0xFFFFFFFF) + struct.pack(
        "<HBBI", 8, 0, 0x03, value_idx
    )


def _attr_bool(ns_idx, name_idx, value):
    """Attribute with a boolean typed value (dataType 0x12)."""
    return struct.pack("<III", ns_idx, name_idx, 0xFFFFFFFF) + struct.pack(
        "<HBBI", 8, 0, 0x12, 0xFFFFFFFF if value else 0
    )


def _start_element(ns_idx, name_idx, attrs):
    body = struct.pack("<II", 0, 0xFFFFFFFF)
    ns = 0xFFFFFFFF if ns_idx is None else ns_idx
    body += struct.pack("<II", ns, name_idx)
    body += struct.pack("<HHHHHH", 20, 20, len(attrs), 0, 0, 0)
    body += b"".join(attrs)
    return struct.pack("<HHI", 0x0102, 16, 8 + len(body)) + body


def _end_element(ns_idx, name_idx):
    body = struct.pack("<II", 0, 0xFFFFFFFF)
    ns = 0xFFFFFFFF if ns_idx is None else ns_idx
    body += struct.pack("<II", ns, name_idx)
    return struct.pack("<HHI", 0x0103, 16, 24) + body


def _ns_chunk(chunk_type, prefix_idx, uri_idx):
    body = struct.pack("<II", 0, 0xFFFFFFFF) + struct.pack("<II", prefix_idx, uri_idx)
    return struct.pack("<HHI", chunk_type, 16, 24) + body


def build_manifest_axml():
    """Binary manifest: package com.example.test, 2 permissions,
    application with one exported activity and one service."""
    strings = [
        ANDROID_NS,  # 0
        "android",  # 1
        "manifest",  # 2
        "package",  # 3
        "com.example.test",  # 4
        "uses-permission",  # 5
        "name",  # 6
        "android.permission.INTERNET",  # 7
        "android.permission.ACCESS_FINE_LOCATION",  # 8
        "application",  # 9
        "label",  # 10
        "Test",  # 11
        "activity",  # 12
        ".MainActivity",  # 13
        "exported",  # 14
        "service",  # 15
        ".SyncService",  # 16
    ]
    pool = _utf16_string_pool(strings)
    chunks = _ns_chunk(0x0100, 1, 0)
    chunks += _start_element(None, 2, [_attr(0xFFFFFFFF, 3, 4)])
    chunks += _start_element(None, 5, [_attr(0, 6, 7)])
    chunks += _end_element(None, 5)
    chunks += _start_element(None, 5, [_attr(0, 6, 8)])
    chunks += _end_element(None, 5)
    chunks += _start_element(None, 9, [_attr(0, 10, 11)])
    chunks += _start_element(
        None, 12, [_attr(0, 6, 13), _attr_bool(0, 14, True)]
    )
    chunks += _end_element(None, 12)
    chunks += _start_element(None, 15, [_attr(0, 6, 16)])
    chunks += _end_element(None, 15)
    chunks += _end_element(None, 9)
    chunks += _end_element(None, 2)
    chunks += _ns_chunk(0x0101, 1, 0)
    total = 8 + len(pool) + len(chunks)
    return struct.pack("<HHI", 0x0003, 8, total) + pool + chunks


def build_fake_dex(extra_strings=()):
    """Fake classes.dex: valid dex magic + printable strings embedded."""
    strings = [
        "https://api.ejemplo.com/v1/users",
        "http://viejo.ejemplo.com/ping",
        "/api/login",
        "/v2/perfil",
        "kotlin/jvm/internal/Intrinsics",
        "La/a/a;",
        "com/example/test/MainActivity",
    ] + list(extra_strings)
    body = b"dex\n035\x00" + b"\x00" * 100
    for s in strings:
        body += s.encode("ascii") + b"\x00"
    return body


def build_apk(path, manifest=None, dex=True, extra_entries=None):
    with zipfile.ZipFile(path, "w") as zf:
        if manifest is not None:
            zf.writestr("AndroidManifest.xml", manifest)
        if dex:
            zf.writestr("classes.dex", build_fake_dex())
        for name, data in (extra_entries or {}).items():
            zf.writestr(name, data)


class ApkTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.apk = os.path.join(self.tmp.name, "test.apk")

    def tearDown(self):
        self.tmp.cleanup()


class TestManifest(ApkTestBase):
    def test_permissions_and_components_from_binary_manifest(self):
        build_apk(self.apk, manifest=build_manifest_axml())
        report = analyze_apk(self.apk)
        self.assertEqual(report["package"], "com.example.test")
        self.assertEqual(
            report["permissions"],
            [
                "android.permission.INTERNET",
                "android.permission.ACCESS_FINE_LOCATION",
            ],
        )
        by_type = {c["type"]: c for c in report["components"]}
        self.assertEqual(by_type["activity"]["name"], ".MainActivity")
        self.assertTrue(by_type["activity"]["exported"])
        self.assertEqual(by_type["service"]["name"], ".SyncService")
        self.assertIsNone(by_type["service"]["exported"])

    def test_plain_xml_manifest_fallback(self):
        xml = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<manifest xmlns:android="http://schemas.android.com/apk/res/android"'
            ' package="com.texto.app">'
            '<uses-permission android:name="android.permission.CAMERA" />'
            "</manifest>"
        )
        build_apk(self.apk, manifest=xml.encode("utf-8"), dex=False)
        report = analyze_apk(self.apk)
        self.assertEqual(report["package"], "com.texto.app")
        self.assertEqual(report["permissions"], ["android.permission.CAMERA"])

    def test_missing_manifest_is_graceful(self):
        build_apk(self.apk, manifest=None, dex=False)
        report = analyze_apk(self.apk)
        self.assertIsNone(report["package"])
        self.assertEqual(report["permissions"], [])
        self.assertEqual(report["components"], [])

    def test_not_a_zip_raises_value_error(self):
        with open(self.apk, "wb") as fh:
            fh.write(b"esto no es un apk")
        with self.assertRaises(ValueError):
            analyze_apk(self.apk)


class TestFingerprint(ApkTestBase):
    def test_detects_flutter_by_lib(self):
        build_apk(
            self.apk,
            manifest=build_manifest_axml(),
            extra_entries={"lib/arm64-v8a/libflutter.so": b"\x7fELF"},
        )
        fp = fingerprint_apk(self.apk)
        self.assertTrue(fp["flutter"])
        self.assertFalse(fp["react_native"])

    def test_detects_react_native_by_bundle(self):
        build_apk(
            self.apk,
            manifest=build_manifest_axml(),
            extra_entries={"assets/index.android.bundle": b"bundle"},
        )
        self.assertTrue(fingerprint_apk(self.apk)["react_native"])

    def test_detects_kotlin_and_obfuscation(self):
        build_apk(
            self.apk,
            manifest=build_manifest_axml(),
            extra_entries={"META-INF/app.kotlin_module": b""},
        )
        fp = fingerprint_apk(self.apk)
        self.assertTrue(fp["kotlin"])
        self.assertTrue(fp["obfuscated"])
        self.assertGreaterEqual(fp["obfuscation_markers"], 1)

    def test_plain_apk_is_native_no_obfuscation(self):
        with zipfile.ZipFile(self.apk, "w") as zf:
            zf.writestr("AndroidManifest.xml", build_manifest_axml())
            zf.writestr(
                "classes.dex",
                b"dex\n035\x00" + b"\x00" * 50 + b"com/example/clean/App\x00",
            )
        fp = fingerprint_apk(self.apk)
        self.assertFalse(fp["flutter"])
        self.assertFalse(fp["react_native"])
        self.assertFalse(fp["kotlin"])
        self.assertFalse(fp["obfuscated"])


class TestUrlsAndReport(ApkTestBase):
    def test_extracts_urls_and_endpoints(self):
        build_apk(self.apk, manifest=build_manifest_axml())
        report = analyze_apk(self.apk)
        self.assertIn("https://api.ejemplo.com/v1/users", report["urls"])
        self.assertIn("http://viejo.ejemplo.com/ping", report["urls"])
        self.assertIn("/api/login", report["endpoints"])
        self.assertIn("/v2/perfil", report["endpoints"])

    def test_endpoints_reject_binary_garbage(self):
        # Regresión (APK real 2026-12-04): cadenas binarias como '/...' o
        # '/7.87' pasaban el regex y ensuciaban el informe.
        from atlas.apk import extract_endpoints

        garbage = [
            "/...",
            "//--.",
            "/7.87",
            "/K.-",
            "/api/login",
            "/v2/perfil",
            "/chat/completions",
            # Rutas de archivos fuente y del sistema dentro del dex, no APIs:
            "/androidx/compose/Foo.kt",
            "/data/misc/profiles/cur/0",
            "/proc/self/fd/",
            # Rutas de clase (terminan en nombre de clase CamelCase), no APIs:
            "/kotlin/collections/CollectionsKt__CollectionsKt",
            "/androidx/compose/ui/AndroidComposeView",
            # Nombre de clase con puntos y barra inicial (APK real):
            "/androidx.compose.ui.platform.AndroidComposeView",
        ]
        self.assertEqual(
            extract_endpoints(garbage),
            ["/api/login", "/chat/completions", "/v2/perfil"],
        )

    def test_urls_exclude_namespace_uris(self):
        from atlas.apk import extract_urls

        strings = [
            "http://schemas.android.com/apk/res/android",
            "http://www.w3.org/2000/svg",
            "https://api.ejemplo.com/v1/users",
        ]
        self.assertEqual(extract_urls(strings), ["https://api.ejemplo.com/v1/users"])

    def test_report_has_all_sections(self):
        build_apk(self.apk, manifest=build_manifest_axml())
        report = analyze_apk(self.apk)
        for key in (
            "file",
            "package",
            "permissions",
            "components",
            "urls",
            "endpoints",
            "fingerprint",
            "tools",
        ):
            self.assertIn(key, report)

    def test_markdown_report_contains_sections(self):
        build_apk(self.apk, manifest=build_manifest_axml())
        md = to_markdown(analyze_apk(self.apk))
        self.assertIn("# APK: com.example.test", md)
        self.assertIn("## Permisos", md)
        self.assertIn("android.permission.INTERNET", md)
        self.assertIn("## URLs", md)
        self.assertIn("https://api.ejemplo.com/v1/users", md)
        self.assertIn("## Huella", md)


class TestAaptFallback(ApkTestBase):
    def test_aapt_used_when_binary_manifest_unparseable(self):
        # Corrupt binary manifest + fake `aapt` on PATH printing xmltree.
        build_apk(self.apk, manifest=b"\x03\x00\x08\x00\xff\xff\xff\xff", dex=False)
        bindir = os.path.join(self.tmp.name, "bin")
        os.makedirs(bindir)
        script = os.path.join(bindir, "aapt")
        xmltree = (
            'N: android=http://schemas.android.com/apk/res/android\n'
            'E: manifest (line=2)\n'
            '  A: package="com.rescate.app" (Raw: "com.rescate.app")\n'
            'E: uses-permission (line=3)\n'
            '  A: android:name(0x01010003)="android.permission.NFC" (Raw: "android.permission.NFC")\n'
        )
        with open(script, "w", encoding="utf-8") as fh:
            fh.write("#!/bin/sh\ncat <<'EOF'\n" + xmltree + "EOF\n")
        os.chmod(script, os.stat(script).st_mode | stat.S_IXUSR)
        old_path = os.environ.get("PATH", "")
        try:
            os.environ["PATH"] = bindir + os.pathsep + old_path
            report = analyze_apk(self.apk)
        finally:
            os.environ["PATH"] = old_path
        self.assertEqual(report["package"], "com.rescate.app")
        self.assertEqual(report["permissions"], ["android.permission.NFC"])


if __name__ == "__main__":
    unittest.main()
