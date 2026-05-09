# Round-2 access asks

The toolkit ships with what's possible from black-box mobile + 2 test accounts.
Each item below dramatically widens what we can verify. Listed roughly in
"highest leverage per minute of access" order.

## 1. mitmproxy / Burp captures of every happy-path flow

**Why:** every other tool here multiplies in usefulness once we have real
captures. Without captures, the toolkit can only run against the bundled
reference backend.

**Effort for you:** 30–60 minutes once. Install mitmproxy CA on a TestFlight
device, route through `mitmweb`, perform each of the 12 flows once, save each
as `.mitm` or HAR.

**What it unlocks:** real targets for `proxy_replay` (every mutator becomes
real), real endpoints for `decimal_fuzzer`, evidence for the threat-model's
"is HTTPS used everywhere" / "is pinning enforced" rows.

## 2. OpenAPI spec or Postman collection

**Why:** lets the toolkit auto-discover every money-bearing endpoint instead
of relying on captures. Enables coverage analysis ("we tested 12 of 18
endpoints").

**Effort for you:** export from your API gateway / Swagger UI, share file.

## 3. Idempotency-key contract documentation

**Why:** the proxy_replay idempotency mutator currently makes assumptions
(409 on body-mismatch, cached response on key-only replay). If your contract
differs (e.g., 422, or accept-and-discard), we need to align.

**Effort for you:** write 2–5 sentences.

## 4. Backend ledger source code (read-only)

**Why:** lets us answer the questions the black-box tools can only hint at:
- Are amounts stored as `Decimal` / `Numeric` or `Float`?
- Are wallet mutations inside a single DB transaction?
- Are there `SELECT ... FOR UPDATE` or optimistic-locking checks?
- How is the rate-staleness window enforced?

**Effort for you:** grant read access to repo or share a tarball.

## 5. Staging API endpoint + service tokens

**Why:** unlocks real load testing — k6 / Locust at hundreds of RPS — instead
of dual-device manual races. Required to characterize timeout behavior,
connection pool exhaustion, ledger lock contention.

**Effort for you:** spin up a staging env (or confirm TestFlight already
points at one), share a service-account token good for the test accounts.

## 6. Sentry / Crashlytics access (read-only)

**Why:** crashes during `decimal_edge_inputs.yaml` and other edge-case flows
go to your error tracker. Reading them lets us reproduce and patch.

**Effort for you:** invite reader account.

## 7. Rate-feed integration details

**Why:** stale-rate mutator currently hard-codes `rate_id=1`. If your live
feed uses signed prices, ttls, or a sequence number, we can write a more
realistic stale-replay test.

**Effort for you:** brief description of the feed contract.

---

When any of these become available, reopen the relevant tool and we can write
the exact tests they enable in a follow-up session.
