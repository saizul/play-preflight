"""The preflight checks. Each check appends Findings to a Report."""

from __future__ import annotations

import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .gradle import GradleInfo, collect_variables, flutter_defaults, parse_gradle, resolve_int
from .manifest import (
    Manifest,
    ManifestError,
    parse_manifest,
    parse_network_security,
    resource_path,
)
from .policy import FGS_TYPE_PERMISSION, TARGET_SDK_URL, declaration_for
from .project import Config, Project, find_artifacts, read_pubspec

ERROR, WARNING, INFO, PASS = "error", "warning", "info", "pass"
SEVERITY_ORDER = {ERROR: 0, WARNING: 1, INFO: 2, PASS: 3}


@dataclass
class Finding:
    check: str
    severity: str
    message: str
    fix: str | None = None
    url: str | None = None


@dataclass
class Report:
    project: str
    kind: str
    application_id: str | None = None
    version_name: str | None = None
    version_code: int | None = None
    target_sdk: int | None = None
    compile_sdk: int | None = None
    min_sdk: int | None = None
    findings: list[Finding] = field(default_factory=list)

    def add(self, check: str, severity: str, message: str, **kw: Any) -> None:
        self.findings.append(Finding(check, severity, message, **kw))

    def count(self, severity: str) -> int:
        return sum(1 for f in self.findings if f.severity == severity)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["summary"] = {s: self.count(s) for s in (ERROR, WARNING, INFO, PASS)}
        return d


@dataclass
class Options:
    artifact: Path | None = None
    skip_artifact: bool = False
    last_version_code: int | None = None
    min_target_sdk: int | None = None


def run_checks(project: Project, config: Config, opts: Options | None = None) -> Report:
    opts = opts or Options()
    report = Report(project=str(project.root), kind=project.kind)
    min_target = opts.min_target_sdk or config.min_target_sdk

    gradle: GradleInfo | None = None
    if project.gradle_file is None:
        report.add("gradle", ERROR, f"No build.gradle(.kts) found in {project.app_dir}")
    else:
        gradle = parse_gradle(project.gradle_file)

    manifest: Manifest | None = None
    if project.manifest is None:
        report.add("manifest", ERROR, "No app/src/main/AndroidManifest.xml found")
    else:
        try:
            manifest = parse_manifest(project.manifest)
        except ManifestError as exc:
            report.add("manifest", ERROR, str(exc))

    pubspec = read_pubspec(project.pubspec) if project.pubspec else None
    if gradle is not None:
        _check_sdk_and_version(report, project, gradle, config, opts, pubspec, min_target)
        _check_signing(report, project, gradle)
        report.application_id = gradle.application_id or gradle.namespace
        report.version_name = gradle.version_name
        if report.version_name and report.version_name.startswith("flutter.") and pubspec:
            report.version_name = pubspec.version_name
    if manifest is not None:
        report.application_id = report.application_id or manifest.package
        _check_permissions(report, manifest, config, report.target_sdk)
        _check_components(report, manifest, report.target_sdk)
        _check_debug_and_cleartext(report, project, manifest, gradle)
    if not opts.skip_artifact:
        _check_artifact(report, project, opts.artifact)
    _check_urls(report, config)

    if config.ignore:
        report.findings = [f for f in report.findings if f.check not in config.ignore]
    report.findings.sort(key=lambda f: SEVERITY_ORDER[f.severity])
    return report


