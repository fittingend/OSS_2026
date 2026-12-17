#!/usr/bin/env bash
# Start the AP image selected for the continuous output trial.
set -euo pipefail

base="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
scenario="${1:?usage: run_output_ap_stack.sh HWY-03}"
case "${scenario}" in
  HWY-03) export INTEGRATED_IMAGE=decision-ap-integrated:map-retry-20261217 ;;
  *) echo "Unsupported scenario: ${scenario}" >&2; exit 2 ;;
esac
exec "${base}/run_ap_stack.sh" "${scenario}"
