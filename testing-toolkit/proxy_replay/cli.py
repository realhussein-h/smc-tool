"""proxy_replay CLI.

    python -m proxy_replay --capture deposit.har --base http://localhost:8000 \\
        --concurrency 100 --mutators all --out report.md
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import click

from .capture import filter_money, load
from .mutators import ALL as ALL_MUTATORS
from .report import to_json, to_markdown
from .runner import run as run_async


def _expand_mutators(spec: str) -> list[str]:
    if spec == "all":
        return list(ALL_MUTATORS.keys())
    return [s.strip() for s in spec.split(",") if s.strip()]


@click.command()
@click.option("--capture", "capture_path", required=True,
              type=click.Path(exists=True, dir_okay=False),
              help="HAR / mitmproxy / json capture file")
@click.option("--base", default=None,
              help="Re-host captured requests against this base (e.g. http://localhost:8000)")
@click.option("--mutators", default="all",
              help="Comma-separated mutator names or 'all'")
@click.option("--concurrency", default=50, type=int,
              help="Fanout factor for the concurrency mutator")
@click.option("--money-only/--all-endpoints", default=True,
              help="Only mutate requests that look like money-bearing endpoints")
@click.option("--out", default="-", help="Markdown report (- = stdout)")
@click.option("--json-out", default=None, help="Optional JSON findings path")
def main(capture_path, base, mutators, concurrency, money_only, out, json_out):
    requests = load(capture_path)
    if money_only:
        requests = filter_money(requests)
    if not requests:
        click.echo("no requests after filtering — try --all-endpoints", err=True)
        sys.exit(2)

    selected = _expand_mutators(mutators)
    unknown = [m for m in selected if m not in ALL_MUTATORS]
    if unknown:
        click.echo(f"unknown mutators: {unknown}", err=True)
        sys.exit(2)

    pairs = []
    for r in requests:
        for name in selected:
            mut = ALL_MUTATORS[name]()
            for v in mut.variants(r):
                pairs.append((name, v))

    if not pairs:
        click.echo("no variants generated; check that mutators apply to your capture",
                   err=True)
        sys.exit(2)

    findings = asyncio.run(run_async(pairs, base=base, concurrency_n=concurrency))

    md = to_markdown(findings, capture_path, base)
    if out == "-":
        click.echo(md)
    else:
        Path(out).write_text(md)
        click.echo(f"wrote {out}", err=True)
    if json_out:
        Path(json_out).write_text(to_json(findings))
        click.echo(f"wrote {json_out}", err=True)

    if any(f.passed is False for f in findings):
        sys.exit(1)


if __name__ == "__main__":
    main()
