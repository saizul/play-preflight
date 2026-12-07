from __future__ import annotations

import json

import pytest
from conftest import FIXTURES

from play_preflight import DEFAULT_MIN_TARGET_SDK
from play_preflight.cli import main


def test_ok_exit_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(FIXTURES / "flutter_ok"), "--no-artifact"]) == 0
    out = capsys.readouterr().out
    assert "ready for upload" in out
    assert "OK    [target-sdk]" in out


def test_bad_exit_one(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(FIXTURES / "flutter_bad"), "--no-artifact"]) == 1
    out = capsys.readouterr().out
    assert "NOT READY" in out
    assert "fix:" in out


def test_json_output(capsys: pytest.CaptureFixture[str]) -> None:
    main([str(FIXTURES / "flutter_bad"), "--no-artifact", "-f", "json"])
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["error"] == 8
    assert data["target_sdk"] == 34
    assert {"check", "severity", "message", "fix", "url"} <= set(data["findings"][0])


def test_strict_fails_on_warnings(capsys: pytest.CaptureFixture[str]) -> None:
    args = [str(FIXTURES / "flutter_template"), "--no-artifact", "--min-target-sdk", "1"]
    # flutter_template has an error (privacy policy) anyway; use quiet to hide passes
    assert main([*args, "-q"]) == 1
    assert "OK " not in capsys.readouterr().out


def test_strict_warning_only(project, capsys: pytest.CaptureFixture[str]) -> None:  # type: ignore[no-untyped-def]
    p = project("flutter_ok")
    (p / "android/key.properties").unlink()
    assert main([str(p), "--no-artifact"]) == 0
    assert main([str(p), "--no-artifact", "--strict"]) == 1


def test_update_last(project, capsys: pytest.CaptureFixture[str]) -> None:  # type: ignore[no-untyped-def]
    p = project("flutter_ok")
    assert main([str(p), "--no-artifact", "--update-last"]) == 0
    assert json.loads((p / "play-preflight.json").read_text())["last_version_code"] == 42
    # second run: 42 is no longer higher than the last upload
    assert main([str(p), "--no-artifact"]) == 1


def test_bad_path_exit_two(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:  # type: ignore[no-untyped-def]
    assert main([str(tmp_path)]) == 2
    assert "no Flutter project" in capsys.readouterr().err


def test_default_minimum_is_36() -> None:
    assert DEFAULT_MIN_TARGET_SDK == 36
