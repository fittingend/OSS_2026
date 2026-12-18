#!/usr/bin/env python3
"""Print trajectory count and period statistics from every scenario results/ run."""

import csv
import json
import statistics
import sys
import unicodedata
from pathlib import Path


RESULTS = Path(__file__).resolve().parent / "results"
SCENARIOS = ("URB-01", "URB-02", "URB-03", "HWY-01", "HWY-02", "HWY-03")


def read_stamps(run: Path) -> tuple[list[int], str]:
    stamps_csv = run / "trajectory-stamps.csv"
    if stamps_csv.is_file():
        with stamps_csv.open(newline="") as stream:
            reader = csv.DictReader(stream)
            if not {"stamp_sec", "stamp_nsec"}.issubset(reader.fieldnames or ()):
                raise ValueError(f"timestamp columns are missing: {stamps_csv}")
            stamps = [int(row["stamp_sec"]) * 1_000_000_000 + int(row["stamp_nsec"])
                      for row in reader]
        return stamps, stamps_csv.name
    frames = run / "frames.jsonl"
    if frames.is_file():
        with frames.open() as stream:
            stamps = [round(json.loads(line)["stamp_s"] * 1_000_000_000)
                      for line in stream if line.strip()]
        return stamps, frames.name
    raise ValueError(f"trajectory timestamps are missing in {run}")


def run_folders(scenario: str) -> list[Path]:
    results = RESULTS / scenario
    if not results.is_dir():
        return []
    return sorted(path for path in results.glob("**/run-*") if path.is_dir())


def is_initial_preview_gap(run: Path, scenario: str, first: int,
                           before: int, after: int) -> bool:
    """Recognize the urban five-second pose preview before the drive starts."""
    gap_s = (after - before) / 1e9
    if not scenario.startswith("URB-") or not 4.5 <= gap_s <= 6.5:
        return False
    if (before - first) / 1e9 > 15.0:
        return False
    drive_csv = run / "drive.csv"
    if not drive_csv.is_file():
        return False
    speeds = []
    with drive_csv.open(newline="") as stream:
        for row in csv.DictReader(stream):
            stamp = int(row["stamp_sec"]) * 1_000_000_000 + int(row["stamp_nsec"])
            if before <= stamp <= after:
                speeds.append(abs(float(row["speed_kph"])))
    return bool(speeds) and max(speeds) < 0.5


def valid_intervals(run: Path, scenario: str,
                    stamps: list[int]) -> tuple[list[tuple[int, int]], int]:
    """Return (ending stamp, interval) pairs used by the frequency summary."""
    intervals = []
    preview_gaps = 0
    skip_preview_recovery = False
    for before, after in zip(stamps, stamps[1:]):
        if after <= before:
            continue
        if is_initial_preview_gap(run, scenario, stamps[0], before, after):
            preview_gaps += 1
            skip_preview_recovery = True
            continue
        if skip_preview_recovery:
            skip_preview_recovery = False
            continue
        intervals.append((after, after - before))
    return intervals, preview_gaps


def analyze(scenario: str) -> tuple[int, int, int, list[int], int, int, int]:
    completed = 0
    count = 0
    measured = 0
    intervals = []
    frame_runs = 0
    incomplete = 0
    preview_gaps = 0
    for run in run_folders(scenario):
        drive_file = run / "drive.json"
        if not drive_file.is_file() and not any(
                (run / name).is_file() for name in ("trajectory-stamps.csv", "frames.jsonl")):
            incomplete += 1
            continue
        completed += 1
        stamps = []
        if (run / "trajectory-stamps.csv").is_file() or (run / "frames.jsonl").is_file():
            try:
                stamps, source = read_stamps(run)
            except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
                print(f"warning: {run}: {error}", file=sys.stderr)
            else:
                frame_runs += source == "frames.jsonl"
                if len(stamps) >= 2:
                    measured += 1
                    valid, excluded = valid_intervals(run, scenario, stamps)
                    preview_gaps += excluded
                    intervals.extend(interval for _, interval in valid)
        if drive_file.is_file():
            try:
                count += int(json.loads(drive_file.read_text())["trajectory_messages"])
            except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
                print(f"warning: {drive_file}: {error}", file=sys.stderr)
                count += len(stamps)
        else:
            count += len(stamps)
    return completed, count, measured, intervals, frame_runs, incomplete, preview_gaps


def fmt_hz(interval_ns: float | None) -> str:
    return "-" if interval_ns is None else f"{1e9 / interval_ns:.3f}"


def display_width(value: str) -> int:
    return sum(0 if unicodedata.combining(char) else
               2 if unicodedata.east_asian_width(char) in ("F", "W") else 1
               for char in value)


def table_row(values: tuple[str, ...]) -> str:
    widths = (10, 8, 9, 9, 10, 10, 10, 14)
    cells = []
    for index, (value, width) in enumerate(zip(values, widths)):
        spaces = " " * max(0, width - display_width(value))
        cells.append(value + spaces if index == 0 else spaces + value)
    return " ".join(cells)



