#!/usr/bin/env bash
# Run the same Maestro flow on two devices simultaneously, capturing reports
# from each. Used to surface dual-device race conditions (gift-to-same-target,
# parallel withdrawals, etc.).
#
# Usage:
#   ./dual_device_race.sh <flow.yaml> <device-a-id> <device-b-id>
#
# Discover device IDs with: maestro devices

set -euo pipefail

if [[ $# -ne 3 ]]; then
    echo "usage: $0 <flow.yaml> <device-a-id> <device-b-id>" >&2
    exit 2
fi

FLOW="$1"
DEV_A="$2"
DEV_B="$3"
STAMP=$(date -u +"%Y%m%dT%H%M%SZ")
OUT_DIR="reports/${STAMP}_$(basename "$FLOW" .yaml)"
mkdir -p "$OUT_DIR/A" "$OUT_DIR/B"

# Source env so flows have selectors
if [[ -f config.env ]]; then
    # shellcheck disable=SC1091
    source config.env
fi

echo "running $FLOW on $DEV_A and $DEV_B in parallel..."

maestro --device "$DEV_A" test --output "$OUT_DIR/A" "$FLOW" \
    > "$OUT_DIR/A.log" 2>&1 &
PID_A=$!

maestro --device "$DEV_B" test --output "$OUT_DIR/B" "$FLOW" \
    > "$OUT_DIR/B.log" 2>&1 &
PID_B=$!

wait $PID_A; STATUS_A=$?
wait $PID_B; STATUS_B=$?

echo "device A exit: $STATUS_A   (log: $OUT_DIR/A.log)"
echo "device B exit: $STATUS_B   (log: $OUT_DIR/B.log)"
echo "reports under: $OUT_DIR/"
echo
echo "Manual verification:"
echo "  - Compare ledger / wallet state for both accounts after the run."
echo "  - For races (deposit, gift, sell), exactly one should win OR the result"
echo "    should be deterministic (e.g. both deposits credited if no idem-key)."
echo "  - If both succeeded when only one should — that's a bug."
