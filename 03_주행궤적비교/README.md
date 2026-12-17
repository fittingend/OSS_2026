# 주행궤적적합성 시험

AP Decision과 native Decision에 같은 Town01/Town06 시나리오 입력을 **각각 별도로** 주입하고, 최종 ROS trajectory의 경로 형상을 비교한다. 대상은 `URB-01`, `URB-02`, `URB-03`, `HWY-01`, `HWY-02`, `HWY-03`이다. 시나리오별 시작 위치·경로·신호·객체 설정은 `SCENARIOS/town01-urban/scenarios.json`과 `SCENARIOS/town06-highway/scenarios.json`에 있다.

## 실행

Docker와 시험 이미지가 준비된 환경에서 첫 터미널에 스택을 실행한다. 같은 지도에 속한 시나리오는 열린 스택을 재사용할 수 있다. AP와 native는 각각 따로 실행한다.

```bash
cd /home/sujin/Documents/01_GIT/01_OSS/OSS_입회평가/03_주행궤적비교
./SCENARIOS/run_stack.sh urb ap
```

둘째 터미널에서 시나리오 입력과 trajectory 로그를 수집한다. 두 번째 인수는 반복 횟수, 세 번째 인수는 회차별 주행 기록 시간(초)이다.

```bash
./SCENARIOS/run_scenario.sh URB-01
./SCENARIOS/run_scenario.sh URB-02
./SCENARIOS/run_scenario.sh URB-03
```

첫 터미널에서 `Ctrl-C`로 AP 스택을 종료한 뒤 native를 실행하고 위 세 시나리오를 다시 주입한다.

```bash
./SCENARIOS/run_stack.sh urb native
./SCENARIOS/run_scenario.sh URB-01
./SCENARIOS/run_scenario.sh URB-02
./SCENARIOS/run_scenario.sh URB-03
```

고속도로도 같은 순서로 진행한다. 스택 명령은 `urb` 또는 `hwy`로 지도를 선택하며, 개별 시나리오 ID는 주입 명령에만 입력한다.

```bash
./SCENARIOS/run_stack.sh hwy ap
./SCENARIOS/run_scenario.sh HWY-01
./SCENARIOS/run_scenario.sh HWY-02
./SCENARIOS/run_scenario.sh HWY-03
```

AP 스택을 종료하고 `./SCENARIOS/run_stack.sh hwy native`를 실행한 뒤 HWY-01~03을 다시 주입한다. 반복 시험은 예를 들어 `./SCENARIOS/run_scenario.sh HWY-03 5 70`으로 실행한다. URB 기본 기록 시간은 70초, HWY-01/02는 100초, HWY-03은 70초다.

AP 기본 이미지는 URB에 `decision-ap-integrated:scenario-8hz`, HWY에 `decision-ap-integrated:map-retry-20261217`이며, native 기본 이미지는 `decision-latency:output-20261217`이다. 필요하면 스택 실행 전에 `INTEGRATED_IMAGE` 또는 `NATIVE_DECISION_IMAGE` 환경 변수로 바꾼다. 실제 이미지는 회차별 `metadata.json`에 기록된다.

## 수집 로그

주입 스크립트는 **분석을 자동 실행하지 않는다**. 결과는 `SCENARIOS/results/<시나리오>/run-날짜-번호-r01-ap/` 또는 `...-native/`에 저장된다.

| 파일 | 내용 |
|---|---|
| `metadata.json` | 시나리오, 대상, Decision 이미지, 기록 시간, 주행 시작 단조 시각, trajectory 토픽 |
| `setup.log` | 초기 위치, 경로 설정, 자율주행 모드 전환 결과 |
| `inputs.jsonl` | 신호·객체 주입기의 이벤트와 발행 시각; Town01은 신호 전환과 보행자 이벤트 포함 |
| `trajectory.jsonl` | `/planning/scenario_planning/trajectory`에서 수신한 **모든** 궤적의 ROS stamp, map 좌표계 점 `(x, y, 속도)`, 수신 단조 시각과 차량 odometry |
| `decision.log` | 해당 회차의 Decision 컨테이너 로그 |

`time.monotonic_ns()`는 리눅스의 `CLOCK_MONOTONIC` 기준이다. trajectory 형상 비교는 ROS 수신 순서와 map 좌표를 사용하며, AP/native 실행의 실제 시각을 직접 맞추지 않는다.

## 별도 분석

AP와 native 로그를 모은 뒤 사용자가 다음 명령을 실행한다. 인수가 없으면 여섯 시나리오를 모두 분석한다. 분석 실행 시 각 비교 회차의 trajectory 그림도 `ANALYSIS/plots/<시나리오>/pair-번호.png`에 저장한다. 그림 생성에는 Python `matplotlib`가 필요하다.

```bash
./ANALYSIS/compare_trajectories.py
./ANALYSIS/compare_trajectories.py URB-02
```

분석기는 시나리오별 AP·native 실행 폴더를 시간순으로 짝짓는다. 각 실행에서 주행 시작 후 기록된 map 좌표계의 길이 10m 이상 궤적을 읽고, 시작점 간격 3m 이하이며 진행 방향 차이 45도 이하인 메시지를 순서대로 1:1 대응시킨다. 각 궤적의 점 간 거리를 누적해 **arc length**를 계산하고, 두 궤적의 공통 앞쪽 구간(최대 50m)을 1m 간격으로 보간·재샘플링한다. 공통 구간의 정규화 좌표는 `u = s / 공통 길이`이며, 실제 비교 샘플은 물리 거리 `s`를 기준으로 한다.

표의 `Start gap`은 원래 시작점 간격이다. `Median RMS`, `P95`, `Max`는 native 궤적의 시작점을 AP 시작점에 평행 이동해 맞춘 뒤 같은 arc length의 `(x, y)` 점끼리 계산한 거리 오차다. `P95`는 각 메시지 쌍의 95백분위 오차를 구한 뒤 그 값들의 95백분위다. `Matched`는 비교에 사용된 메시지 쌍 수, `Arc m`은 공통 비교 길이의 중앙값이다. `Agreement`는 시작점을 맞춘 뒤 **오차가 1m 이하인 재샘플 점 수 / 비교한 전체 점 수 × 100**이다. 이는 허용 거리 기반 일치율이며 궤적 전체가 정확히 겹치는 면적 비율이나 공식 합격 판정값은 아니다. 그림에는 AP·native 궤적과 대표 메시지 쌍의 arc length별 오차를 표시한다. 이 수치는 **경로 형상**을 비교하며 속도 프로파일이나 정지 시점의 동등성을 판정하지 않는다.

재샘플 간격과 구간은 `--step-m`, `--lookahead-m`, 시작점 허용 거리는 `--max-start-gap-m`, 일치율 허용 거리는 `--tolerance-m`으로 조절할 수 있다. 그림 저장 위치는 `--plot-dir`로 바꿀 수 있다. 비교 가능한 메시지가 없거나 대상 로그가 없으면 이유를 출력하고 종료 코드 1을 반환한다.
