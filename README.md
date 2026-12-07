# play-preflight

[![CI](https://github.com/saizul/play-preflight/actions/workflows/ci.yml/badge.svg)](https://github.com/saizul/play-preflight/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/saizul/play-preflight?sort=semver)](https://github.com/saizul/play-preflight/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

**Catch the things Google Play rejects before you upload: an old targetSdk, a versionCode that did not go up, a bundle signed with the debug key, an APK instead of an AAB, permissions that need a declaration form, a debuggable build, and a missing privacy policy or account deletion URL.**

## Why

Play Console tells you about most of these only after you have built, uploaded and waited for review, and some (a missing `FOREGROUND_SERVICE_*` permission, an activity without `android:exported`) only show up as crashes or failed installs on users' phones. Flutter makes it easier to miss them because the defaults live inside the Flutter SDK (`flutter.targetSdkVersion`) and the template signs release builds with the debug key.

`play-preflight` reads your project files (it never runs Gradle or Flutter and needs no network), prints every problem with the fix, and exits non-zero so it can guard a CI release job.

## What it checks

| Check | Severity | What it looks at |
| --- | --- | --- |
| `target-sdk` | error | `targetSdk` below the minimum (default **36**, see below). Resolves literals, `rootProject.ext.*`, `gradle.properties` values and Flutter SDK defaults. |
| `compile-sdk` | error / warning | `compileSdk` lower than `targetSdk`, or below the minimum. |
| `version-code` | error | `versionCode` not higher than the last uploaded value; above Play's 2100000000 limit. Flutter: read from `version: x.y.z+N` in `pubspec.yaml`. |
| `signing` | error / warning | Release build type without a signing config, signed with the **debug** key (Flutter template default), pointing at a missing config, or reading a `key.properties` that is not there. |
| `artifact` | error | The file you upload is an APK, not an Android App Bundle, or the `.aab` is unsigned or not a bundle. Auto-detects `build/app/outputs/bundle/release/*.aab`. |
| `permissions` | warning | Permissions that need a Play Console declaration: SMS and Call Log, `ACCESS_BACKGROUND_LOCATION`, `MANAGE_EXTERNAL_STORAGE`, `QUERY_ALL_PACKAGES`, `REQUEST_INSTALL_PACKAGES`, `USE_EXACT_ALARM`, `USE_FULL_SCREEN_INTENT`, `READ_MEDIA_IMAGES`/`VIDEO`, Accessibility, VpnService, Health Connect and every `FOREGROUND_SERVICE_*` type. |
| `foreground-service` | error | A `<service android:foregroundServiceType="...">` without `FOREGROUND_SERVICE` and the matching `FOREGROUND_SERVICE_<TYPE>` permission (crashes on Android 14+). |
| `exported` | error | Activities, services and receivers with an intent-filter but no `android:exported` (install fails on Android 12+). |
| `debuggable` | error | `android:debuggable="true"` in the main manifest or `debuggable`/`isDebuggable = true` in `buildTypes.release`. |
| `cleartext` | warning | `android:usesCleartextTraffic="true"` or a network security config whose `base-config` allows HTTP everywhere. |
| `privacy-policy` | error | Missing, non-HTTPS, localhost/placeholder or PDF privacy policy URL. |
| `account-deletion` | error / warning | App has accounts but no account deletion web page URL. |

`tools:node="remove"` entries are respected, so a permission you strip from a library is not reported.

### The targetSdk minimum

Since **31 August 2026**, Google Play requires new apps **and app updates** to target **Android 16 (API level 36)**. Wear OS and Android Automotive apps need API 35, Android TV and XR apps API 34. Existing apps that target below API 35 stop being visible to new users on newer Android versions. Source: [Target API level requirements for Google Play apps](https://developer.android.com/google/play/requirements/target-sdk).

The default minimum is therefore 36. Google raises it every year, so check that page and set `min_target_sdk` in `play-preflight.json` (or `--min-target-sdk 35` for a Wear OS app).

## Install

```bash
pip install git+https://github.com/saizul/play-preflight
```

Python 3.10+, no runtime dependencies.

## Usage

```bash
cd my_flutter_app
play-preflight                                   # check the project in this folder
play-preflight . --artifact build/app/outputs/bundle/release/app-release.aab
play-preflight . --last-version-code 41          # fail unless versionCode > 41
play-preflight . --format json > preflight.json  # machine-readable
play-preflight . --strict                        # warnings fail the run too
play-preflight . --update-last                   # after a clean run, remember this versionCode
```

It finds Flutter projects (`pubspec.yaml` + `android/app`) and plain Android projects (`app/`), Groovy `build.gradle` and Kotlin `build.gradle.kts`.

### Configuration: `play-preflight.json`

Put this next to `pubspec.yaml` (Flutter) or `settings.gradle` (Android):

```json
{
  "min_target_sdk": 36,
  "last_version_code": 41,
  "privacy_policy_url": "https://shop.saizul.com/privacy",
  "has_accounts": true,
  "account_deletion_url": "https://shop.saizul.com/delete-account",
  "declared_permissions": ["FOREGROUND_SERVICE_DATA_SYNC"],
  "ignore": []
}
```

| Key | Meaning |
| --- | --- |
| `min_target_sdk` | Minimum targetSdk (default 36). `min_compile_sdk` defaults to the same value. |
| `last_version_code` | versionCode of your last upload. `--update-last` writes it for you. |
| `privacy_policy_url` | Required for every app. |
| `has_accounts` | `true` if users can create an account; then `account_deletion_url` is required. |
| `declared_permissions` | Permissions whose Play Console declaration you have completed; they are reported as info instead of warnings. |
| `ignore` | Check names to skip, e.g. `["cleartext"]`. |

If `flutter.targetSdkVersion` is used, the Flutter SDK is found through `FLUTTER_ROOT` or `flutter.sdk` in `android/local.properties`; pass `--flutter-sdk PATH` otherwise.

## Sample output

```text
$ play-preflight ~/code/legacy_app --no-artifact
play-preflight: ~/code/legacy_app (flutter)
  applicationId com.example.legacy   version 2.0.0 (15)   targetSdk 34   compileSdk 34   minSdk 21

ERROR [target-sdk] targetSdk is 34 (literal); Google Play requires new apps and updates to target API 36 or higher (check the current rule: https://developer.android.com/google/play/requirements/target-sdk).
        fix: Set targetSdk = 36 in build.gradle and test on Android 16.
ERROR [version-code] versionCode 15 is not higher than the last uploaded 15; Play will reject the upload
        fix: Bump it to 16 or higher (the +N part of `version:` in pubspec.yaml).
ERROR [signing] The release build is signed with the debug key (Flutter template default); Play rejects debug-signed bundles
        fix: Add a release signingConfig backed by your upload keystore (key.properties) and use it in buildTypes.release.
ERROR [exported] activity .MainActivity has an intent-filter but no android:exported; the app will not install on Android 12+
        fix: Add android:exported="true" (or "false") to the element.
ERROR [foreground-service] Service .TrackerService (location) is missing FOREGROUND_SERVICE_LOCATION; startForeground() throws SecurityException on Android 14+
        fix: Add the <uses-permission> entries to AndroidManifest.xml.
ERROR [debuggable] android:debuggable="true" is set in the main manifest; Play rejects debuggable bundles
        fix: Remove the attribute; Gradle sets it for debug builds only.
ERROR [privacy-policy] privacy_policy_url must be an https:// URL: http://legacy.example.com/privacy.pdf
ERROR [account-deletion] The app has accounts but no account deletion URL. Play requires a web page where users can request deletion without reinstalling the app
        fix: Add `account_deletion_url` to play-preflight.json and to Play Console > Data safety.
WARN  [compile-sdk] compileSdk 34 is below 36
        fix: Set compileSdk = 36.
WARN  [permissions] READ_SMS, RECEIVE_SMS needs the Play Console SMS and Call Log permissions declaration. Only allowed for the default SMS/Phone/Assistant handler or a listed exception. Most apps should use the SMS User Consent or SMS Retriever API instead.
        see: https://support.google.com/googleplay/android-developer/answer/10208820
WARN  [permissions] ACCESS_BACKGROUND_LOCATION needs the Play Console Location permissions declaration (background location). ...
WARN  [permissions] QUERY_ALL_PACKAGES needs the Play Console Package visibility (QUERY_ALL_PACKAGES) declaration. ...
WARN  [cleartext] android:usesCleartextTraffic="true" allows plain HTTP to every host

8 error(s), 5 warning(s), 0 passed: NOT READY for upload
```

(Some `fix:`/`see:` lines trimmed.) A clean project ends with `0 error(s), 0 warning(s), 8 passed: ready for upload`. Try both: `play-preflight tests/fixtures/flutter_bad --no-artifact` and `play-preflight tests/fixtures/flutter_ok --no-artifact`.

Exit codes: `0` ready, `1` errors (or warnings with `--strict`), `2` not a project or bad config.

## In CI

```yaml
- name: Play preflight
  run: |
    pip install git+https://github.com/saizul/play-preflight
    flutter build appbundle
    play-preflight . --artifact build/app/outputs/bundle/release/app-release.aab --strict
```

## Python API

```python
from play_preflight import Options, check

report = check("path/to/app", Options(skip_artifact=True, last_version_code=41))
for f in report.findings:
    print(f.severity, f.check, f.message)
```

## Limits

- It reads the source manifest (`app/src/main/AndroidManifest.xml`), not the merged one, so permissions added by libraries are only seen once you declare them or build. Check `build/app/intermediates/merged_manifests` if Play reports a permission you do not recognise.
- Gradle is not evaluated. Unusual expressions (version catalogs, custom functions) are reported as "could not resolve" rather than guessed.
- Play policies change; the declaration table in [`policy.py`](src/play_preflight/policy.py) links the Play Console Help page for each entry.

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md).

## License

MIT, [Saizul Amin](https://saizul.com/).