def _check_sdk_and_version(
    report: Report,
    project: Project,
    g: GradleInfo,
    config: Config,
    opts: Options,
    pubspec: Any,
    min_target: int,
) -> None:
    variables = collect_variables(*project.root_gradle_files, *project.properties_files)
    flutter = flutter_defaults(project.flutter_sdk)
    flutter_map = {
        "compileSdkVersion": flutter.get("compileSdkVersion", 0),
        "targetSdkVersion": flutter.get("targetSdkVersion", 0),
        "minSdkVersion": flutter.get("minSdkVersion", 0),
    }
    flutter_map = {k: v for k, v in flutter_map.items() if v}
    pub_code = pubspec.version_code if pubspec else None

    target, how_t = resolve_int(g.target_sdk.raw, variables, flutter_map, pub_code)
    compile_, how_c = resolve_int(g.compile_sdk.raw, variables, flutter_map, pub_code)
    min_sdk, _ = resolve_int(g.min_sdk.raw, variables, flutter_map, pub_code)
    code, how_v = resolve_int(g.version_code.raw, variables, flutter_map, pub_code)
    if (
        code is None
        and pub_code is not None
        and project.kind == "flutter"
        and not g.version_code.raw
    ):
        code, how_v = pub_code, "pubspec.yaml version (Flutter default)"
    report.target_sdk, report.compile_sdk, report.min_sdk, report.version_code = (
        target,
        compile_,
        min_sdk,
        code,
    )

    req = (
        f"Google Play requires new apps and updates to target API {min_target} or higher "
        f"(check the current rule: {TARGET_SDK_URL})"
    )
    if target is None:
        report.add(
            "target-sdk",
            WARNING,
            f"Could not resolve targetSdk ({how_t}). {req}.",
            fix="Set targetSdk to a literal number, or pass --flutter-sdk so Flutter defaults "
            "can be read.",
            url=TARGET_SDK_URL,
        )
    elif target < min_target:
        report.add(
            "target-sdk",
            ERROR,
            f"targetSdk is {target} ({how_t}); {req}.",
            fix=f"Set targetSdk = {min_target} in {g.path.name} and test on Android "
            f"{_android_version(min_target)}.",
            url=TARGET_SDK_URL,
        )
    else:
        report.add(
            "target-sdk", PASS, f"targetSdk {target} ({how_t}) meets the minimum {min_target}"
        )

    comp_min = max(config.compile_minimum, opts.min_target_sdk or 0)
    if compile_ is None:
        report.add("compile-sdk", WARNING, f"Could not resolve compileSdk ({how_c})")
    elif target is not None and compile_ < target:
        report.add(
            "compile-sdk",
            ERROR,
            f"compileSdk {compile_} is lower than targetSdk {target}",
            fix=f"Set compileSdk = {target} or higher.",
        )
    elif compile_ < comp_min:
        report.add(
            "compile-sdk",
            WARNING,
            f"compileSdk {compile_} is below {comp_min}",
            fix=f"Set compileSdk = {comp_min}.",
        )
    else:
        report.add("compile-sdk", PASS, f"compileSdk {compile_}")

    last = (
        opts.last_version_code if opts.last_version_code is not None else config.last_version_code
    )
    if code is None:
        report.add(
            "version-code",
            WARNING,
            f"Could not resolve versionCode ({how_v})",
            fix="Use a literal versionCode, or for Flutter set `version: x.y.z+N` in pubspec.yaml.",
        )
    elif code > 2_100_000_000:
        report.add("version-code", ERROR, f"versionCode {code} exceeds Play's limit 2100000000")
    elif last is None:
        report.add(
            "version-code",
            INFO,
            f"versionCode is {code} ({how_v}); last uploaded value unknown",
            fix="Set `last_version_code` in play-preflight.json or pass --last-version-code "
            "(use --update-last to record it after a clean run).",
        )
    elif code <= last:
        report.add(
            "version-code",
            ERROR,
            f"versionCode {code} is not higher than the last uploaded {last}; Play will reject "
            "the upload",
            fix=f"Bump it to {last + 1} or higher"
            + (
                " (the +N part of `version:` in pubspec.yaml)."
                if project.kind == "flutter"
                else "."
            ),
        )
    else:
        report.add("version-code", PASS, f"versionCode {code} > last uploaded {last}")


def _android_version(api: int) -> str:
    return {33: "13", 34: "14", 35: "15", 36: "16", 37: "17"}.get(api, f"API {api}")


def _check_signing(report: Report, project: Project, g: GradleInfo) -> None:
    name = g.release_signing
    if name is None:
        report.add(
            "signing",
            ERROR,
            "The release build type has no signingConfig, so the bundle will be unsigned",
            fix="Create an upload keystore, add signingConfigs { release { ... } } and set "
            "signingConfig in buildTypes.release.",
            url="https://developer.android.com/studio/publish/app-signing",
        )
        return
    if name == "debug":
        report.add(
            "signing",
            ERROR,
            "The release build is signed with the debug key (Flutter template default); Play "
            "rejects debug-signed bundles",
            fix="Add a release signingConfig backed by your upload keystore (key.properties) and "
            "use it in buildTypes.release.",
            url="https://docs.flutter.dev/deployment/android#configure-signing-in-gradle",
        )
        return
    body = g.signing_configs.get(name)
    if body is None:
        report.add(
            "signing",
            ERROR,
            f"buildTypes.release uses signingConfig `{name}` but no such signingConfigs entry "
            "was found",
        )
        return
    if "storeFile" not in body:
        report.add("signing", WARNING, f"signingConfig `{name}` has no storeFile")
    missing = [
        p
        for p in dict.fromkeys(g.keystore_properties)
        if not any((base / p).is_file() for base in (project.app_dir, project.app_dir.parent))
    ]
    if missing:
        report.add(
            "signing",
            WARNING,
            f"signingConfig `{name}` reads {', '.join(missing)}, which is not present",
            fix="Create it on the build machine (keep it out of git) or inject it in CI.",
        )
    else:
        report.add("signing", PASS, f"Release build signed with signingConfig `{name}`")


