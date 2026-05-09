# Mobile UI automation — Maestro flows

Maestro flows that drive the BBH iOS + Android apps through every critical
flow. Same YAML works on both platforms.

## One-time setup (per developer machine)

1. **Install Maestro** ( https://maestro.mobile.dev ):
   ```bash
   curl -fsSL "https://get.maestro.mobile.dev" | bash
   ```
2. **Connect a device or start a simulator** with the BBH TestFlight build
   installed. iOS Simulator works; for Android, an emulator with the Android
   debug bridge enabled works too.
3. **Discover the bundle ID** of the BBH app (e.g. `com.baghdadbullion.bbh`).
4. **Capture screen selectors** by recording one happy-path session:
   ```bash
   maestro studio
   ```
   Maestro Studio inspects the device and gives you the exact `id:` / `text:`
   selectors for every button/field. Paste them into `config.env` (see below)
   and into the `${PLACEHOLDER}` slots in `flows/*.yaml`.
5. **Copy the env template:**
   ```bash
   cp config.env.example config.env
   # then edit config.env to fill in BUNDLE_ID, TEST_USER_A, TEST_USER_B,
   # SELECTOR_LOGIN_EMAIL, etc.
   ```

## Running

Single flow:
```bash
maestro test flows/deposit_happy.yaml
```

All flows:
```bash
maestro test flows/
```

Generate a video + screenshot trail:
```bash
maestro test --output ./reports/ flows/deposit_double_submit.yaml
```

## Dual-device race conditions

The `flows/dual_device_race.sh` wrapper runs the same scenario on two devices
simultaneously. You'll need both devices visible to `maestro devices`:

```bash
maestro devices
./flows/dual_device_race.sh \
  flows/gift_send.yaml \
  device-a-id \
  device-b-id
```

This is how to surface things like:
- Both users gift to the same recipient at exactly the same time.
- One user attempts to spend the same gold both as a gift and as a sell.
- Both devices submit a withdrawal that together exceeds balance.

## What the flows cover (1:1 with the test plan's 12 critical flows)

| Flow file | Coverage |
|---|---|
| `login.yaml` | Login (used as a `runFlow` prerequisite by the rest) |
| `deposit_happy.yaml` | Money deposit happy path |
| `deposit_double_submit.yaml` | Confirm-button rapid double-tap |
| `withdraw_overdraft.yaml` | Withdraw > balance |
| `gift_send.yaml` | Send gold gift to another user |
| `gift_double_spend.yaml` | Gift then immediately try to spend same amount |
| `limit_create_cancel.yaml` | Create limit order, then cancel |
| `buy_market.yaml`, `sell_market.yaml` | Direct buy/sell against current rate |
| `decimal_edge_inputs.yaml` | Try `0.0000001`, `1,5`, locale separators in amount field |
| `airplane_mid_confirm.yaml` | Toggle airplane mode mid-transaction |
| `physical_checkout_cash.yaml`, `physical_checkout_metal.yaml` | Physical gold checkout, both payment methods |

## What this CANNOT do from the toolkit

Maestro must run on a host with a connected device — it cannot run from inside
this toolkit's CI container. Treat these flows as the deliverable; running
them is an on-host activity for QA.
