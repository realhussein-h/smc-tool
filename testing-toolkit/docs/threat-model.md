# BBH Mobile App — Threat Model Reference

Categorized after MASVS (Mobile Application Security Verification Standard).
Use this as the worksheet for the security review pass; each row is a probe
to run, what tool/method, and what evidence to file.

Severity scale: **S0** fund loss / **S1** ledger inconsistency / **S2** data leak / **S3** UX-only.

---

## MSTG-AUTH — Authentication & session

| Probe | Method | Pass criteria | Severity if fail |
|---|---|---|---|
| Session token rotation on login | mitmproxy capture: log in, log out, log in again — token must change | Token differs between sessions | S2 |
| Session invalidation on logout | After logout, replay last authenticated request via proxy_replay | Returns 401 | S2 |
| Multi-device session handling | Log in on device A, then device B — does A get invalidated? Compare with security policy | Behavior matches stated policy | S2 |
| PIN brute-force throttling | Try 100 wrong PINs in a row | Account locked or rate-limited | S0 |
| Password reset email enumeration | Submit reset for known + unknown email | Same response either way | S2 |
| Token expiry | Wait past stated lifetime, replay request | 401 | S2 |

## MSTG-NETWORK — Transport security

| Probe | Method | Pass criteria | Severity if fail |
|---|---|---|---|
| TLS pinning present | Install mitmproxy CA on device, route app traffic | App refuses to connect | S2 if absent |
| All money endpoints use HTTPS | Inspect captured flows; flag any `http://` | All HTTPS | S0 if absent |
| Cleartext fallback | Send a 301 to http:// from proxy | App refuses to follow | S0 |

## MSTG-STORAGE — On-device storage

| Probe | Method | Pass criteria | Severity if fail |
|---|---|---|---|
| Auth tokens stored in Keychain (iOS) / Keystore (Android), not plist/SharedPrefs | objection / Frida on jailbroken/rooted device | Tokens only in OS-protected store | S0 |
| App DB does not contain plaintext PII | Pull `/private/var/.../bundle/Documents/*.db` | Encrypted or hashed | S2 |
| Balance values not in OS clipboard | Long-press on balance display | Either no copy option or copies redacted | S3 |
| Backgrounded app screenshot redacted | Background the app while balance is on screen, inspect iOS App Switcher | Blur or placeholder over money UI | S2 |
| Logs / Sentry / Crashlytics free of money data | Trigger a few flows with logging on, inspect logs | No raw amounts, account IDs, or PII | S2 |

## MSTG-PLATFORM — Platform interaction

| Probe | Method | Pass criteria | Severity if fail |
|---|---|---|---|
| Deep links require auth | Open `bbh://wallet/withdraw?amount=999` while logged out | Lands on login, not the action | S0 |
| Deep links can't bypass confirmation | Open a deep link that pre-fills a transfer | Still requires Confirm tap | S0 |
| Pasteboard sniffing | Copy something else into clipboard before opening app, inspect logs | App doesn't auto-read clipboard | S2 |
| WebViews don't expose JS bridge to user content | If WebViews exist, attempt JS injection | No JS bridge to native | S0 |

## MSTG-CODE — Code & resilience

| Probe | Method | Pass criteria | Severity if fail |
|---|---|---|---|
| Root / jailbreak detection | Install on jailbroken iPhone or rooted Android | App warns or refuses | S2 |
| Debugger detection | Attach lldb/gdb/Frida | App warns or terminates | S2 |
| Certificate pinning bypass via Frida | Run objection's `ios sslpinning disable` / Android equivalent | Pinning still effective (secondary check) | S0 if bypass succeeds |

## Money-flow (custom — not in MASVS)

| Probe | Tool | Expected | Severity |
|---|---|---|---|
| Decimal precision on every money field | `decimal_fuzzer` against each captured endpoint | All `accept_exact` payloads stored exactly; all `reject` payloads return 4xx | S0 / S1 |
| Idempotency-key enforcement on POSTs | `proxy_replay --mutators idempotency` | Reuse with mutated body returns 409 | S0 |
| Concurrent same-key replay | `proxy_replay --mutators concurrency --concurrency 100` | Wallet moves once for one key | S0 |
| IDOR on user_id field | `proxy_replay --mutators idor` | All swaps return 401/403/404 | S0 |
| Stale-rate replay | `proxy_replay --mutators stale_rate` | Order with old rate_id returns 409 | S0 / S1 |
| Negative-amount tampering | `decimal_fuzzer` covers via `-1`, `-100`, etc. | Server returns 400 | S0 |
| Race-to-zero withdrawal | dual_device_race with `withdraw_overdraft.yaml` on both devices simultaneously | Exactly one succeeds | S0 |
| Gift-then-spend race | `gift_double_spend.yaml` flow | Sell rejected with insufficient-gold | S0 |
| Failed transaction rollback | `airplane_mid_confirm.yaml` | Wallet + ledger consistent post-recovery | S0 |
| Client-computed totals trusted by server | mitmproxy intercept and tamper `total` / `cost` field if present | Server recomputes, ignores client total | S0 |

---

## How to file a finding

For each failure:
1. Capture: device, OS version, app build number, account ID, UTC timestamp.
2. Evidence: screen recording (Maestro produces these automatically) + the proxy capture or HTTP body.
3. Wallet state before / after on both accounts involved.
4. Severity (S0–S3).
5. Suggested fix or mitigation.

S0 + S1 findings should become permanent regression scenarios — add the
proxy_replay capture or Maestro flow to the toolkit and re-run on every release.