def _check_artifact(report: Report, project: Project, artifact: Path | None) -> None:
    if artifact is None:
        found = find_artifacts(project)
        aabs = [p for p in found if p.suffix == ".aab"]
        if aabs:
            artifact = max(aabs, key=lambda p: p.stat().st_mtime)
        elif found:
            report.add(
                "artifact",
                ERROR,
                f"Only APK output found ({found[0].name}); Google Play requires an Android App "
                "Bundle (.aab) for new apps",
                fix="flutter build appbundle  (or ./gradlew bundleRelease)",
            )
            return
        else:
            report.add(
                "artifact",
                INFO,
                "No release build found",
                fix="Build with `flutter build appbundle` or `./gradlew bundleRelease`, or pass "
                "--artifact PATH.",
            )
            return
    if artifact.suffix.lower() == ".apk":
        report.add(
            "artifact",
            ERROR,
            f"{artifact.name} is an APK; Google Play requires an Android App Bundle (.aab)",
            fix="flutter build appbundle  (or ./gradlew bundleRelease)",
        )
        return
    try:
        with zipfile.ZipFile(artifact) as z:
            names = set(z.namelist())
    except (OSError, zipfile.BadZipFile) as exc:
        report.add("artifact", ERROR, f"{artifact}: not a valid bundle ({exc})")
        return
    if "base/manifest/AndroidManifest.xml" not in names or "BundleConfig.pb" not in names:
        report.add(
            "artifact",
            ERROR,
            f"{artifact.name} is not an Android App Bundle (missing base/manifest or "
            "BundleConfig.pb)",
        )
        return
    signed = any(n.startswith("META-INF/") and n.endswith((".RSA", ".EC", ".DSA")) for n in names)
    if not signed:
        report.add(
            "artifact", ERROR, f"{artifact.name} is not signed (no META-INF signature block)"
        )
        return
    report.add("artifact", PASS, f"{artifact.name} is a signed Android App Bundle")


def _check_permissions(
    report: Report, manifest: Manifest, config: Config, target: int | None
) -> None:
    perms = list(manifest.permissions)
    for c in manifest.components:
        if c.permission and c.permission not in perms:
            perms.append(c.permission)
    groups: dict[str, list[str]] = {}
    for p in perms:
        d = declaration_for(p)
        if d is not None:
            groups.setdefault(d.key, []).append(p)
    if not groups:
        report.add("permissions", PASS, "No permissions that need a Play Console declaration")
    for key, plist in groups.items():
        d = declaration_for(plist[0])
        assert d is not None
        short = ", ".join(p.removeprefix("android.permission.") for p in plist)
        if all(p in config.declared for p in plist) or key in config.declared:
            report.add("permissions", INFO, f"{short}: {d.title} marked as done", url=d.url)
        else:
            report.add(
                "permissions",
                WARNING,
                f"{short} needs the Play Console {d.title}. {d.note}",
                fix='Remove the permission (use tools:node="remove" if a library adds it) or '
                "complete the declaration, then list it under `declared_permissions` in "
                "play-preflight.json.",
                url=d.url,
            )


def _check_components(report: Report, manifest: Manifest, target: int | None) -> None:
    perms = set(manifest.permissions)
    for c in manifest.components:
        if c.kind == "service" and c.fgs_types:
            missing = []
            if "android.permission.FOREGROUND_SERVICE" not in perms:
                missing.append("FOREGROUND_SERVICE")
            for t in c.fgs_types:
                if t not in FGS_TYPE_PERMISSION:
                    report.add(
                        "foreground-service",
                        ERROR,
                        f"Service {c.name}: unknown foregroundServiceType `{t}`",
                    )
                    continue
                need = FGS_TYPE_PERMISSION[t]
                if need and "android.permission." + need not in perms:
                    missing.append(need)
            if missing:
                report.add(
                    "foreground-service",
                    ERROR,
                    f"Service {c.name} ({'|'.join(c.fgs_types)}) is missing "
                    f"{', '.join(missing)}; startForeground() throws SecurityException on "
                    "Android 14+",
                    fix="Add the <uses-permission> entries to AndroidManifest.xml.",
                )
        if (
            c.has_intent_filter
            and c.exported is None
            and (target is None or target >= 31)
            and c.kind in ("activity", "activity-alias", "service", "receiver")
        ):
            report.add(
                "exported",
                ERROR,
                f"{c.kind} {c.name} has an intent-filter but no android:exported; the app will "
                "not install on Android 12+",
                fix='Add android:exported="true" (or "false") to the element.',
            )


