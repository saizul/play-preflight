# Contributing to play-preflight

Thanks for helping out.

## Development setup

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
ruff check . && ruff format --check . && mypy && pytest
```

All four must pass; CI runs the tests on Python 3.10, 3.11 and 3.13. Tests never touch the network.

## Fixtures

Sample projects live in `tests/fixtures/`. Each one is a trimmed Flutter or Android project with only the files the checks read (`pubspec.yaml`, `android/app/build.gradle(.kts)`, `AndroidManifest.xml`, `play-preflight.json`). Never commit real keystores or `key.properties` with real passwords.

## Policy data

The list of permissions that need a Play Console declaration lives in `src/play_preflight/policy.py`. When Google changes a policy, update the table and link the Play Console Help page in the PR description.

## Pull requests

- One change per PR, with a test.
- Update `CHANGELOG.md` under *Unreleased*.
- Keep the tool dependency-free (standard library only).

## Good first issues

- Read the merged manifest from `build/intermediates` when it exists
- Detect `targetSdk` from a Gradle version catalog (`libs.versions.toml`)
- Check the AAB's own manifest instead of the source manifest
- SARIF output for GitHub code scanning
- Warn when `android:allowBackup` is true for apps with accounts
