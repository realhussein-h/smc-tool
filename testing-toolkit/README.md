# Baghdad Bullion House — Testing Toolkit

Four runnable tools for stress-testing and security-reviewing the BBH bullion-trading mobile app (iOS TestFlight + Android, test mode). Designed to bootstrap from a single mitmproxy capture per flow — once captured, everything is automated.

## Layout

| Tool | Path | What it does |
|---|---|---|
| Reference backend | `reference_backend/` | A correct FastAPI implementation of wallet / order / gold-trading flows. Doubles as a target for the other tools and as a yardstick to compare app behavior against. |
| Decimal/money fuzzer | `decimal_fuzzer/` | Feeds 200+ pathological decimal inputs (locale separators, Unicode digits, scientific notation, overflow, precision attacks) at any HTTP endpoint or local function. |
| Proxy-replay attack harness | `proxy_replay/` | Loads a mitmproxy `.flow` / HAR capture and replays each money-bearing request with concurrency, idempotency-key tampering, decimal payload substitution, stale-rate replay, and IDOR fuzzing. |
| Mobile UI automation | `mobile/maestro/` | Maestro YAML flows that drive the iOS + Android apps: deposit, withdraw, gift, limit orders, decimal-edge inputs, airplane-mode mid-confirm, dual-device race conditions. |

## Quick start

```bash
make install     # create .venv, install all three Python packages editable
make test        # run all pytest suites
make demo        # boot reference backend on :8000, run fuzzer + replay against it
```

## Per-tool entry points

After `make install`, all three CLIs are on PATH inside `.venv/bin`:

```bash
.venv/bin/proxy-replay   --help
.venv/bin/decimal-fuzz   --help
.venv/bin/ref-backend    --help     # also: uvicorn reference_backend.app.main:app
```

Or invoke as modules:

```bash
.venv/bin/python -m proxy_replay   --capture deposit.mitm --concurrency 100
.venv/bin/python -m decimal_fuzzer --target http://localhost:8000/wallet/deposit --field amount --account demo
.venv/bin/python -m reference_backend.app.main
```

Mobile flows (require Maestro on a host with a connected device):

```bash
cd mobile/maestro
cp config.env.example config.env       # fill in BUNDLE_ID + selectors via maestro studio
maestro test flows/
```

## Workflow against the real app

1. **Capture happy-path traffic** — install mitmproxy CA on a test device, route TestFlight build through it, perform each of the 12 flows once, save each as a `.flow` file.
2. **Feed captures to `proxy_replay`** — concurrency, idempotency, decimal, IDOR, stale-rate mutators run automatically.
3. **Cross-check observable behavior** against `reference_backend` chaos test results — any divergence is a finding.
4. **Run `decimal_fuzzer`** at every money-bearing endpoint discovered during capture.
5. **Run Maestro flows** against TestFlight build + Android build to surface UI-level race conditions (double-tap, airplane-mode mid-confirm, dual-device).
6. **Review** `docs/threat-model.md` for security probes that are still manual (mostly storage/keychain inspection on jailbroken/rooted devices).

## What the toolkit cannot do

- Bypass certificate pinning (if the BBH app pins, captures fail; that itself is a finding to record).
- Test scenarios that require backend code review (atomicity proofs, ledger schema, race conditions inside a single DB transaction).
- Drive Maestro from this container — Maestro requires a host with a connected/simulator device.

See `docs/round2-asks.md` for the access list that unlocks deeper testing.
