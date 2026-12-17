# ARM64 주행 궤적 비교

Town01의 URB-01~03과 Town06의 HWY-01~03을 AP와 native에서 각각 실행한다. 같은 시나리오에서 두 Decision이 출력한 최종 ROS 궤적의 경로 형상을 비교한다. 지도와 실행 코드는 `../코드/`에서 공유한다. 시작 위치, 목적지, 신호, 객체 설정은 `../코드/SCENARIOS/town01-urban/scenarios.json`과 `../코드/SCENARIOS/town06-highway/scenarios.json`에 있다.

## ARM64 준비

Docker, Python 3, Matplotlib이 필요하다. `arm64_env.sh`에서 `ARCH=aarch64`와 Docker 플랫폼 `linux/arm64`를 지정한다.

| 구성 | 기본 이미지 |
|---|---|
| Decision-AP | `decision-ap-integrated:local-aarch64` |
| native Decision | `junohb/autoware-partition:sample-adsw-decision-arm64` |
| Perception | `ghcr.io/oss-test-group/adsw-perception:latest` |
| Control | `ghcr.io/oss-test-group/adsw-control:latest` |

native에서는 Control이 시스템 진단 노드를 담당한다. Decision에서 중복 실행되지 않도록 `launch_system:=false`를 설정한다. native 이미지를 변경할 때는 두 터미널에서 같은 `NATIVE_DECISION_IMAGE`를 지정한다. Perception과 Control은 스택 시작 전에 `KATECH_PERCEPTION_IMAGE`와 `KATECH_CONTROL_IMAGE`로 지정할 수 있다.

## 실행

두 터미널에서 다음 폴더로 이동한다. 다른 시험에서 실행한 스택은 먼저 종료한다.

```bash
cd "$HOME/Desktop/OSS_입회시험_2026/03_주행궤적비교"
```

화면 없이 실행하려면 첫 번째 터미널에서 `export KATECH_RVIZ=false`를 설정한다. 아래 표를 한 행씩 진행한다. 첫 번째 터미널에서 스택을 시작하고 지도가 준비되면 두 번째 터미널에서 시험을 실행한다. 시험이 끝나면 첫 번째 터미널에서 Ctrl-C로 종료하고 다음 행으로 넘어간다.

| 지도와 대상 | 첫 번째 터미널 | 두 번째 터미널 |
|---|---|---|
| Town01 AP | `./run_stack.sh URB` | `./run_all.sh URB 5` |
| Town01 native | `./run_stack.sh URB native` | `./run_all.sh URB 5` |
| Town06 AP | `./run_stack.sh HWY` | `./run_all.sh HWY 5` |
| Town06 native | `./run_stack.sh HWY native` | `./run_all.sh HWY 5` |

`run_all.sh`는 해당 지도의 01~03을 순서대로 실행한다. 기본 반복 횟수는 시나리오당 5회다. 시나리오별로 AP와 native의 누적 회차 수가 같아지면 자동으로 비교 표와 그래프를 생성한다. 두 대상에서 같은 횟수와 기록 시간을 사용한다.

개별 시험은 `./run_scenario.sh 시나리오 [반복횟수] [기록시간(초)]`로 실행한다. 기본 1회이며 URB 전체와 HWY-03은 70초, HWY-01과 HWY-02는 100초 동안 기록한다. 개별 실행은 수집만 수행한다.

```bash
./run_scenario.sh URB-01
./run_scenario.sh HWY-03 5 70
```

## 수집 로그

스택 로그는 `logs/town01-map/stack-logs/` 또는 `logs/town06-map/stack-logs/` 아래 `ap/`, `native/`로 구분한다. 회차별 결과는 `results/<시나리오>/run-날짜-번호-r01-ap/` 또는 `...-native/`에 저장한다. 이전 이미지의 URB-01 기록은 `results/archive/`에, ARM64 실행 확인용 5초 기록과 그래프는 `results/archive/arm64-5s/`에 보존한다. 두 자료 모두 기본 집계에서 제외한다.

| 파일 | 내용 |
|---|---|
| `metadata.json` | 시나리오, 대상, Decision 이미지, 기록 시간, 주행 시작 단조 시각, trajectory 토픽 |
| `setup.log` | 초기 위치, 경로 설정, 자율주행 모드 전환 결과 |
| `inputs.jsonl` | 신호·객체 주입기의 이벤트와 발행 시각. Town01은 신호 전환과 보행자 이벤트 포함 |
| `trajectory.jsonl` | `/planning/scenario_planning/trajectory`에서 수신한 **모든** 궤적의 ROS stamp, map 좌표계 점 `(x, y, 속도)`, 수신 단조 시각과 차량 odometry |
| `decision.log` | 해당 회차의 Decision 컨테이너 로그 |

`time.monotonic_ns()`는 리눅스의 `CLOCK_MONOTONIC` 기준이다. trajectory 형상 비교는 ROS 수신 순서와 map 좌표를 사용하며, AP/native 실행의 실제 시각을 직접 맞추지 않는다.

## 별도 분석

AP와 native 로그를 모은 뒤 사용자가 다음 명령을 실행한다. 인수가 없으면 여섯 시나리오를 모두 분석한다. 분석 실행 시 각 비교 회차의 trajectory 그림도 `plots/<시나리오>/pair-번호.png`에 저장한다. 그림 생성에는 Python `matplotlib`가 필요하다.

```bash
./compare_trajectories.py
./compare_trajectories.py URB-02
```

분석기는 시나리오별 AP·native 실행 폴더를 시간순으로 짝짓는다. 각 실행에서 주행 시작 후 기록된 map 좌표계의 길이 10m 이상 궤적을 읽고, 시작점 간격 3m 이하이며 진행 방향 차이 45도 이하인 메시지를 순서대로 1:1 대응시킨다. 각 궤적의 점 간 거리를 누적해 **arc length**를 계산하고, 두 궤적의 공통 앞쪽 구간(최대 50m)을 1m 간격으로 보간·재샘플링한다. 공통 구간의 정규화 좌표는 `u = s / 공통 길이`이며, 실제 비교 샘플은 물리 거리 `s`를 기준으로 한다.

표의 `Start gap`은 원래 시작점 간격이다. `Median RMS`, `P95`, `Max`는 native 궤적의 시작점을 AP 시작점에 평행 이동해 맞춘 뒤 같은 arc length의 `(x, y)` 점끼리 계산한 거리 오차다. `P95`는 각 메시지 쌍의 95백분위 오차를 구한 뒤 그 값들의 95백분위다. `Matched`는 비교에 사용된 메시지 쌍 수, `Arc m`은 공통 비교 길이의 중앙값이다. `Agreement`는 시작점을 맞춘 뒤 **오차가 1m 이하인 재샘플 점 수 / 비교한 전체 점 수 × 100**이다. 이는 허용 거리 기반 일치율이며 궤적 전체가 정확히 겹치는 면적 비율이나 공식 합격 판정값은 아니다. 그림에는 AP·native 궤적과 대표 메시지 쌍의 arc length별 오차를 표시한다. 이 수치는 **경로 형상**을 비교하며 속도 프로파일이나 정지 시점의 동등성을 판정하지 않는다.

재샘플 간격과 구간은 `--step-m`, `--lookahead-m`, 시작점 허용 거리는 `--max-start-gap-m`, 일치율 허용 거리는 `--tolerance-m`으로 조절할 수 있다. 그림 저장 위치는 `--plot-dir`로 바꿀 수 있다. 비교 가능한 메시지가 없거나 대상 로그가 없으면 이유를 출력하고 종료 코드 1을 반환한다.
