from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import FIXTURES, FLUTTER_SDK, make_aab

from play_preflight import Options, check, discover, load_config, run_checks
from play_preflight.checks import ERROR, INFO, PASS, WARNING, Report
from play_preflight.project import ProjectError


def run(path: Path, **kw: object) -> Report:
    sdk = kw.pop("flutter_sdk", None)
    project = discover(path, flutter_sdk=sdk)  # type: ignore[arg-type]
    return run_checks(project, load_config(project.config_path), Options(**kw))  # type: ignore[arg-type]


def sev(report: Report, check: str) -> set[str]:
    return {f.severity for f in report.findings if f.check == check}


def test_clean_flutter_project_passes() -> None:
    r = run(FIXTURES / "flutter_ok", skip_artifact=True)
    assert r.count(ERROR) == 0 and r.count(WARNING) == 0
    assert r.kind == "flutter"
    assert (r.application_id, r.version_name, r.version_code) == ("com.example.shop", "1.4.2", 42)
    assert r.target_sdk == 36


def test_bad_flutter_project_reports_every_problem() -> None:
    r = run(FIXTURES / "flutter_bad", skip_artifact=True)
    errors = {f.check for f in r.findings if f.severity == ERROR}
    assert errors == {
        "target-sdk",
        "version-code",
        "signing",
        "exported",
        "foreground-service",
        "debuggable",
        "privacy-policy",
        "account-deletion",
    }
    msgs = " ".join(f.message for f in r.findings)
    assert "READ_SMS, RECEIVE_SMS" in msgs
    assert "ACCESS_BACKGROUND_LOCATION" in msgs
    assert "QUERY_ALL_PACKAGES" in msgs
    assert "FOREGROUND_SERVICE_LOCATION" in msgs
    assert "debug key" in msgs
    assert sev(r, "cleartext") == {WARNING}
    assert sev(r, "compile-sdk") == {WARNING}
    # errors are listed first
    assert r.findings[0].severity == ERROR


def test_min_target_sdk_override() -> None:
    r = run(FIXTURES / "flutter_bad", skip_artifact=True, min_target_sdk=34)
    assert sev(r, "target-sdk") == {PASS}


def test_root_ext_variables_resolve() -> None:
    r = run(FIXTURES / "android_groovy", skip_artifact=True)
    assert (r.target_sdk, r.compile_sdk, r.min_sdk, r.version_code) == (35, 36, 24, 7)
    assert sev(r, "target-sdk") == {ERROR}
    assert sev(r, "account-deletion") == {PASS}
    # BIND_ACCESSIBILITY_SERVICE comes from a <service android:permission=...>
    assert any("BIND_ACCESSIBILITY_SERVICE" in f.message for f in r.findings)
    assert any("base-config permits cleartext" in f.message for f in r.findings)
    assert any("keystore.properties" in f.message for f in r.findings)


def test_flutter_defaults_need_sdk() -> None:
    r = run(FIXTURES / "flutter_template", skip_artifact=True)
    assert sev(r, "target-sdk") == {WARNING}
    r = run(FIXTURES / "flutter_template", skip_artifact=True, flutter_sdk=FLUTTER_SDK)
    assert sev(r, "target-sdk") == {PASS}
    assert r.target_sdk == 36 and r.min_sdk == 24


def test_flutter_sdk_from_local_properties(project) -> None:  # type: ignore[no-untyped-def]
    p = project("flutter_template")
    (p / "android/local.properties").write_text(f"flutter.sdk={FLUTTER_SDK}\n")
    assert run(p, skip_artifact=True).target_sdk == 36


def test_version_code_from_cli_overrides_config() -> None:
    r = run(FIXTURES / "flutter_ok", skip_artifact=True, last_version_code=42)
    assert sev(r, "version-code") == {ERROR}
    r = run(FIXTURES / "flutter_ok", skip_artifact=True, last_version_code=10)
    assert sev(r, "version-code") == {PASS}


def test_version_code_unknown_last_is_info(project) -> None:  # type: ignore[no-untyped-def]
    p = project("flutter_ok")
    cfg = json.loads((p / "play-preflight.json").read_text())
    del cfg["last_version_code"]
    (p / "play-preflight.json").write_text(json.dumps(cfg))
    assert sev(run(p, skip_artifact=True), "version-code") == {INFO}


def test_missing_key_properties_warns(project) -> None:  # type: ignore[no-untyped-def]
    p = project("flutter_ok")
    (p / "android/key.properties").unlink()
    r = run(p, skip_artifact=True)
    assert sev(r, "signing") == {WARNING}


def test_no_signing_config_is_error(project) -> None:  # type: ignore[no-untyped-def]
    p = project("flutter_ok")
    g = p / "android/app/build.gradle.kts"
    g.write_text(g.read_text().replace('signingConfig = signingConfigs.getByName("release")', ""))
    r = run(p, skip_artifact=True)
    assert sev(r, "signing") == {ERROR}
    assert "unsigned" in next(f.message for f in r.findings if f.check == "signing")


