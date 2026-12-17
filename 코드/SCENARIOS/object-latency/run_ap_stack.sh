#!/usr/bin/env bash
# Keep one instrumented AP stack running for independent object latency tests.
set -euo pipefail

base="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
scenario="${1:?usage: run_ap_stack.sh URB-03|HWY-03}"
case "${scenario}" in
  URB-03) launcher="${base}/SCENARIOS/town01-urban/run_rviz.sh" ;;
  HWY-03) launcher="${base}/SCENARIOS/town06-highway/run_rviz.sh" ;;
  *) echo "Object latency test supports URB-03 and HWY-03." >&2; exit 2 ;;
esac

export INTEGRATED_IMAGE="${INTEGRATED_IMAGE:-decision-ap-integrated:five-stage-20261217}"
export PLAA_OBJECT_LATENCY=1
export KATECH_LOG_DIR="${base}/logs/object-latency/${scenario}/ap"
mkdir -p "${KATECH_LOG_DIR}"
echo "Starting AP stack for ${scenario}; keep this terminal open."
exec "${launcher}" "${scenario}"
