#!/usr/bin/env bash
# Start the native image with trajectory output instrumentation.
set -euo pipefail

base="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
export NATIVE_DECISION_IMAGE=decision-latency:output-20261217
exec "${base}/run_native_stack.sh" "$@"
