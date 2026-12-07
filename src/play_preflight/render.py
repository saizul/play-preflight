"""Text and JSON output."""

from __future__ import annotations

import json

from .checks import ERROR, INFO, PASS, WARNING, Report

LABEL = {ERROR: "ERROR", WARNING: "WARN ", INFO: "INFO ", PASS: "OK   "}


def to_text(report: Report, *, show_pass: bool = True) -> str:
    lines = [f"play-preflight: {report.project} ({report.kind})"]
    facts = [
        ("applicationId", report.application_id),
        ("version", f"{report.version_name or '?'} ({report.version_code or '?'})"),
        ("targetSdk", report.target_sdk),
        ("compileSdk", report.compile_sdk),
        ("minSdk", report.min_sdk),
    ]
    lines.append("  " + "   ".join(f"{k} {v if v is not None else '?'}" for k, v in facts))
    lines.append("")
    for f in report.findings:
        if f.severity == PASS and not show_pass:
            continue
        lines.append(f"{LABEL[f.severity]} [{f.check}] {f.message}")
        if f.fix and f.severity != PASS:
            lines.append(f"        fix: {f.fix}")
        if f.url and f.severity in (ERROR, WARNING):
            lines.append(f"        see: {f.url}")
    lines.append("")
    e, w = report.count(ERROR), report.count(WARNING)
    verdict = (
        "NOT READY for upload" if e else "ready for upload" + (" (review warnings)" if w else "")
    )
    lines.append(f"{e} error(s), {w} warning(s), {report.count(PASS)} passed: {verdict}")
    return "\n".join(lines) + "\n"


def to_json(report: Report) -> str:
    return json.dumps(report.to_dict(), indent=2) + "\n"
