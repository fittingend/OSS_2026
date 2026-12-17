# HWY-03 객체 반영 궤적 출력 시점 비교

01과 같은 방식으로 이 폴더에서 실행한다. 지도와 스택, 주입기는 `../코드/`를 공유한다. 02의 시험 대상은 Town06의 HWY-03 한 가지다. 이미 인지된 객체를 입력하므로 측정 범위는 객체 입력부터 Decision이 반영한 정지 궤적을 수신할 때까지다.

## ARM64 준비

Docker, Python 3, Matplotlib이 필요하다. `arm64_env.sh`에서 `ARCH=aarch64`와 Docker 플랫폼 `linux/arm64`를 설정한다.

| 구성 | 기본 이미지 |
|---|---|
| Decision-AP | `decision-ap-integrated:local-aarch64` (01과 동일) |
| native Decision | `junohb/autoware-partition:sample-adsw-decision-arm64` |
| Perception | `ghcr.io/oss-test-group/adsw-perception:latest` |
| Control | `ghcr.io/oss-test-group/adsw-control:latest` |

native에서는 Control이 시스템 진단 노드를 실행한다. Decision에는 `launch_system:=false`를 전달해 같은 노드가 중복 실행되지 않게 한다.

다른 native 이미지를 쓰려면 두 터미널에서 같은 `NATIVE_DECISION_IMAGE`를 지정한다. Perception과 Control은 스택 실행 전에 `KATECH_PERCEPTION_IMAGE`, `KATECH_CONTROL_IMAGE`로 변경할 수 있다. 화면 없이 실행하려면 첫 번째 터미널에서 `export KATECH_RVIZ=false`를 설정한다.

## 실행

두 터미널 모두 아래 폴더로 이동한다. 01의 HWY 스택과 컨테이너 이름이 같으므로 기존 스택은 먼저 종료한다.

```bash
cd "$HOME/Desktop/OSS_입회시험_2026/02_객체인지출력시점비교"
```

**첫 번째 터미널**에서 AP 스택을 시작하고 지도가 준비될 때까지 기다린다.

```bash
./run_stack.sh HWY
```

**두 번째 터미널**에서 HWY-03을 5회 실행한다. 횟수를 생략해도 5회다. 끝나면 집계 표와 그래프를 갱신한다.

```bash
./run_all.sh HWY 5
```

첫 번째 터미널에서 Ctrl-C로 AP 스택을 종료한 뒤 native를 시작한다.

```bash
./run_stack.sh HWY native
```

두 번째 터미널에서 같은 명령으로 native를 측정한다. 주입기는 실행 중인 스택을 자동 판별한다. 두 스택이 동시에 실행 중이면 중단한다.

```bash
./run_all.sh HWY 5
```

단일 실행이나 별도 분석에는 아래 명령을 사용한다. `run_scenario.sh`의 기본 횟수는 1회다.

```bash
./run_scenario.sh HWY-03 1
./analyze_output.py HWY-03      # 최신 AP와 native 각 1회
./compare_output_latency.py     # 전체 회차 집계
./plot_output_latency.py        # 집계 후 그래프 갱신
```

## 측정과 결과

각 회차마다 위치와 경로를 초기화한다. 차량이 x=230m에 도달하면 정지 차량 5대를 20초간 10Hz로 발행하고 5초간 빈 객체를 발행한다. Control 컨테이너의 `time.monotonic_ns()`로 첫 장애물 발행 직전부터 첫 유효 정지 궤적 수신까지의 시간을 잰다. 주행 중이던 궤적에서 장애물 주변 6m 이내의 내부 점 속도가 0.2m/s 이하로 떨어지는지 확인한다.

AP와 native 모두 `/planning/scenario_planning/trajectory` 토픽에서 궤적을 수신한다.

- `logs/town06-map/stack-logs/{ap,native}/`에 스택 로그를 저장한다.
- `results/HWY-03/run-*/`에 설정(`metadata.json`), 초기화 로그, 입력과 출력(`publisher.jsonl`, `trajectory-output.jsonl`), 판정(`first-valid-detection.json`)과 요약(`summary.json`)을 저장한다. 내부 계측이 없는 이미지에서는 이벤트 로그가 비어 있을 수 있다.
- 반복 시험의 `batch-*/first-valid-detections.csv`에 회차별 응답 시간(ms)을 기록한다. 중단 후 같은 설정으로 이어갈 때는 `OBJECT_OUTPUT_BATCH_ID=YYYYMMDD_HHMMSS-PID`를 주입기 명령 앞에 지정한다.
- `plots/HWY-03-latency.png`에 유효 회차별 응답 시간과 평균을 표시한다.