def _check_debug_and_cleartext(
    report: Report, project: Project, manifest: Manifest, gradle: GradleInfo | None
) -> None:
    if manifest.debuggable:
        report.add(
            "debuggable",
            ERROR,
            'android:debuggable="true" is set in the main manifest; Play rejects debuggable '
            "bundles",
            fix="Remove the attribute; Gradle sets it for debug builds only.",
        )
    elif gradle is not None and gradle.release_debuggable:
        report.add(
            "debuggable",
            ERROR,
            "buildTypes.release sets debuggable/isDebuggable = true",
            fix="Remove it from the release build type.",
        )
    else:
        report.add("debuggable", PASS, "Release build is not debuggable")

    if manifest.uses_cleartext:
        report.add(
            "cleartext",
            WARNING,
            'android:usesCleartextTraffic="true" allows plain HTTP to every host',
            fix="Remove it, or allow only specific hosts with a network security config.",
            url="https://developer.android.com/privacy-and-security/security-config",
        )
    if manifest.network_security_config:
        res = manifest.path.parent / "res"
        nsc_path = resource_path(res, manifest.network_security_config)
        if nsc_path is None:
            report.add(
                "cleartext",
                WARNING,
                f"networkSecurityConfig {manifest.network_security_config} not found under "
                "src/main/res",
            )
        else:
            try:
                nsc = parse_network_security(nsc_path)
            except ManifestError as exc:
                report.add("cleartext", ERROR, str(exc))
                return
            if nsc.base_cleartext:
                report.add(
                    "cleartext",
                    WARNING,
                    f"{nsc_path.name}: base-config permits cleartext traffic to every host",
                    fix='Set cleartextTrafficPermitted="false" in base-config and allow '
                    "specific domains in domain-config.",
                )
            if nsc.cleartext_domains:
                report.add(
                    "cleartext",
                    INFO,
                    "Cleartext allowed for: " + ", ".join(nsc.cleartext_domains),
                )
    if not manifest.uses_cleartext and not any(
        f.check == "cleartext" and f.severity in (WARNING, ERROR) for f in report.findings
    ):
        report.add("cleartext", PASS, "No app-wide cleartext (HTTP) traffic")


def _url_problem(url: str) -> str | None:
    u = urlparse(url)
    if u.scheme != "https":
        return "must be an https:// URL"
    host = (u.hostname or "").lower()
    if not host or "." not in host:
        return "has no valid host"
    if host in ("localhost", "127.0.0.1") or host.endswith((".local", ".test", ".example")):
        return "points to a local or test host"
    if host in ("example.com", "example.org", "example.net") or host.endswith(".example.com"):
        return "is still a placeholder (example.com)"
    if u.path.lower().endswith(".pdf"):
        return "is a PDF; Play expects an HTML page"
    return None


def _check_urls(report: Report, config: Config) -> None:
    src = config.path.name if config.path else "play-preflight.json"
    pp = config.privacy_policy_url
    if not pp:
        report.add(
            "privacy-policy",
            ERROR,
            "No privacy policy URL. Play requires one for every app (store listing and Data "
            "safety form)",
            fix=f"Add `privacy_policy_url` to {src} and to Play Console > App content.",
            url="https://support.google.com/googleplay/android-developer/answer/10144311",
        )
    elif problem := _url_problem(pp):
        report.add("privacy-policy", ERROR, f"privacy_policy_url {problem}: {pp}")
    else:
        report.add("privacy-policy", PASS, f"Privacy policy: {pp}")

    if config.has_accounts is False:
        report.add("account-deletion", PASS, "App has no user accounts (has_accounts: false)")
        return
    ad = config.account_deletion_url
    if config.has_accounts is None and not ad:
        report.add(
            "account-deletion",
            WARNING,
            "Unknown whether the app lets users create accounts",
            fix=f"Set `has_accounts` in {src}; if true, also set `account_deletion_url`.",
            url="https://support.google.com/googleplay/android-developer/answer/13327111",
        )
    elif not ad:
        report.add(
            "account-deletion",
            ERROR,
            "The app has accounts but no account deletion URL. Play requires a web page where "
            "users can request deletion without reinstalling the app",
            fix=f"Add `account_deletion_url` to {src} and to Play Console > Data safety.",
            url="https://support.google.com/googleplay/android-developer/answer/13327111",
        )
    elif problem := _url_problem(ad):
        report.add("account-deletion", ERROR, f"account_deletion_url {problem}: {ad}")
    else:
        report.add("account-deletion", PASS, f"Account deletion: {ad}")
