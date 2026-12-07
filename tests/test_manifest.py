from __future__ import annotations

from pathlib import Path

import pytest
from conftest import FIXTURES

from play_preflight.manifest import (
    ManifestError,
    parse_manifest,
    parse_network_security,
    resource_path,
)


def test_parse_manifest_permissions_and_components() -> None:
    m = parse_manifest(FIXTURES / "flutter_ok/android/app/src/main/AndroidManifest.xml")
    assert "android.permission.INTERNET" in m.permissions
    # tools:node="remove" entries are not requested permissions
    assert "android.permission.REQUEST_INSTALL_PACKAGES" not in m.permissions
    assert m.removed_permissions == ["android.permission.REQUEST_INSTALL_PACKAGES"]
    svc = next(c for c in m.components if c.kind == "service")
    assert svc.fgs_types == ["dataSync"]
    assert m.network_security_config == "@xml/network_security_config"
    assert m.debuggable is False


def test_parse_manifest_flags() -> None:
    m = parse_manifest(FIXTURES / "flutter_bad/android/app/src/main/AndroidManifest.xml")
    assert m.debuggable is True
    assert m.uses_cleartext is True
    act = next(c for c in m.components if c.kind == "activity")
    assert act.exported is None and act.has_intent_filter


def test_doctype_is_refused(tmp_path: Path) -> None:
    f = tmp_path / "AndroidManifest.xml"
    f.write_text('<!DOCTYPE m [<!ENTITY x "y">]><manifest>&x;</manifest>')
    with pytest.raises(ManifestError, match="DOCTYPE"):
        parse_manifest(f)


def test_broken_xml(tmp_path: Path) -> None:
    f = tmp_path / "AndroidManifest.xml"
    f.write_text("<manifest><application></manifest>")
    with pytest.raises(ManifestError):
        parse_manifest(f)


def test_network_security_config() -> None:
    res = FIXTURES / "flutter_ok/android/app/src/main/res"
    p = resource_path(res, "@xml/network_security_config")
    assert p is not None
    nsc = parse_network_security(p)
    assert nsc.base_cleartext is False
    assert nsc.cleartext_domains == ["10.0.2.2"]
    assert resource_path(res, "@xml/missing") is None
    assert resource_path(res, "not-a-ref") is None
