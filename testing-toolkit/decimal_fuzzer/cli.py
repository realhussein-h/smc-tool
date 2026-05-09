"""decimal_fuzzer CLI.

Examples:
    python -m decimal_fuzzer --target http://localhost:8000/wallet/deposit \\
        --field amount --account demo

    python -m decimal_fuzzer --target http://localhost:8000/wallet/deposit \\
        --field amount --balance-url http://localhost:8000/wallet/demo \\
        --extra '{"user_id": "demo"}' --out report.md
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from .report import to_json, to_markdown
from .runner import run_http


@click.command()
@click.option("--target", required=True, help="POST URL to fuzz")
@click.option("--field", required=True, help="JSON field whose value gets the payload")
@click.option("--account", default=None, help="user_id to thread into request body and balance URL")
@click.option("--balance-url", default=None,
              help="GET URL that returns {cash|balance|...}; if omitted, --account is used to derive http://<host>/wallet/<account>")
@click.option("--extra", default="{}", help="JSON object merged into the request body")
@click.option("--header", "headers", multiple=True, help="key:value (repeatable)")
@click.option("--out", default="-", help="markdown report output path (- = stdout)")
@click.option("--json-out", default=None, help="optional JSON results path")
def main(target, field, account, balance_url, extra, headers, out, json_out):
    extra_body = json.loads(extra)
    if account and "user_id" not in extra_body:
        extra_body["user_id"] = account
    if balance_url is None and account:
        # derive balance URL from target host
        from urllib.parse import urlparse
        u = urlparse(target)
        balance_url = f"{u.scheme}://{u.netloc}/wallet/{account}"
    hdr = {}
    for h in headers:
        if ":" not in h: continue
        k, v = h.split(":", 1); hdr[k.strip()] = v.strip()

    results = run_http(target, field, balance_url=balance_url,
                       extra_body=extra_body, headers=hdr)
    md = to_markdown(results, target)
    if out == "-":
        click.echo(md)
    else:
        Path(out).write_text(md)
        click.echo(f"wrote {out}", err=True)
    if json_out:
        Path(json_out).write_text(to_json(results))
        click.echo(f"wrote {json_out}", err=True)

    bugs = sum(1 for r in results if r.bug)
    if bugs:
        sys.exit(1)


if __name__ == "__main__":
    main()
