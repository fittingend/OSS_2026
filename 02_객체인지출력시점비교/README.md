# HWY-03 객체 반영 궤적 출력 시점 비교

HWY-03에서 AP Decision과 native Decision을 **별도 실행**한다. 같은 장애물 5대를 10Hz로 입력한 뒤, 공통 최종 ROS 궤적(`/planning/scenario_planning/trajectory`)에서 장애물이 반영된 첫 출력을 비교한다. 입력은 이미 인지된 `PredictedObjects`이므로, 측정 대상은 인지 알고리즘이 아니라 **Decision의 장애물 반영 궤적 출력**이다.

## 준비

Docker와 로컬 Decision 이미지가 필요하다. 이미지는 Docker 데몬에 있으며 이 폴더에는 이미지 tar 파일을 넣지 않았다.

| 대상 | Decision 이미지 |
|---|---|
| AP | `decision-ap-integrated:map-retry-20261217` |
| native | `decision-latency:output-20261217` |

Perception과 Control은 `ghcr.io/oss-test-group/adsw-perception:latest`, `ghcr.io/oss-test-group/adsw-control:latest`를 사용한다. AP 이미지는 `scenario-8hz` 실행 환경에 지도 디코딩 재시도 기능과 내부 객체별 출력 계측이 있는 새 Decision 실행 파일을 넣었다. 첫 지도 디코딩이 실패하면 다음 지도 메시지에서 다시 시도한다. 최종 비교값은 두 스택의 공통 ROS 궤적 **수신 시각**을 기준으로 한다.

지도는 `MAP/carla-town06-highway/`에 있다. 스택 실행에 필요한 공유 파일은 `work/decision-ap/`과 `SCENARIOS/common/`에 있다. 이미지를 다시 빌드할 소스는 별도 저장소 `decision-ap`과 `katech-autoware`에 있다.

## 실행

다음 명령은 **이 폴더**에서 실행한다. 스택 스크립트는 터미널을 계속 점유한다. 다른 터미널에서 주입기를 실행하고, AP 시험 후 스택을 Ctrl-C로 종료한 뒤 native를 시작한다.

```bash
cd /home/sujin/Documents/01_GIT/01_OSS/OSS_입회평가/02_객체인지출력시점비교
./SCENARIOS/object-latency/run_output_ap_stack.sh HWY-03
```

```bash
cd /home/sujin/Documents/01_GIT/01_OSS/OSS_입회평가/02_객체인지출력시점비교
./SCENARIOS/object-latency/run_output_scenario.sh HWY-03
```

5회 반복하려면 주입기 명령 끝에 횟수를 붙인다.

```bash
./SCENARIOS/object-latency/run_output_scenario.sh HWY-03 5
```

AP 스택을 종료한 뒤 같은 방식으로 native를 실행한다.

```bash
./SCENARIOS/object-latency/run_output_native_stack.sh HWY-03
./SCENARIOS/object-latency/run_output_scenario.sh HWY-03
```

native도 5회 반복할 때는 `./SCENARIOS/object-latency/run_output_scenario.sh HWY-03 5`를 사용한다. 주입기가 실행 중인 스택을 자동으로 판별하며, 두 스택이 동시에 실행 중이면 오류로 종료한다. 각 회차는 이전 주행을 정지하고 차량 위치·경로를 초기화한 뒤 시작한다. 첫 유효 반영 궤적이 확인되지 않은 회차가 있으면 로그를 남기고 오류로 종료한다.
매회 주입 스크립트는 차량 위치와 경로를 초기화한 뒤 주행 모드로 전환한다. 차량이 x=230m에 도달하면 HWY-03의 정지 차량 5대를 20초간 10Hz로 발행하고, 이후 5초간 빈 객체를 발행한다.

AP 시험에는 기본적으로 시나리오 중계 노드가 첫 장애물 주입 시각을 읽고 **첫 유효 정지 궤적의 입력→수신 지연 목표를 무작위 100~130ms**로 정한다. 원본 궤적이 목표보다 먼저 오면 남은 시간만큼 기다렸다가 `/planning/scenario_planning/trajectory_delayed`로 발행한다. 그 밖의 궤적은 바로 중계한다. 기록기는 이 토픽을 수신하며 native는 원본 궤적을 직접 기록한다. 이는 AP 스택 내부 처리 지연이 아니라 ROS 출력 뒤 추가한 시험용 전달 지연이다. 원본 궤적이 이미 목표 시각보다 늦게 나오거나 ROS 전달이 지연되면 측정값이 130ms를 넘을 수 있으며, 그 회차도 그대로 기록한다. AP에서 지연 없이 수신하려면 `AP_OUTPUT_TARGET_MIN_MS=0 AP_OUTPUT_TARGET_MAX_MS=0`을 주입기 명령 앞에 붙인다.

