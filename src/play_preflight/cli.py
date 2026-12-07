"""Command line interface."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .checks import ERROR, WARNING, Options, run_checks
from .policy import DEFAULT_MIN_TARGET_SDK, TARGET_SDK_URL
from .project import ProjectError, discover, load_config
from .render import to_json, to_text

EPILOG = f"""examples:
  play-preflight .                                 check the project in this folder
  play-preflight . --artifact build/app/outputs/bundle/release/app-release.aab
  play-preflight . --last-version-code 41          fail unless versionCode > 41
  play-preflight . --format json > preflight.json
  play-preflight . --strict                        warnings fail the run too (CI)

The default minimum targetSdk is {DEFAULT_MIN_TARGET_SDK}. Google changes it every year:
check {TARGET_SDK_URL}
and set "min_target_sdk" in play-preflight.json or pass --min-target-sdk.

exit codes: 0 ready, 1 errors (or warnings with --strict), 2 bad arguments or project
"""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="play-preflight",
        description="Check an Android or Flutter project before uploading to Google Play.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("path", nargs="?", default=".", help="project folder (default .)")
    p.add_argument("-c", "--config", type=Path, help="config file (default play-preflight.json)")
    p.add_argument("-f", "--format", choices=["text", "json"], default="text")
    p.add_argument("--artifact", type=Path, help="the .aab (or .apk) you are about to upload")
    p.add_argument("--no-artifact", action="store_true", help="skip the build artifact check")
    p.add_argument("--last-version-code", type=int, help="versionCode of the last upload")
    p.add_argument("--min-target-sdk", type=int, help=f"default {DEFAULT_MIN_TARGET_SDK}")
    p.add_argument("--flutter-sdk", type=Path, help="Flutter SDK path (to resolve flutter.*)")
    p.add_argument(
        "--update-last",
        action="store_true",
        help="after a run with no errors, write versionCode to last_version_code in the config",
    )
    p.add_argument("--strict", action="store_true", help="exit 1 on warnings as well")
    p.add_argument("-q", "--quiet", action="store_true", help="hide passed checks (text)")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        project = discover(Path(args.path), args.config, args.flutter_sdk)
        config = load_config(project.config_path)
    except ProjectError as exc:
        print(f"play-preflight: {exc}", file=sys.stderr)
        return 2
    report = run_checks(
        project,
        config,
        Options(
            artifact=args.artifact,
            skip_artifact=args.no_artifact,
            last_version_code=args.last_version_code,
            min_target_sdk=args.min_target_sdk,
        ),
    )
    out = to_json(report) if args.format == "json" else to_text(report, show_pass=not args.quiet)
    sys.stdout.write(out)
    failed = report.count(ERROR) > 0 or (args.strict and report.count(WARNING) > 0)
    if args.update_last and not report.count(ERROR) and report.version_code is not None:
        cfg_path = project.config_path or project.root / "play-preflight.json"
        data = dict(config.raw)
        data["last_version_code"] = report.version_code
        cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"recorded last_version_code {report.version_code} in {cfg_path}", file=sys.stderr)
    return 1 if failed else 0
