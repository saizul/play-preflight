"""Parse AndroidManifest.xml and network security config files safely."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

ANDROID = "{http://schemas.android.com/apk/res/android}"
TOOLS = "{http://schemas.android.com/tools}"


class ManifestError(ValueError):
    """The manifest could not be read."""


def safe_parse(data: bytes, source: str) -> ET.Element:
    head = data[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in data.lower():
        raise ManifestError(f"{source}: DOCTYPE/ENTITY declarations are not allowed")
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise ManifestError(f"{source}: {exc}") from exc


@dataclass
class Component:
    kind: str
    name: str
    exported: str | None
    has_intent_filter: bool
    permission: str | None = None
    fgs_types: list[str] = field(default_factory=list)


@dataclass
class Manifest:
    path: Path
    package: str | None = None
    permissions: list[str] = field(default_factory=list)
    removed_permissions: list[str] = field(default_factory=list)
    debuggable: bool = False
    uses_cleartext: bool | None = None
    network_security_config: str | None = None
    components: list[Component] = field(default_factory=list)


def _bool(v: str | None) -> bool | None:
    if v is None:
        return None
    return v.strip().lower() == "true"


def parse_manifest(path: Path) -> Manifest:
    root = safe_parse(path.read_bytes(), str(path))
    m = Manifest(path=path, package=root.get("package"))
    for el in root:
        if el.tag in ("uses-permission", "uses-permission-sdk-23"):
            name = el.get(ANDROID + "name")
            if not name:
                continue
            if (el.get(TOOLS + "node") or "") == "remove":
                m.removed_permissions.append(name)
            elif name not in m.permissions:
                m.permissions.append(name)
    app = root.find("application")
    if app is not None:
        m.debuggable = bool(_bool(app.get(ANDROID + "debuggable")))
        m.uses_cleartext = _bool(app.get(ANDROID + "usesCleartextTraffic"))
        m.network_security_config = app.get(ANDROID + "networkSecurityConfig")
        for el in app:
            if el.tag not in ("activity", "activity-alias", "service", "receiver", "provider"):
                continue
            types = (el.get(ANDROID + "foregroundServiceType") or "").split("|")
            m.components.append(
                Component(
                    kind=el.tag,
                    name=el.get(ANDROID + "name") or "?",
                    exported=el.get(ANDROID + "exported"),
                    has_intent_filter=el.find("intent-filter") is not None,
                    permission=el.get(ANDROID + "permission"),
                    fgs_types=[t.strip() for t in types if t.strip()],
                )
            )
    return m


@dataclass
class NetworkSecurity:
    base_cleartext: bool
    cleartext_domains: list[str]


def parse_network_security(path: Path) -> NetworkSecurity:
    root = safe_parse(path.read_bytes(), str(path))
    base = root.find("base-config")
    base_ct = base is not None and _bool(base.get("cleartextTrafficPermitted")) is True
    domains: list[str] = []
    for dc in root.iter("domain-config"):
        if _bool(dc.get("cleartextTrafficPermitted")):
            domains.extend((d.text or "").strip() for d in dc.findall("domain"))
    return NetworkSecurity(base_ct, [d for d in domains if d])


def resource_path(res_dir: Path, ref: str) -> Path | None:
    """Turn ``@xml/network_security_config`` into ``res/xml/network_security_config.xml``."""
    mt = re.match(r"^@(\w+)/([\w.]+)$", ref.strip())
    if not mt:
        return None
    p = res_dir / mt.group(1) / (mt.group(2) + ".xml")
    return p if p.is_file() else None
