"""Locate the files of a Flutter or Android project and load play-preflight.json."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .policy import DEFAULT_MIN_TARGET_SDK

CONFIG_NAMES = ("play-preflight.json", ".play-preflight.json")


class ProjectError(Exception):
    """The path is not a project play-preflight understands."""


@dataclass
class Config:
    path: Path | None = None
    min_target_sdk: int = DEFAULT_MIN_TARGET_SDK
    min_compile_sdk: int | None = None
    last_version_code: int | None = None
    privacy_policy_url: str | None = None
    account_deletion_url: str | None = None
    has_accounts: bool | None = None
    declared: list[str] = field(default_factory=list)
    ignore: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def compile_minimum(self) -> int:
        return self.min_compile_sdk or self.min_target_sdk


def load_config(path: Path | None) -> Config:
    if path is None:
        return Config()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProjectError(f"cannot read config {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ProjectError(f"{path}: expected a JSON object")

    def opt_int(key: str) -> int | None:
        v = data.get(key)
        if v is None:
            return None
        if isinstance(v, bool) or not isinstance(v, int):
            raise ProjectError(f"{path}: `{key}` must be an integer")
        return v

    def str_list(key: str) -> list[str]:
        v = data.get(key, [])
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise ProjectError(f"{path}: `{key}` must be a list of strings")
        return list(v)

    has_accounts = data.get("has_accounts")
    if has_accounts is not None and not isinstance(has_accounts, bool):
        raise ProjectError(f"{path}: `has_accounts` must be true or false")
    return Config(
        path=path,
        min_target_sdk=opt_int("min_target_sdk") or DEFAULT_MIN_TARGET_SDK,
        min_compile_sdk=opt_int("min_compile_sdk"),
        last_version_code=opt_int("last_version_code"),
        privacy_policy_url=data.get("privacy_policy_url") or None,
        account_deletion_url=data.get("account_deletion_url") or None,
        has_accounts=has_accounts,
        declared=[_full_permission(p) for p in str_list("declared_permissions")],
        ignore=str_list("ignore"),
        raw=data,
    )


def _full_permission(p: str) -> str:
    """`QUERY_ALL_PACKAGES` -> full name; declaration keys like `foreground-service` stay."""
    return "android.permission." + p if p.isupper() and "." not in p else p


@dataclass
class Project:
    root: Path
    kind: str  # "flutter" or "android"
    app_dir: Path
    gradle_file: Path | None
    manifest: Path | None
    pubspec: Path | None
    root_gradle_files: list[Path]
    properties_files: list[Path]
    config_path: Path | None
    flutter_sdk: Path | None


def discover(root: Path, config: Path | None = None, flutter_sdk: Path | None = None) -> Project:
    root = root.resolve()
    if not root.is_dir():
        raise ProjectError(f"{root} is not a directory")
    pubspec = root / "pubspec.yaml"
    if pubspec.is_file() and (root / "android").is_dir():
        kind, android_root = "flutter", root / "android"
    elif (root / "app").is_dir():
        kind, android_root = "android", root
        pubspec = root / "__none__"
    elif root.name == "android" and (root / "app").is_dir():
        kind, android_root = "android", root
    else:
        raise ProjectError(
            f"{root}: no Flutter project (pubspec.yaml + android/) or Android project (app/) found"
        )
    app_dir = android_root / "app"
    gradle = next(
        (p for p in (app_dir / "build.gradle.kts", app_dir / "build.gradle") if p.is_file()), None
    )
    manifest = app_dir / "src" / "main" / "AndroidManifest.xml"
    if config is None:
        config = next((root / n for n in CONFIG_NAMES if (root / n).is_file()), None)
    props = [android_root / "local.properties", android_root / "gradle.properties"]
    if flutter_sdk is None:
        flutter_sdk = _flutter_sdk_from(android_root / "local.properties")
    return Project(
        root=root,
        kind=kind,
        app_dir=app_dir,
        gradle_file=gradle,
        manifest=manifest if manifest.is_file() else None,
        pubspec=pubspec if pubspec.is_file() else None,
        root_gradle_files=[
            p
            for p in (android_root / "build.gradle.kts", android_root / "build.gradle")
            if p.is_file()
        ],
        properties_files=[p for p in props if p.is_file()],
        config_path=config,
        flutter_sdk=flutter_sdk,
    )


def _flutter_sdk_from(local_properties: Path) -> Path | None:
    env = os.environ.get("FLUTTER_ROOT")
    if env and Path(env).is_dir():
        return Path(env)
    if local_properties.is_file():
        for line in local_properties.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("flutter.sdk="):
                p = Path(line.split("=", 1)[1].strip().replace("\\:", ":").replace("\\\\", "\\"))
                if p.is_dir():
                    return p
    return None


@dataclass
class Pubspec:
    name: str | None
    version_name: str | None
    version_code: int | None


def read_pubspec(path: Path) -> Pubspec:
    """Read name and version from pubspec.yaml without a YAML library (top-level keys only)."""
    name = version = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^(name|version)\s*:\s*['\"]?([^'\"#\s]+)", line)
        if m:
            if m.group(1) == "name":
                name = m.group(2)
            else:
                version = m.group(2)
    if version is None:
        return Pubspec(name, None, None)
    vname, _, build = version.partition("+")
    return Pubspec(name, vname, int(build) if build.isdigit() else None)


def find_artifacts(project: Project) -> list[Path]:
    """Release bundles and APKs in the usual Flutter and Gradle output folders."""
    candidates = [
        project.root / "build" / "app" / "outputs" / "bundle" / "release",
        project.root / "build" / "app" / "outputs" / "flutter-apk",
        project.app_dir / "build" / "outputs" / "bundle" / "release",
        project.app_dir / "build" / "outputs" / "apk" / "release",
        project.app_dir / "release",
    ]
    out: list[Path] = []
    for d in candidates:
        if d.is_dir():
            out.extend(sorted(p for p in d.iterdir() if p.suffix in (".aab", ".apk")))
    return [p for p in out if "debug" not in p.name]
