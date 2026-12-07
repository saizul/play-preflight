"""Read the values play-preflight needs from build.gradle and build.gradle.kts.

This is not a Gradle evaluator. It understands the shapes that real Android and Flutter
projects use for SDK levels, version codes, signing configs and build types, and reports
anything it cannot resolve instead of guessing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

_STRING = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')


def strip_comments(src: str) -> str:
    """Remove // and /* */ comments while leaving string literals intact."""
    out: list[str] = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c in "\"'":
            m = _STRING.match(src, i)
            if m:
                out.append(m.group(0))
                i = m.end()
                continue
        if src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
            out.append(" ")
            continue
        out.append(c)
        i += 1
    return "".join(out)


def find_block(src: str, name: str) -> str | None:
    """Return the body of the first ``name { ... }`` block (``name`` may be dotted-free)."""
    for m in re.finditer(r"(?<![\w.])" + re.escape(name) + r"\s*(?:\([^)]*\))?\s*\{", src):
        body = _brace_body(src, m.end() - 1)
        if body is not None:
            return body
    return None


def find_named_block(src: str, name: str) -> str | None:
    """Find a named container entry: ``release {``, ``getByName("release") {``,
    ``create("release") {`` or ``named("release") {``."""
    pat = (
        r"(?<![\w.])(?:"
        + re.escape(name)
        + r"|(?:getByName|create|named|maybeCreate|register)\s*\(\s*[\"']"
        + re.escape(name)
        + r"[\"']\s*\))\s*\{"
    )
    for m in re.finditer(pat, src):
        body = _brace_body(src, m.end() - 1)
        if body is not None:
            return body
    return None


def _brace_body(src: str, open_idx: int) -> str | None:
    depth = 0
    i = open_idx
    while i < len(src):
        c = src[i]
        if c in "\"'":
            m = _STRING.match(src, i)
            if m:
                i = m.end()
                continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return src[open_idx + 1 : i]
        i += 1
    return None


def _assignment(body: str, *names: str) -> str | None:
    """Value of ``name value``, ``name = value`` or ``name(value)`` at statement level."""
    for name in names:
        m = re.search(
            r"(?<![\w.])" + re.escape(name) + r"(\s*=\s*|\s*\(\s*|[ \t]+)([^\n;]+)",
            body,
        )
        if m:
            value = m.group(2).strip()
            if m.group(1).strip() == "(" and value.endswith(")"):
                value = value[:-1].strip()
            return value
    return None


@dataclass
class GradleValue:
    raw: str | None
    value: int | None = None
    source: str = ""

    @property
    def found(self) -> bool:
        return self.raw is not None


@dataclass
class GradleInfo:
    path: Path
    dsl: str
    application_id: str | None = None
    namespace: str | None = None
    compile_sdk: GradleValue = field(default_factory=lambda: GradleValue(None))
    target_sdk: GradleValue = field(default_factory=lambda: GradleValue(None))
    min_sdk: GradleValue = field(default_factory=lambda: GradleValue(None))
    version_code: GradleValue = field(default_factory=lambda: GradleValue(None))
    version_name: str | None = None
    signing_configs: dict[str, str] = field(default_factory=dict)
    release_signing: str | None = None
    release_debuggable: bool = False
    release_block_found: bool = False
    keystore_properties: list[str] = field(default_factory=list)


