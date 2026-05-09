"""Markdown + JSON report. Failures (passed=False) sort first."""
from __future__ import annotations

import json
from collections import Counter
from typing import Iterable

from .runner import Finding


def to_json(findings: Iterable[Finding]) -> str:
    return json.dumps([f.as_dict() for f in findings], indent=2)


def to_markdown(findings: list[Finding], capture_path: str, base: str | None) -> str:
    fail = [f for f in findings if f.passed is False]
    info = [f for f in findings if f.passed is None]
    ok = [f for f in findings if f.passed is True]
    by_mutator = Counter(f.mutator for f in findings)

    lines = [
        f"# Proxy-replay report",
        "",
        f"- Capture: `{capture_path}`",
        f"- Base override: `{base}`" if base else "- Base: (as captured)",
        f"- Variants run: **{len(findings)}**",
        f"- Failures: **{len(fail)}**, Passes: **{len(ok)}**, Informational: **{len(info)}**",
        "",
        "## Per-mutator counts",
        "",
        "| Mutator | Count |",
        "|---|---|",
    ]
    for m, n in by_mutator.most_common():
        lines.append(f"| {m} | {n} |")

    lines += ["", "## Failures (action required)", ""]
    if not fail:
        lines.append("_None — every assertion passed or was informational._")
    else:
        lines.append("| Mutator | Variant | Status | Note |")
        lines.append("|---|---|---|---|")
        for f in fail:
            lines.append(f"| {f.mutator} | `{f.label}` | {f.status} | {f.note} |")

    lines += ["", "## Informational (manual verification)", ""]
    if info:
        lines.append("| Mutator | Variant | Status | Note |")
        lines.append("|---|---|---|---|")
        for f in info:
            lines.append(f"| {f.mutator} | `{f.label}` | {f.status} | {f.note} |")

    return "\n".join(lines)
