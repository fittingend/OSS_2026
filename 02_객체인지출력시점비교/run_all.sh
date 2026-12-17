#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
[[ $# -le 2 && ${1:-} == HWY ]] || { echo "usage: run_all.sh HWY [repeat_count]" >&2; exit 2; }
"${project_dir}/run_scenario.sh" HWY-03 "${2:-5}"
"${project_dir}/compare_output_latency.py"
"${project_dir}/plot_output_latency.py"