def _unquote(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


def parse_gradle(path: Path) -> GradleInfo:
    src = strip_comments(path.read_text(encoding="utf-8", errors="replace"))
    info = GradleInfo(path=path, dsl="kotlin" if path.suffix == ".kts" else "groovy")
    android = find_block(src, "android") or ""
    default_config = find_block(android, "defaultConfig") or ""

    info.namespace = _unquote(_assignment(android, "namespace"))
    info.application_id = _unquote(_assignment(default_config, "applicationId"))
    info.compile_sdk = GradleValue(_assignment(android, "compileSdk", "compileSdkVersion"))
    info.target_sdk = GradleValue(_assignment(default_config, "targetSdk", "targetSdkVersion"))
    info.min_sdk = GradleValue(_assignment(default_config, "minSdk", "minSdkVersion"))
    info.version_code = GradleValue(_assignment(default_config, "versionCode"))
    info.version_name = _unquote(_assignment(default_config, "versionName"))

    signing = find_block(android, "signingConfigs") or ""
    for m in re.finditer(
        r"(?:(?:getByName|create|register|maybeCreate)\s*\(\s*[\"'](\w+)[\"']\s*\)|(?<![\w.])(\w+))\s*\{",
        signing,
    ):
        name = m.group(1) or m.group(2)
        body = _brace_body(signing, m.end() - 1)
        if body is not None and name:
            info.signing_configs.setdefault(name, body)

    info.keystore_properties = re.findall(r"[\"']([\w.\-/]*key[\w.\-]*\.properties)[\"']", src)

    build_types = find_block(android, "buildTypes") or ""
    release = find_named_block(build_types, "release")
    if release is not None:
        info.release_block_found = True
        sc = _assignment(release, "signingConfig")
        if sc:
            sm = re.search(
                r"signingConfigs\s*(?:\.\s*getByName\s*\(\s*[\"'](\w+)[\"']\s*\)|\.\s*(\w+)|\[\s*[\"'](\w+)[\"']\s*\])",
                sc,
            )
            info.release_signing = (sm.group(1) or sm.group(2) or sm.group(3)) if sm else sc
        dbg = _assignment(release, "isDebuggable", "debuggable")
        info.release_debuggable = (dbg or "").strip() == "true"
    return info


_INT = re.compile(r"^\d+$")


def resolve_int(
    raw: str | None, variables: dict[str, str], flutter: dict[str, int], pubspec_code: int | None
) -> tuple[int | None, str]:
    """Resolve a Gradle expression to an integer. Returns (value, how)."""
    if raw is None:
        return None, "not set"
    expr = raw.strip()
    expr = re.sub(r"\.(?:toInteger|toInt)\(\)$", "", expr)
    expr = re.sub(r"^Integer\.parseInt\((.*)\)$", r"\1", expr)
    expr = _unquote(expr) or expr
    if _INT.match(expr):
        return int(expr), "literal"
    m = re.match(r"^flutter\.(\w+)$", expr)
    if m:
        key = m.group(1)
        if key == "versionCode" and pubspec_code is not None:
            return pubspec_code, "pubspec.yaml version"
        if key in flutter:
            return flutter[key], "Flutter SDK default"
        return None, f"Flutter SDK default `{expr}` (could not locate the Flutter SDK)"
    m = re.match(
        r"^(?:rootProject\.ext\.|project\.ext\.|ext\.|rootProject\.extra\[\"|extra\[\")?(\w+)(?:\"\])?(?:\s+as\s+Int)?$",
        expr,
    )
    if m and m.group(1) in variables:
        return resolve_int(variables[m.group(1)], {}, flutter, pubspec_code)[0], (
            f"variable `{m.group(1)}`"
        )
    m = re.search(r"getProperty\([\"']([\w.]+)[\"']\)|\[[\"']([\w.]+)[\"']\]", expr)
    if m:
        key = m.group(1) or m.group(2)
        if key in variables:
            return resolve_int(variables[key], {}, flutter, pubspec_code)[0], f"property `{key}`"
        if key == "flutter.versionCode" and pubspec_code is not None:
            return pubspec_code, "pubspec.yaml version"
    return None, f"expression `{expr}`"


def collect_variables(*files: Path) -> dict[str, str]:
    """Gather ``name = value`` pairs from root build files, gradle.properties and
    local.properties so that ``rootProject.ext.targetSdkVersion`` style values resolve."""
    out: dict[str, str] = {}
    for f in files:
        if not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        if f.suffix == ".properties":
            for line in text.splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    out.setdefault(k.strip(), v.strip())
            continue
        text = strip_comments(text)
        for m in re.finditer(
            r"(?:(?:val|var|def)\s+|ext\.|extra\[\")?(\w+)(?:\"\])?\s*(?::\s*Int\s*)?=\s*([^\n;,]+)",
            text,
        ):
            out.setdefault(m.group(1), m.group(2).strip())
        for m in re.finditer(r"^\s*(\w+)\s*:\s*(\d+)\s*,?\s*$", text, re.MULTILINE):
            out.setdefault(m.group(1), m.group(2))
    return out


FLUTTER_GRADLE_FILES = (
    "packages/flutter_tools/gradle/src/main/kotlin/FlutterExtension.kt",
    "packages/flutter_tools/gradle/src/main/groovy/flutter.groovy",
    "packages/flutter_tools/gradle/flutter.gradle",
)


def flutter_defaults(sdk: Path | None) -> dict[str, int]:
    """Read compile/target/min SDK defaults from a Flutter SDK checkout."""
    if sdk is None:
        return {}
    out: dict[str, int] = {}
    for rel in FLUTTER_GRADLE_FILES:
        f = sdk / rel
        if not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        for key in ("compileSdkVersion", "targetSdkVersion", "minSdkVersion", "ndkVersion"):
            m = re.search(
                r"(?:val|var|static\s+int|int|static\s+final\s+int)\s+"
                + key
                + r"\s*(?::\s*Int)?\s*=\s*(\d+)\b",
                text,
            )
            if m:
                out.setdefault(key, int(m.group(1)))
        if out:
            break
    return out
