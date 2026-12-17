#!/usr/bin/env bash
# Source from a scenario runner to start its stack once when needed.

managed_stack_pid=""
managed_stack_log=""
managed_stack_reused=false

stack_running() {
  [[ "$(docker container inspect -f '{{.State.Running}}' "$1" 2>/dev/null || true)" == true ]]
}

stop_managed_stack() {
  if [[ -n "${managed_stack_pid}" ]]; then
    kill -TERM "${managed_stack_pid}" 2>/dev/null || true
    wait "${managed_stack_pid}" 2>/dev/null || true
    managed_stack_pid=""
  fi
}

ensure_stack() {
  local perception="$1" control="$2" decision="$3" launcher="$4"
  local scenario="$5" batch="$6" status attempt
  if stack_running "${perception}" && stack_running "${control}" &&
     stack_running "${decision}"; then
    managed_stack_reused=true
    echo "Using the running stack and its loaded map."
    return 0
  fi
  if stack_running "${perception}" || stack_running "${control}" ||
     stack_running "${decision}"; then
    echo "A partial stack is running; stop it before starting ${scenario}." >&2
    return 1
  fi

  managed_stack_log="${batch}/stack-launch.log"
  managed_stack_reused=false
  echo "Starting the map and stack once for ${scenario}."
  KATECH_LOG_DIR="${batch}/stack-logs" "${launcher}" "${scenario}" \
    >"${managed_stack_log}" 2>&1 &
  managed_stack_pid=$!
  trap stop_managed_stack EXIT
  for ((attempt=0; attempt<${SCENARIO_MAP_READY_TIMEOUT_S:-120}; attempt++)); do
    if ! kill -0 "${managed_stack_pid}" 2>/dev/null; then
      wait "${managed_stack_pid}" 2>/dev/null || true
      echo "Stack startup failed; see ${managed_stack_log}" >&2
      tail -20 "${managed_stack_log}" >&2
      return 1
    fi
    if stack_running "${decision}"; then
      status="$(docker logs --tail 400 "${decision}" 2>&1 |
        grep -E 'PLAA_MAP (ready|decode_failed)' | tail -1 || true)"
      if [[ "${status}" == *'PLAA_MAP ready'* ]] &&
         stack_running "${perception}" && stack_running "${control}"; then
        echo "Map ready; starting ${scenario} runs."
        return 0
      fi
      if [[ "${status}" == *'PLAA_MAP decode_failed'* ]]; then
        echo "AA map load failed (${status}); see ${managed_stack_log}" >&2
        return 1
      fi
    fi
    sleep 1
  done
  echo "Timed out waiting for the AA map; see ${managed_stack_log}" >&2
  return 1
}
