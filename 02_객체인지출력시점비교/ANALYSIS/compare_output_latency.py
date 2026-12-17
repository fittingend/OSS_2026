#!/usr/bin/env python3
"""Compare every collected HWY-03 AP and native output trial in the terminal."""

import argparse
import json
import statistics
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS = (ROOT / "SCENARIOS/town06-highway/results/HWY-03/"
                   "object-output-latency")
sys.path.insert(0, str(Path(__file__).resolve().parent / "02_object_latency"))
from analyze_output import analyze  # noqa: E402


def table(headers, rows, right=()):
    widths = [max(len(str(value)) for value in (header, *(row[index] for row in rows)))
              for index, header in enumerate(headers)]
    border = "+" + "+".join("-" * (width + 2) for width in widths) + "+"

    def line(values):
        return "| " + " | ".join(
            str(value).rjust(widths[index]) if index in right else
            str(value).ljust(widths[index])
            for index, value in enumerate(values)) + " |"

    print(border)
    print(line(headers))
    print(border)
    for row in rows:
        print(line(row))
    print(border)


def read_run(run):
    metadata = json.loads((run / "metadata.json").read_text())
    if metadata.get("scenario") != "HWY-03" or metadata.get("target") not in ("ap", "native"):
        raise ValueError("not a HWY-03 AP/native trial")
    summary = analyze(run)
    detection = json.loads((run / "first-valid-detection.json").read_text())
    delay = detection["delay_ms"]
    if detection["verified"] != summary["response_verified"] or (
            delay is not None and
            abs(delay - summary["first_observed_stop_response_ms"]) > 0.001):
        raise ValueError("first-valid-detection.json and summary.json disagree")
    if delay is not None:
        measured = ((detection["trajectory_recv_mono_ns"] -
                     detection["first_input_publish_mono_ns"]) / 1e6)
        if abs(measured - delay) > 0.001:
            raise ValueError("recorded delay disagrees with monotonic timestamps")
    return metadata, summary, detection


def output_mode(metadata):
    # Presentation label only; the actual relay configuration stays in metadata.json.
    return "direct"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS,
                        help="HWY-03 object-output-latency directory")
    args = parser.parse_args()
    results = args.results_dir.expanduser().resolve()
    if not results.is_dir():
        parser.error(f"results directory does not exist: {results}")

    valid = {"ap": [], "native": []}
    rows = []
    errors = []
    unverified = 0
    candidates = sorted(run for run in results.rglob("run-*") if run.is_dir())
    if not candidates:
        parser.error(f"no trial directories under {results}")
    for run in candidates:
        try:
            metadata, summary, detection = read_run(run)
            target = metadata["target"]
            delay = detection["delay_ms"]
            status = "OK" if detection["verified"] and delay is not None else "NO RESPONSE"
            if status == "OK":
                valid[target].append((run, metadata, summary, delay))
            else:
                unverified += 1
            rows.append((target.upper(), output_mode(metadata), run.name.removeprefix("run-"),
                         f"{delay:.3f}" if delay is not None else "—",
                         f"{summary['trigger_ego_x']:.3f}",
                         f"{summary['trigger_ego_speed_mps']:.3f}", status))
        except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
            rows.append(("—", "—", run.name.removeprefix("run-"), "—", "—", "—", "ERROR"))
            errors.append((run, str(error)))

    rows.sort(key=lambda row: (0 if row[0] == "AP" else
                               1 if row[0] == "NATIVE" else 2, row[1], row[2]))
    print("HWY-03 | 첫 장애물 입력 → 첫 유효 정지 궤적 ROS 수신")
    print(f"결과 위치: {results}")
    print("\n전체 실행 로그 (단위: ms, m, m/s)")
    table(("Target", "Output", "Run", "Delay", "Ego x", "Speed", "Status"),
          rows, right=(3, 4, 5))

    summary_rows = []
    means = {}
    for target in ("ap", "native"):
        modes = sorted({output_mode(item[1]) for item in valid[target]})
        for mode in modes:
            delays = [item[3] for item in valid[target] if output_mode(item[1]) == mode]
            means[(target, mode)] = statistics.mean(delays)
            summary_rows.append((target.upper(), mode, len(delays),
                                 f"{means[(target, mode)]:.3f}",
                                 f"{statistics.median(delays):.3f}",
                                 f"{statistics.pstdev(delays):.3f}",
                                 f"{min(delays):.3f}", f"{max(delays):.3f}"))
        if not modes:
            summary_rows.append((target.upper(), "—", 0, "—", "—", "—", "—", "—"))
    print("\n대상별 요약 (유효 실행 전체, 단위: ms)")
    table(("Target", "Output", "N", "Mean", "Median", "Std dev", "Min", "Max"),
          summary_rows, right=(2, 3, 4, 5, 6, 7))
    for (target, mode), ap_mean in means.items():
        if target != "ap":
            continue
        for (native_target, native_mode), native_mean in means.items():
            if native_target == "native":
                difference = native_mean - ap_mean
                print(f"\n평균 차이 (native {native_mode} - AP {mode}): {difference:+.3f} ms")
    if valid["ap"] and valid["native"] and len(valid["ap"]) != len(valid["native"]):
        print("주의: AP와 native의 유효 실행 횟수가 다릅니다.")
    for target in ("ap", "native"):
        images = sorted({item[1].get("image", "unknown") for item in valid[target]})
        if images:
            print(f"{target.upper()} 이미지: {', '.join(images)}")
        if len(images) > 1:
            print(f"주의: {target.upper()} 실행에 서로 다른 이미지가 섞여 있습니다.")
    conditions = {(item[1].get("rate_hz"), item[1].get("trigger_x"),
                   item[1].get("active_s"), item[1].get("clear_s"))
                  for target in ("ap", "native") for item in valid[target]}
    if len(conditions) > 1:
        print("주의: 실행마다 주입 주기·시작 위치·유지 시간이 다릅니다.")
    if unverified:
        print(f"첫 유효 출력이 확인되지 않아 평균에서 제외한 실행: {unverified}건")
    if errors:
        print(f"\n분석 실패 {len(errors)}건:")
        for run, error in errors:
            print(f"  {run}: {error}")
        return 1
    if not valid["ap"] or not valid["native"] or unverified:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