def test_release_debuggable_in_gradle(project) -> None:  # type: ignore[no-untyped-def]
    p = project("flutter_ok")
    g = p / "android/app/build.gradle.kts"
    g.write_text(g.read_text().replace("isMinifyEnabled = true", "isDebuggable = true"))
    assert sev(run(p, skip_artifact=True), "debuggable") == {ERROR}


def test_declared_permissions_downgrade_to_info(project) -> None:  # type: ignore[no-untyped-def]
    p = project("flutter_bad")
    cfg = json.loads((p / "play-preflight.json").read_text())
    cfg["declared_permissions"] = ["READ_SMS", "RECEIVE_SMS", "QUERY_ALL_PACKAGES"]
    (p / "play-preflight.json").write_text(json.dumps(cfg))
    r = run(p, skip_artifact=True)
    perm = [f for f in r.findings if f.check == "permissions"]
    assert [f.severity for f in perm if "SMS" in f.message] == [INFO]
    assert [f.severity for f in perm if "QUERY_ALL" in f.message] == [INFO]
    assert [f.severity for f in perm if "BACKGROUND" in f.message] == [WARNING]


def test_ignore_list(project) -> None:  # type: ignore[no-untyped-def]
    p = project("flutter_bad")
    cfg = json.loads((p / "play-preflight.json").read_text())
    cfg["ignore"] = ["cleartext", "permissions"]
    (p / "play-preflight.json").write_text(json.dumps(cfg))
    r = run(p, skip_artifact=True)
    assert not any(f.check in ("cleartext", "permissions") for f in r.findings)


@pytest.mark.parametrize(
    ("url", "fragment"),
    [
        ("http://shop.saizul.com/privacy", "https://"),
        ("https://localhost/privacy", "local"),
        ("https://example.com/privacy", "placeholder"),
        ("https://shop.saizul.com/privacy.pdf", "PDF"),
    ],
)
def test_url_validation(project, url: str, fragment: str) -> None:  # type: ignore[no-untyped-def]
    p = project("flutter_ok")
    cfg = json.loads((p / "play-preflight.json").read_text())
    cfg["privacy_policy_url"] = url
    (p / "play-preflight.json").write_text(json.dumps(cfg))
    f = next(f for f in run(p, skip_artifact=True).findings if f.check == "privacy-policy")
    assert f.severity == ERROR and fragment in f.message


def test_has_accounts_unknown_is_warning(project) -> None:  # type: ignore[no-untyped-def]
    p = project("flutter_ok")
    (p / "play-preflight.json").write_text('{"privacy_policy_url": "https://a.saizul.com/p"}')
    assert sev(run(p, skip_artifact=True), "account-deletion") == {WARNING}


def test_artifact_apk_is_error(tmp_path: Path) -> None:
    apk = tmp_path / "app-release.apk"
    apk.write_bytes(b"PK")
    r = run(FIXTURES / "flutter_ok", artifact=apk)
    assert sev(r, "artifact") == {ERROR}


def test_artifact_signed_aab_passes(tmp_path: Path) -> None:
    r = run(FIXTURES / "flutter_ok", artifact=make_aab(tmp_path / "app-release.aab"))
    assert sev(r, "artifact") == {PASS}


@pytest.mark.parametrize(("signed", "bundle"), [(False, True), (True, False)])
def test_artifact_bad_aab(tmp_path: Path, signed: bool, bundle: bool) -> None:
    aab = make_aab(tmp_path / "x.aab", signed=signed, bundle=bundle)
    assert sev(run(FIXTURES / "flutter_ok", artifact=aab), "artifact") == {ERROR}


def test_artifact_not_a_zip(tmp_path: Path) -> None:
    f = tmp_path / "x.aab"
    f.write_text("nope")
    assert sev(run(FIXTURES / "flutter_ok", artifact=f), "artifact") == {ERROR}


def test_artifact_autodetect(project) -> None:  # type: ignore[no-untyped-def]
    p = project("flutter_ok")
    assert sev(run(p), "artifact") == {INFO}
    apk = p / "build/app/outputs/flutter-apk/app-release.apk"
    apk.parent.mkdir(parents=True)
    apk.write_bytes(b"PK")
    assert sev(run(p), "artifact") == {ERROR}
    make_aab(p / "build/app/outputs/bundle/release/app-release.aab")
    assert sev(run(p), "artifact") == {PASS}


def test_discover_errors(tmp_path: Path) -> None:
    with pytest.raises(ProjectError):
        discover(tmp_path)
    with pytest.raises(ProjectError):
        discover(tmp_path / "missing")


def test_bad_config(tmp_path: Path) -> None:
    f = tmp_path / "c.json"
    f.write_text('{"last_version_code": "12"}')
    with pytest.raises(ProjectError, match="integer"):
        load_config(f)
    f.write_text("[1]")
    with pytest.raises(ProjectError):
        load_config(f)


def test_public_check_helper() -> None:
    r = check(FIXTURES / "flutter_ok", Options(skip_artifact=True))
    assert r.count(ERROR) == 0
    d = r.to_dict()
    assert d["summary"]["error"] == 0
