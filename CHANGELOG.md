# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-07

### Added

- Project discovery for Flutter (`android/app`) and plain Android (`app/`) layouts, Groovy and Kotlin DSL
- targetSdk and compileSdk checks against a configurable minimum (default 36, the Google Play requirement since 31 August 2026), including Flutter SDK defaults
- versionCode resolution from Gradle, `pubspec.yaml` and `local.properties`, compared with the last uploaded value
- Release signing checks (missing config, debug key, missing `key.properties`)
- AAB vs APK artifact check with a structural check of the bundle
- Play declaration form detection for SMS, Call Log, background location, all-files access, package visibility, install packages, exact alarms, full-screen intents, accessibility, VPN, photo/video and foreground service types
- Foreground service type permission and `android:exported` checks
- Debuggable and cleartext traffic checks, including network security config
- Privacy policy and account deletion URL checks from `play-preflight.json`
- Text and JSON output, `--strict`, `--update-last` and CI exit codes