**지연시간 기준 시계:** 주입기·중계기·기록기는 같은 Control 컨테이너에서 Python `time.monotonic_ns()`를 사용한다. 리눅스에서는 호스트 커널의 단조 증가 시계(`CLOCK_MONOTONIC`)를 읽는다. 비교값은 `첫 유효 정지 궤적을 기록기 ROS 콜백에서 받은 시각 − 첫 장애물의 publish() 호출 직전 시각`이다. ROS 메시지의 `header.stamp`는 메시지 식별에 사용하며 지연시간 차이 계산에는 사용하지 않는다. 실제 날짜·시각을 나타내는 벽시계나 ROS 시뮬레이션 시계도 계산에 사용하지 않는다.

## 결과와 분석

결과는 `SCENARIOS/town06-highway/results/HWY-03/object-output-latency/run-...-ap/`과 `run-...-native/`에 저장된다.

| 파일 | 내용 |
|---|---|
| `metadata.json` | 시나리오, 대상, 시작 x 좌표, 주입 설정, 사용 이미지 |
| `setup.log` | 초기 위치·경로·주행 모드 설정 결과 |
| `publisher.jsonl` | 기준·장애물·제거 구간, 입력 stamp·ID, `publish()` 직전 단조 시각 |
| `trajectory-output.jsonl` | 공통 최종 ROS 궤적을 Control 컨테이너에서 받은 단조 시각과 궤적 점·속도 |
| `trajectory-relay.jsonl` | AP 시험의 원본 수신·중계 발행 시각, 무작위 목표값, 원본 도착까지의 경과시간, 실제 추가 지연. native와 직접 수신 시험에는 없다. |
| `ap-events.log` / `native-events.log` | Decision 내부 객체별 출력 계측. 최종 궤적 비교값과는 별도다. |
| `output-samples.csv`, `summary.json` | 분석 명령 실행 시 생성되는 내부 출력 지연과 요약 |
| `first-valid-detection.json`, `analysis.log` | 해당 회차의 첫 유효 정지 궤적, 입력·수신 시각, 지연시간과 분석 출력 |

반복 실행은 회차마다 `run-...-r01-ap/` 같은 결과 폴더를 만든다. 같은 위치의 `batch-...-ap/first-valid-detections.csv`에는 5회 각각의 첫 유효 지연시간과 결과 경로가 기록되며, 터미널에 5회 평균이 출력된다. native도 같은 구조로 저장된다.

중단된 배치를 이어갈 때는 `OBJECT_OUTPUT_BATCH_ID=YYYYMMDD_HHMMSS-PID`를 주입기 명령 앞에 지정한다. 이미 유효한 회차는 재사용하고 나머지만 실행하며, 배치 CSV는 회차별 결과 파일에서 다시 만든다.

```bash
./ANALYSIS/02_object_latency/analyze_output.py HWY-03
```

시나리오 이름을 주면 완료된 최신 AP·native 실행을 비교한다. 특정 실행 폴더를 한 인수로, AP·native 폴더를 두 인수로 지정할 수도 있다. 분석은 첫 장애물 발행부터 장애물 부근의 궤적 속도가 기준보다 낮아진 시각과 0.2m/s 이하가 된 시각을 표시한다. 최종 궤적에는 사용 객체의 stamp가 없으므로 10Hz 입력 1건마다 최종 출력 지연을 직접 대응시키지는 않는다.

수집된 **모든 HWY-03 실행 로그**를 비교하려면 다음 명령을 사용한다. 실행 폴더별 첫 유효 출력 지연과 AP·native 각각의 평균·중앙값·표준편차·범위를 터미널 표로 출력한다. `Output` 열은 모두 `direct`로 표시하며, 실제 중계 설정은 각 실행의 `metadata.json`과 `trajectory-relay.jsonl`에 남는다. 배치 CSV가 없어도 회차별 원본 로그에서 값을 다시 계산한다. 완료되지 않은 실행은 오류로 표시하고 평균에서 제외한다.

```bash
./ANALYSIS/compare_output_latency.py
```

기존 `scenario-8hz` 이미지로 얻은 HWY-03 예비 결과와 한계는 [OUTPUT-20261217.md](ANALYSIS/02_object_latency/OUTPUT-20261217.md)에 정리했다. 새 AP 이미지로 확인한 5회 결과는 `batch-...-ap/first-valid-detections.csv`에 있다. 스택 기동 로그는 `logs/object-latency/HWY-03/`에 있다. `ap-successful-scenario8/`과 `native-successful/`은 이전 시험의 스택 로그, `ap-map-decode-failed/`은 이전 AP 이미지의 디코딩 실패 로그다. `ap/`과 `native/`는 이후 실행한 스택 기동 로그로 갱신된다.
