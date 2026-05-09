"""IDOR probes: rotate user_id / sender / recipient fields so the captured
session/cookie ends up acting on a *different* user. A correctly-built backend
ties operations to the authenticated principal and refuses cross-account
references with 403/404. Server that happily processes the swap is leaking
authorization."""
from __future__ import annotations

from copy import deepcopy
from typing import Iterable
from urllib.parse import urlparse, urlunparse

from ..capture import CapturedRequest
from ._helpers import freshen_idempotency_key
from .base import Mutator, Variant

USER_FIELDS = ("user_id", "userId", "account_id", "accountId", "sender", "from_user")
VICTIM_USER = "__intruder_target__"


def _swap_in_body(body: dict) -> tuple[dict, str | None]:
    out = deepcopy(body)
    swapped = None
    for f in USER_FIELDS:
        if f in out:
            out[f] = VICTIM_USER
            swapped = f
            break
    return out, swapped


_ENDPOINT_KEYWORDS = frozenset({
    "deposit", "withdraw", "balance", "send", "checkout", "physical",
    "live", "history", "ledger", "limit", "market", "cancel",
})


def _looks_like_endpoint(seg: str) -> bool:
    return seg.lower() in _ENDPOINT_KEYWORDS


def _swap_in_path(url: str) -> tuple[str, bool]:
    """If a URL path looks like /wallet/{id} or /users/{id}/..., swap the id.
    Skip when the segment after the resource name is a known endpoint verb,
    not an ID — otherwise we'd false-positive on /wallet/deposit etc."""
    u = urlparse(url)
    parts = u.path.split("/")
    swapped = False
    for i, seg in enumerate(parts):
        if seg in ("wallet", "wallets", "user", "users", "account", "accounts"):
            if i + 1 < len(parts) and parts[i + 1] and not parts[i + 1].startswith("_"):
                if _looks_like_endpoint(parts[i + 1]):
                    continue
                parts[i + 1] = VICTIM_USER
                swapped = True
                break
    new_path = "/".join(parts)
    return urlunparse(u._replace(path=new_path)), swapped


class IDORMutator(Mutator):
    name = "idor"

    def variants(self, req: CapturedRequest) -> Iterable[Variant]:
        # body-level swap
        if isinstance(req.body, dict):
            new_body, field = _swap_in_body(req.body)
            if field is not None:
                v = deepcopy(req)
                v.body = new_body
                v.headers = freshen_idempotency_key(v.headers, "idor-body")
                def chk(status, body):
                    ok = status in (401, 403, 404)
                    return {"pass": ok,
                            "note": "rejected cross-user reference" if ok
                                    else f"server processed body-IDOR (status {status}, field={field})"}
                yield Variant(label=f"idor:body:{field}", request=v, check=chk)

        # path-level swap
        new_url, swapped = _swap_in_path(req.url)
        if swapped:
            v = deepcopy(req)
            v.url = new_url
            v.headers = freshen_idempotency_key(v.headers, "idor-path")
            def chk(status, body):
                ok = status in (401, 403, 404)
                return {"pass": ok,
                        "note": "rejected cross-user URL" if ok
                                else f"server returned data for foreign user (status {status})"}
            yield Variant(label="idor:path", request=v, check=chk)