def per_run_means(scenario: str) -> dict[int, float]:
    """Return each run number's mean trajectory output frequency in Hz.

    Each run uses exactly the same valid-interval filtering as analyze().
    Frequency is 1 / mean(interval), not the mean of instantaneous Hz values.
    The most recently named batch is used if multiple complete batches exist.
    """
    batches: dict[Path, dict[int, float]] = {}
    for run in run_folders(scenario):
        try:
            run_number = int(run.name.split("-", 1)[1])
        except (IndexError, ValueError):
            continue
        if run_number not in range(1, 6):
            continue
        try:
            stamps, _ = read_stamps(run)
            if len(stamps) < 2:
                continue
            valid, _ = valid_intervals(run, scenario, stamps)
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
            print(f"warning: {run}: {error}", file=sys.stderr)
            continue
        if not valid:
            continue
        batches.setdefault(run.parent, {})[run_number] = (
            1e9 / statistics.mean(interval for _, interval in valid))
    if not batches:
        return {}
    # Prefer the latest batch with the most measured runs to avoid mixing batches.
    complete_batches = [(batch, data) for batch, data in batches.items()
                        if len(data) == 5]
    if complete_batches:
        return max(complete_batches, key=lambda item: item[0].name)[1]
    batch, values = max(batches.items(), key=lambda item: (len(item[1]), item[0].name))
    print(f"warning: {scenario}: using partial batch {batch.name} "
          f"({len(values)}/5 measured runs)", file=sys.stderr)
    return values


def print_per_run_table() -> None:
    """Print the five-run x six-scenario matrix for the evaluation report."""
    order = ("HWY-01", "HWY-02", "HWY-03", "URB-01", "URB-02", "URB-03")
    data = {scenario: per_run_means(scenario) for scenario in order}
    widths = (12,) + (11,) * len(order)

    def row(fields: tuple[str, ...]) -> str:
        return " ".join(f"{value:>{width}}" for value, width in zip(fields, widths))

    print("\\nTrajectory 생성주기 [Hz] - 회차별 평균")
    print(row(("구분", *order)))
    for run_no in range(1, 6):
        print(row((f"{run_no}차", *(f"{data[s][run_no]:.3f}" if run_no in data[s]
                                    else "-" for s in order))))
    # These are statistics of the five *run averages*, not instantaneous Hz dispersion.
    print(row(("표준편차(Hz)", *(f"{statistics.pstdev(list(data[s].values())):.3f}"
                                  if len(data[s]) >= 2 else "-" for s in order))))
    print(row(("평균(Hz)", *(f"{statistics.mean(list(data[s].values())):.3f}"
                              if data[s] else "-" for s in order))))
    available = [value for scenario in order for value in data[scenario].values()]
    print(f"전체평균(Hz): {statistics.mean(available):.3f}" if available
          else "전체평균(Hz): -")
    print("회차별 평균은 유효 연속 메시지 간격의 평균을 Hz로 환산합니다.")
    print("표준편차는 각 시나리오 회차별 평균 주파수들의 모집단 표준편차입니다.")
    print("전체평균은 표에 표시된 모든 유효 회차별 평균의 산술평균입니다.")
    print("기존 요약표의 표준편차(개별 메시지 주파수의 표준편차)와 정의가 다릅니다.")

def main() -> int:
    if len(sys.argv) != 1:
        print("usage: python3 01_궤적생성주기/trajectory_period.py  # no arguments", file=sys.stderr)
        return 2
    print("전체 results/ 궤적 출력 주파수 (메시지 header stamp 기준, Hz)")
    print(table_row(("시나리오", "완료회차", "궤적수", "주기회차",
                     "최저(Hz)", "최고(Hz)", "평균(Hz)", "표준편차(Hz)")))
    missing_stamps = False
    has_frames = False
    incomplete_total = 0
    preview_excluded = {}
    for scenario in SCENARIOS:
        completed, count, measured, intervals, frame_runs, incomplete, preview_gaps = analyze(scenario)
        incomplete_total += incomplete
        preview_excluded[scenario] = preview_gaps
        missing_stamps |= measured < completed
        has_frames |= frame_runs > 0
        if intervals:
            shortest, longest, average = min(intervals), max(intervals), statistics.mean(intervals)
            std_hz = statistics.pstdev(1e9 / interval for interval in intervals)
        else:
            shortest = longest = average = None
            std_hz = None
        print(table_row((scenario, str(completed), str(count), f"{measured}/{completed}",
                         fmt_hz(longest), fmt_hz(shortest), fmt_hz(average),
                         "-" if std_hz is None else f"{std_hz:.3f}")))
    print("최저·최고는 개별 메시지 간격의 역수, 평균은 전체 간격의 평균 주기를 Hz로 환산합니다.")
    print("표준편차는 각 메시지 간격을 Hz로 환산한 값들의 모집단 표준편차입니다.")
    print("회차 사이 공백과 주행 전 초기 위치 5초 미리보기 공백 및 직후 간격은 제외합니다. 궤적수는 drive.json 기준입니다.")
    if any(preview_excluded.values()):
        print("초기 대기 공백 제외: " + ", ".join(
            f"{scenario} {count}건" for scenario, count in preview_excluded.items() if count))
    if has_frames:
        print("이전 Town01 frames.jsonl은 입력이 준비된 유효 궤적만 담아 주기 측정 구간이 다를 수 있습니다.")
    if missing_stamps:
        print("주기회차가 완료회차보다 적으면 해당 결과에 연속 궤적 타임스탬프가 없습니다.")
    if incomplete_total:
        print(f"drive.json과 타임스탬프 파일이 없는 미완료 run 폴더 {incomplete_total}개는 제외했습니다.")
    print_per_run_table()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
