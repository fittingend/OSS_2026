#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
group="${1:-}"
group="${group^^}"
[[ $# -le 3 && ( "$group" == URB || "$group" == HWY ) ]] || {
  echo "usage: run_all.sh URB|HWY [repeat_count] [duration_s]" >&2; exit 2;
}
for scenario in "$group"-{01,02,03}; do
  "${project_dir}/run_scenario.sh" "$scenario" "${2:-5}" "${3:-}"
done
shopt -s nullglob
status=0
for scenario in "$group"-{01,02,03}; do
  directory="${project_dir}/results/$scenario"
  ap_runs=("$directory"/run-*-ap)
  native_runs=("$directory"/run-*-native)
  if (( ${#ap_runs[@]} > 0 && ${#ap_runs[@]} == ${#native_runs[@]} )); then
    "${project_dir}/compare_trajectories.py" "$scenario" || status=1
  else
    echo "$scenario: AP=${#ap_runs[@]}, native=${#native_runs[@]}. Collect equal run counts to compare."
  fi
done
exit "$status"
