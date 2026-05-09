"""Load captures from HAR (json) or mitmproxy `.flow` files. Both get normalized
into the same `CapturedRequest` shape so mutators don't care about the source."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


@dataclass
class CapturedRequest:
    method: str
    url: str
    headers: dict[str, str]
    body: Any | None              # parsed JSON (dict/list) if applicable, else None
    raw_body: str | None = None   # original string body
    label: str = ""               # short tag for reports (e.g. "POST /wallet/deposit")

    @property
    def path(self) -> str:
        return urlparse(self.url).path or "/"

    def with_base(self, base: str) -> "CapturedRequest":
        """Re-host the captured request against a different base URL (for replay
        against a staging or local backend instead of the original capture host)."""
        u = urlparse(self.url)
        new_url = base.rstrip("/") + (u.path or "/")
        if u.query:
            new_url += "?" + u.query
        return CapturedRequest(
            method=self.method, url=new_url, headers=dict(self.headers),
            body=self.body, raw_body=self.raw_body, label=self.label,
        )


def _is_money_endpoint(path: str) -> bool:
    p = path.lower()
    return any(seg in p for seg in (
        "wallet", "deposit", "withdraw", "gift", "order", "checkout", "rate", "balance",
    ))


def from_har(path: Path) -> list[CapturedRequest]:
    data = json.loads(Path(path).read_text())
    out: list[CapturedRequest] = []
    for entry in data.get("log", {}).get("entries", []):
        req = entry.get("request", {})
        method = req.get("method", "GET").upper()
        url = req.get("url", "")
        headers = {h["name"]: h["value"] for h in req.get("headers", [])}
        post = req.get("postData", {})
        raw = post.get("text") if post else None
        body = None
        if raw:
            try:
                body = json.loads(raw)
            except json.JSONDecodeError:
                body = None
        out.append(CapturedRequest(
            method=method, url=url, headers=headers, body=body, raw_body=raw,
            label=f"{method} {urlparse(url).path}",
        ))
    return out


def from_mitm(path: Path) -> list[CapturedRequest]:
    """Load a mitmproxy .flow / .mitm dump."""
    from mitmproxy import io as mio
    out: list[CapturedRequest] = []
    with open(path, "rb") as f:
        reader = mio.FlowReader(f)
        for flow in reader.stream():
            if not hasattr(flow, "request"):
                continue
            r = flow.request
            headers = {k: v for k, v in r.headers.items()}
            raw = r.get_text(strict=False) or None
            body = None
            if raw:
                try:
                    body = json.loads(raw)
                except json.JSONDecodeError:
                    pass
            out.append(CapturedRequest(
                method=r.method.upper(), url=r.url, headers=headers,
                body=body, raw_body=raw,
                label=f"{r.method.upper()} {urlparse(r.url).path}",
            ))
    return out


def from_json(path: Path) -> list[CapturedRequest]:
    """Custom format: a JSON list of {method, url, headers, body}. Easiest for
    hand-crafted fixtures and demo runs without setting up a real proxy."""
    data = json.loads(Path(path).read_text())
    out: list[CapturedRequest] = []
    for e in data:
        out.append(CapturedRequest(
            method=e.get("method", "GET").upper(),
            url=e["url"],
            headers=dict(e.get("headers", {})),
            body=e.get("body"),
            raw_body=json.dumps(e["body"]) if e.get("body") is not None else None,
            label=e.get("label", f"{e.get('method','GET')} {urlparse(e['url']).path}"),
        ))
    return out


def load(path: str | Path) -> list[CapturedRequest]:
    p = Path(path)
    suf = p.suffix.lower()
    if suf == ".har":
        return from_har(p)
    if suf in (".mitm", ".flow", ".flows"):
        return from_mitm(p)
    if suf == ".json":
        return from_json(p)
    raise ValueError(f"unknown capture format: {suf}")


def filter_money(reqs: list[CapturedRequest]) -> list[CapturedRequest]:
    return [r for r in reqs if _is_money_endpoint(r.path)]
