#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
group="${1:?usage: run_all.sh URB|HWY [repeat_count]}"
repeat_count="${2:-5}"
case "${group}" in
  URB) scenarios=(URB-01 URB-02 URB-03) ;;
  HWY) scenarios=(HWY-01 HWY-02 HWY-03) ;;
  *) echo "Unknown scenario group: ${group}" >&2; exit 2 ;;
esac
[[ $# -le 2 ]] || { echo "usage: run_all.sh URB|HWY [repeat_count]" >&2; exit 2; }
for scenario in "${scenarios[@]}"; do
  "${project_dir}/run_scenario.sh" "${scenario}" "${repeat_count}"
done
"${project_dir}/trajectory_period.py"
"${project_dir}/plot_trajectory_frequency.py"
