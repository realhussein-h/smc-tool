"""Markdown + JSON report. Bugs (verdict.bug=True) are listed first."""
from __future__ import annotations

import json
from collections import Counter
from typing import Iterable

from .runner import Result


def to_json(results: Iterable[Result]) -> str:
    return json.dumps([r.as_dict() for r in results], indent=2)


def to_markdown(results: list[Result], target: str) -> str:
    bugs = [r for r in results if r.bug]
    ok = [r for r in results if not r.bug]
    counter = Counter(r.verdict for r in results)

    lines = [
        f"# Decimal fuzzer report",
        "",
        f"- Target: `{target}`",
        f"- Payloads run: **{len(results)}**",
        f"- Bugs flagged: **{len(bugs)}**",
        "",
        "## Verdict counts",
        "",
        "| Verdict | Count |",
        "|---|---|",
    ]
    for v, n in counter.most_common():
        lines.append(f"| {v} | {n} |")
    lines += ["", "## Bugs", ""]
    if not bugs:
        lines.append("_None — every payload was either accepted exactly or rejected cleanly._")
    else:
        lines.append("| Payload | HTTP | Verdict | Note |")
        lines.append("|---|---|---|---|")
        for r in bugs:
            lines.append(f"| `{r.payload_label}` | {r.status} | **{r.verdict}** | {r.note} |")
    lines += ["", "## All results", "",
              "| Payload | HTTP | Before | After | Verdict | Note |",
              "|---|---|---|---|---|---|"]
    for r in results:
        lines.append(
            f"| `{r.payload_label}` | {r.status} | {r.before or '-'} | {r.after or '-'} | {r.verdict} | {r.note} |"
        )
    return "\n".join(lines)
