from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
FLUTTER_SDK = FIXTURES / "fake_flutter_sdk"


@pytest.fixture
def project(tmp_path: Path):
    """Copy a fixture project into tmp_path so a test can modify it."""

    def _copy(name: str) -> Path:
        dest = tmp_path / name
        shutil.copytree(FIXTURES / name, dest)
        return dest

    return _copy


def make_aab(path: Path, *, signed: bool = True, bundle: bool = True) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        if bundle:
            z.writestr("BundleConfig.pb", b"\x0a\x00")
            z.writestr("base/manifest/AndroidManifest.xml", b"\x00")
        z.writestr("base/dex/classes.dex", b"dex\n")
        if signed:
            z.writestr("META-INF/MANIFEST.MF", "Manifest-Version: 1.0\n")
            z.writestr("META-INF/UPLOAD.RSA", b"\x30\x82")
    return path
