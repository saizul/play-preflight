from __future__ import annotations

from pathlib import Path

import pytest
from conftest import FIXTURES, FLUTTER_SDK

from play_preflight.gradle import (
    collect_variables,
    find_block,
    flutter_defaults,
    parse_gradle,
    resolve_int,
    strip_comments,
)


def test_strip_comments_keeps_strings() -> None:
    src = 'a = "http://x" // c\n/* b = 1 */ c = 2'
    assert strip_comments(src) == 'a = "http://x" \n  c = 2'


def test_find_block_handles_nesting_and_braces_in_strings() -> None:
    src = 'android { defaultConfig { x = "}" } y = 1 }'
    assert find_block(src, "android") == ' defaultConfig { x = "}" } y = 1 '
    assert find_block(src, "missing") is None


def test_parse_kotlin_dsl() -> None:
    g = parse_gradle(FIXTURES / "flutter_ok/android/app/build.gradle.kts")
    assert g.dsl == "kotlin"
    assert g.application_id == "com.example.shop"
    assert g.namespace == "com.example.shop"
    assert g.target_sdk.raw == "36"
    assert g.compile_sdk.raw == "36"
    assert g.version_code.raw == "flutter.versionCode"
    assert g.release_signing == "release"
    assert "release" in g.signing_configs
    assert "key.properties" in g.keystore_properties


def test_parse_groovy_dsl_debug_signing() -> None:
    g = parse_gradle(FIXTURES / "flutter_bad/android/app/build.gradle")
    assert g.dsl == "groovy"
    assert g.target_sdk.raw == "34"
    assert g.compile_sdk.raw == "34"
    assert g.release_signing == "debug"
    assert g.release_debuggable is False


def test_parse_groovy_named_signing_and_debug_block_ignored() -> None:
    g = parse_gradle(FIXTURES / "android_groovy/app/build.gradle")
    assert g.release_signing == "upload"
    assert g.release_debuggable is False  # only the debug build type is debuggable
    assert g.target_sdk.raw == "rootProject.ext.targetSdkVersion"


@pytest.mark.parametrize(
    ("snippet", "expected"),
    [
        ('release { signingConfig = signingConfigs.getByName("release") }', "release"),
        ("release { signingConfig signingConfigs.upload }", "upload"),
        ("getByName(\"release\") { signingConfig = signingConfigs['prod'] }", "prod"),
        ("release { isDebuggable = true }", None),
    ],
)
def test_release_signing_shapes(tmp_path: Path, snippet: str, expected: str | None) -> None:
    f = tmp_path / "build.gradle.kts"
    f.write_text("android { buildTypes { " + snippet + " } }")
    g = parse_gradle(f)
    assert g.release_signing == expected
    assert g.release_block_found


def test_release_debuggable(tmp_path: Path) -> None:
    f = tmp_path / "build.gradle"
    f.write_text("android { buildTypes { release { debuggable true } } }")
    assert parse_gradle(f).release_debuggable


def test_resolve_int_variants() -> None:
    v = {"targetSdkVersion": "35", "VERSION_CODE": "7"}
    assert resolve_int("36", v, {}, None) == (36, "literal")
    assert resolve_int("rootProject.ext.targetSdkVersion", v, {}, None)[0] == 35
    assert resolve_int("VERSION_CODE.toInteger()", v, {}, None)[0] == 7
    assert resolve_int("flutter.versionCode", v, {}, 42) == (42, "pubspec.yaml version")
    assert resolve_int("flutter.targetSdkVersion", v, {"targetSdkVersion": 36}, None)[0] == 36
    value, how = resolve_int("flutter.targetSdkVersion", v, {}, None)
    assert value is None and "could not locate" in how
    assert resolve_int(None, v, {}, None) == (None, "not set")
    assert resolve_int("libs.versions.sdk.get()", v, {}, None)[0] is None


def test_collect_variables_from_ext_and_properties() -> None:
    v = collect_variables(
        FIXTURES / "android_groovy/build.gradle", FIXTURES / "android_groovy/gradle.properties"
    )
    assert v["targetSdkVersion"] == "35"
    assert v["compileSdkVersion"] == "36"
    assert v["VERSION_CODE"] == "7"


def test_flutter_defaults_from_sdk() -> None:
    d = flutter_defaults(FLUTTER_SDK)
    assert d["targetSdkVersion"] == 36
    assert d["compileSdkVersion"] == 36
    assert d["minSdkVersion"] == 24
    assert flutter_defaults(None) == {}
