# 판단 SW 입회평가 시나리오 실행 패키지

이 폴더에는 CARLA Town01 도심로 3건과 Town06 자동차 전용도로 3건의 **AA 판단 파티션 주행 시험**에 필요한 지도, 입력 주입기, 실행 스크립트, RViz 설정을 모았다. 지도와 실행 코드는 모두 이 폴더 안에 있으며 새 실행 결과는 각 시나리오 폴더의 `results/`에 저장한다.

## 구성

| 경로 | 내용 |
|---|---|
| `MAP/carla-town01-urban/` | 도심로 Lanelet2 OSM·PCD·RViz 설정 |
| `MAP/carla-town06-highway/` | 자동차 전용도로 Lanelet2 OSM·PCD·RViz 설정 |
| `SCENARIOS/town01-urban/` | URB-01~03 설정, 신호·객체 주입기, 실행 코드 |
| `SCENARIOS/town06-highway/` | HWY-01~03 설정, 장애물 주입기, 속도 설정, 실행 코드 |
| `SCENARIOS/common/` | 공통 스택 수명 관리·주행 계측·발행기 정리·주행 시각화 코드 |
| `LOG/trajectory_period.py` | 폴더 인자 없이 모든 `results/`의 궤적 수와 출력 주파수(Hz) 집계 |
| `work/decision-ap/docker/`, `work/decision-ap/ros/` | AA 스택 실행에 필요한 런타임 스크립트 |

두 시나리오 폴더는 `README.md`, `SCENARIO_INPUTS.md`, `scenarios.json`, `run_rviz.sh`, `run_scenario.sh`, `run_once.sh`, `publish_inputs.py`를 같은 구성으로 둔다. 반복 실행·지도 준비·차량 출발·주행 시각화는 `SCENARIOS/common/`의 스크립트를 함께 사용한다. Town01에만 주행 분석·native 비교 코드가 추가로 있다. RViz 설정은 `MAP/` 아래에 있다.

Town01과 Town06은 **별도 스택**에서 실행한다. Docker와 X11/RViz 환경이 필요하며, 이 PC에 다음 amd64 Docker 이미지가 있어야 한다.

| 용도 | 이미지 |
|---|---|
| Perception | `ghcr.io/oss-test-group/adsw-perception:latest` |
| Control | `ghcr.io/oss-test-group/adsw-control:latest` |
| Town01·Town06 AA | `decision-ap-integrated:scenario-9hz` |

Perception과 Control의 표준 이미지는 스택 실행기가 필요할 때 GHCR에서 받을 수 있다. AA 이미지는 이 패키지에 포함되지 않으며 Docker에 이미 로드되어 있어야 한다. 이 패키지는 **실행용**이다. AA 이미지 재빌드에 필요한 전체 `decision-ap` 소스와 SDK는 포함하지 않았다.

Town01과 Town06은 같은 `scenario-9hz` AA 이미지를 사용한다. 이 이미지의 최종 궤적 Event 12506은 Odometry 타임스탬프를 기준으로 1/9초 간격 발행을 목표로 한다. 기존 스택이 실행 중이면 종료한 뒤 다시 시작해야 새 이미지가 적용된다.

기존 평가 폴더를 삭제하기 전에 패키지 지도 파일의 SHA256과 런타임 파일·Docker 이미지 존재 여부를 확인한다.

```bash
cd /home/sujin/Documents/01_GIT/01_OSS/OSS_입회평가/코드
bash verify_package.sh
```

## 도심로 Town01 실행

세 시나리오는 같은 Town01 지도를 사용한다. RViz로 지도를 계속 보면서 시험하려면 다음 순서로 실행한다.

**1. 첫 번째 터미널: 지도·스택·RViz 실행**

```bash
cd /home/sujin/Documents/01_GIT/01_OSS/OSS_입회평가/코드
./SCENARIOS/town01-urban/run_rviz.sh
```

지도 로딩이 끝나면 첫 번째 터미널은 그대로 둔다. `run_rviz.sh`에는 시나리오 번호가 필요 없다. 스택 구동 로그는 `logs/town01-map/stack-logs/`에 저장하며, `results/`에는 시험 결과만 저장한다.

**2. 두 번째 터미널: 시나리오 5회 실행 및 결과 기록**

```bash
cd /home/sujin/Documents/01_GIT/01_OSS/OSS_입회평가/코드
./SCENARIOS/town01-urban/run_scenario.sh URB-01 5
```

`run_scenario.sh`가 이미 실행 중인 지도·스택을 재사용한다. 두 번째 인수는 실행 횟수이며 기본 기록 시간은 회차당 70초다. URB-02/03은 ID만 바꿔 같은 두 번째 터미널에서 실행한다. 첫 번째 터미널을 종료하면 지도·스택·RViz도 종료된다.

5회 동안 같은 스택과 지도를 유지하고, 회차마다 이전 발행기를 종료한 뒤 차량을 정지 모드로 전환하고 경로·초기 위치를 다시 설정한다. 시험 결과는 `SCENARIOS/town01-urban/results/URB-01/batch-.../run-01`부터 `run-05`까지 저장한다. 기록 시간을 바꾸려면 세 번째 인수를 사용한다(예: `URB-01 5 80`). 입력값은 [Town01 시나리오 입력 사양](SCENARIOS/town01-urban/SCENARIO_INPUTS.md)을 따른다.

첫 번째 터미널을 따로 열지 않고 `run_scenario.sh`만 실행해도 된다. 이때 스크립트가 지도·스택·RViz를 한 번 시작하고, 요청한 회차가 끝나면 자동으로 종료한다.

## 자동차 전용도로 Town06 실행

세 시나리오는 같은 Town06 지도를 사용한다. RViz로 지도를 계속 보면서 시험하려면 Town01과 같은 순서로 실행한다.

**1. 첫 번째 터미널: 지도·스택·RViz 실행**

```bash
cd /home/sujin/Documents/01_GIT/01_OSS/OSS_입회평가/코드
./SCENARIOS/town06-highway/run_rviz.sh
```

지도 로딩이 끝나면 첫 번째 터미널은 그대로 둔다. 시나리오 번호는 필요 없으며, 스택 구동 로그는 `logs/town06-map/stack-logs/`에 저장된다.

**2. 두 번째 터미널: 시나리오 5회 실행 및 결과 기록**

```bash
cd /home/sujin/Documents/01_GIT/01_OSS/OSS_입회평가/코드
./SCENARIOS/town06-highway/run_scenario.sh HWY-01 5
```

`run_scenario.sh`가 열린 지도·스택을 재사용한다. HWY-02/03은 ID만 바꿔 같은 두 번째 터미널에서 실행한다. 5회 동안 지도를 다시 로드하지 않으며, 각 회차 결과는 `SCENARIOS/town06-highway/results/HWY-XX/batch-.../run-01`부터 `run-05`까지 저장한다. 기본 기록 시간은 회차당 HWY-01/02가 100초, HWY-03이 70초다. Town06의 Control·계획 속도 상한은 [공통 설정](SCENARIOS/town06-highway/config/common.param.yaml)의 60km/h이며 실제 차속은 경로와 가감속 제약에 따라 달라진다. 시간을 바꾸려면 세 번째 인수를 사용한다(예: `HWY-01 5 180`). 첫 번째 터미널을 종료하면 지도·스택·RViz도 종료된다. [Town06 시나리오 설명](SCENARIOS/town06-highway/README.md)을 참조한다.

`run_scenario.sh`만 실행해도 지도·스택·RViz를 한 번 시작하고 5회 후 자동으로 종료한다. Town01과 마찬가지로 시나리오별 실행 래퍼 없이 `run_scenario.sh`의 첫 번째 인수로 ID를 지정한다.

## 시나리오 입력 주입 방식

### Town01: URB-01~03

[Town01 주입기](SCENARIOS/town01-urban/publish_inputs.py)는 아래 인지 토픽과 RViz 마커를 **목표 10Hz(100ms 간격)**로 반복 발행한다. 실제 발행 간격은 실행 환경에 따라 달라질 수 있다. 신호·객체·점군은 `RELIABLE`, depth 10이며, RViz 마커는 `RELIABLE`, `TRANSIENT_LOCAL`, depth 1이다.

| ROS 토픽 | 메시지 | 주입 내용 |
|---|---|---|
| `/perception/traffic_light_recognition/traffic_signals` | `TrafficLightGroupArray` | 지도 신호 그룹 ID와 RED/GREEN 상태. 원형(`CIRCLE`) 고정 신호(`SOLID_ON`), 신뢰도 1.0으로 발행한다. |
| `/perception/object_recognition/objects` | `PredictedObjects` | URB-01/02에는 빈 객체 배열을 계속 발행한다. URB-03에서는 보행자 1명이 활성화된 동안 현재 위치·속도·크기와 0.5초 간격의 예측 자세 25개를 보낸다. |
| `/perception/obstacle_segmentation/pointcloud` | `PointCloud2` | `base_link` 좌표계의 점 0개짜리 빈 점군이다. 실제 장애물 점을 주입하지 않는다. |
| `/urban/traffic_signal_markers` | `MarkerArray` | 신호 상태를 RViz에 표시하는 마커다. 판단용 신호 입력은 위 `traffic_signals` 토픽이다. |
| `/urban/scenario_objects` | `MarkerArray` | URB-03의 보행자와 예측 경로를 RViz에 표시하는 마커다. URB-01/02에서는 발행하지 않는다. |

| 시나리오 | 조건과 입력값 |
|---|---|
| URB-01 | 그룹 29952를 RED로 발행한다. 자차가 출발점에서 이동한 뒤 기준점 `(320.17, -1.96)` 반경 13m 안에서 속도 0.2m/s 미만으로 정지하면, 2초 후 GREEN으로 전환한다. 조건이 충족되지 않으면 RED를 유지한다. |
| URB-02 | 그룹 29981의 일반 원형 GREEN 신호를 유지한다. 좌회전 화살표는 주입하지 않는다. |
| URB-03 | 그룹 29952를 GREEN으로 유지한다. 자차가 출발점에서 10m 이상 이동하면 보행자 ID 212를 `(225, -7)`에서 활성화한다. 보행자는 `(225, 7)` 방향으로 0.8m/s로 이동하고 활성화 후 22초가 지나면 객체 배열에서 제거된다. |

주입기는 `/localization/kinematic_state`의 `Odometry`를 **구독**해 자차 위치·속도로 URB-01의 신호 전환과 URB-03의 보행자 시작을 판단한다. 이 Odometry 토픽은 주입기가 발행하지 않는다. 상세 좌표와 예측 객체 형식은 [Town01 입력 사양](SCENARIOS/town01-urban/SCENARIO_INPUTS.md)에 있다.

### Town06: HWY-01~03

[Town06 객체 주입기](SCENARIOS/town06-highway/publish_inputs.py)는 **HWY-03에서만** `/perception/object_recognition/objects`에 `PredictedObjects`를 목표 **10Hz(100ms 간격)**로 발행한다. `map` 좌표계의 `x=260m`에 정지 차량 ID 191~195를 다섯 차로에 배치하며, 매 메시지에 현재 ROS 시각을 기록한다. 이 토픽은 `RELIABLE`, depth 10이다. HWY-01/02에서는 객체 발행기를 실행하지 않는다. 두 시나리오의 `objects.log`에 기록된 `objects: 0`은 ROS 토픽 발행 기록이 아니다.

세 Town06 시나리오에서 [공통 시각화 코드](SCENARIOS/common/visualize_drive.py)는 [공통 설정](SCENARIOS/town06-highway/config/common.param.yaml)의 `max_vel` 값 16.6666666667m/s(60km/h)를 `/planning/scenario_planning/max_velocity_default`에 `VelocityLimit`으로 **구독자 연결 확인 후 한 번** 발행한다. 이 발행기는 `TRANSIENT_LOCAL`로 마지막 값을 유지하며 계획 속도 상한 입력으로 사용한다. 별도의 RViz용 `/highway/ego_markers`는 `MarkerArray`를 **10Hz**로 발행하며 판단 입력이 아니다. Town01의 `/urban/effective_max_velocity`는 RViz 표시용 상태 토픽으로, 시작 시 한 번 발행하고 유효 속도 상한이 바뀔 때만 갱신한다. 상세 객체 좌표는 [Town06 입력 사양](SCENARIOS/town06-highway/SCENARIO_INPUTS.md)에 있다.

속도 상한 발행 방식은 [Autoware 원본 RViz 상태 패널](https://github.com/autowarefoundation/autoware_universe/blob/main/visualization/tier4_state_rviz_plugin/src/autoware_state_panel.cpp)의 사용자 적용 시 단발 발행 동작을 참고했다. 최신 원본 코드의 토픽은 `max_velocity_candidates`이고, 이 패키지는 현재 평가 스택의 `max_velocity_default`를 사용한다. 실행 시 정해진 값을 구독자 연결 후 자동으로 한 번 발행한다.

인지 입력 10Hz는 사용 중인 Autoware Perception 이미지의 다중 객체 추적기 `publish_rate: 10.0`과 Autoware 시뮬레이션 신호 발행기의 10Hz 기본값을 기준으로 정했다. 이 평가 스택에는 실측할 신호등 인식 발행 노드가 없다. [Town01 입력 사양](SCENARIOS/town01-urban/SCENARIO_INPUTS.md)에 주입 조건과 토픽별 주기를 정리했다.

### 토픽이 아닌 설정과 서비스 호출

각 회차에서 [공통 출발 코드](SCENARIOS/common/start_drive.py)가 `/initialpose3d`에 `PoseWithCovarianceStamped`를 발행해 자차 초기 위치를 설정한다. Odometry로 시작 위치가 확인될 때까지 반복하며 고정 주기는 없다. 목적지는 `/api/routing/set_route_points` **서비스 호출**로 설정하고, `/api/operation_mode/change_to_autonomous` **서비스 호출**로 자율주행을 요청한다. 반복 회차의 이전 경로 정리에는 정지·경로 삭제 서비스를 사용한다. 출발점·목적지·신호·객체 값은 각 폴더의 `scenarios.json`에서 읽는 설정값이며, JSON 파일 자체를 ROS 토픽으로 발행하지 않는다. `/planning/scenario_planning/trajectory`는 주입 입력이 아니라 판단 스택이 발행하는 결과다.

## 결과 확인

각 결과 폴더의 `drive.json`에서 실제 최고속도와 마지막 위치를, `trajectory.json`에서 발행 궤적을 확인한다. `map.sha256`은 실행에 사용한 지도를 식별한다. Town01의 `analysis.json`은 정지·도착 여부를 정리한다. RViz에서 차로가 비어 보이면 지도 로딩 완료를 기다린 뒤 표시 토픽 `/map/vector_map_marker`와 스택 로그의 `PLAA_MAP ready`를 확인한다. `decode_failed`가 기록되면 해당 스택을 종료하고 다시 실행한다.

### 생성된 6개 시나리오 로그

2026-12-11에 생성된 결과는 시나리오마다 하나의 `batch-.../` 아래 `run-01`~`run-03`으로 나뉜다. 아래 링크는 각 시나리오의 `run-01`을 가리킨다. 같은 배치의 다른 회차에도 동일한 이름의 파일이 있다. 이후 실행에서는 배치 이름과 회차 수가 달라질 수 있다.

이 배치는 주기 변경 전에 생성되었다. 당시 Town01 인지 입력·마커는 20Hz였고, Town06 객체는 40Hz, 속도 상한은 1Hz, 마커는 10Hz였다. 위 발행 방식은 새 실행에 적용되는 코드 설정이다.

| 시나리오 | 결과 폴더 (`run-01`) | 먼저 확인할 기록 |
|---|---|---|
| URB-01 적색 신호 정지·재출발 | [URB-01 결과](SCENARIOS/town01-urban/results/URB-01/batch-20261211_173902-1251536/run-01/) | `inputs.log`의 적색 정지·녹색 전환 이벤트와 `analysis.json`의 중간 정지·재출발 |
| URB-02 녹색 신호 좌회전 | [URB-02 결과](SCENARIOS/town01-urban/results/URB-02/batch-20261211_174255-1315298/run-01/) | `frames.jsonl`의 녹색 신호 상태, `drive.csv`의 주행 위치와 `analysis.json`의 목표점 오차 |
| URB-03 보행자 횡단 대응 | [URB-03 결과](SCENARIOS/town01-urban/results/URB-03/batch-20261211_174645-1378615/run-01/) | `inputs.log`의 보행자 주입 이벤트, `drive.csv`의 감속·정지 구간과 `analysis.json`의 재출발 여부 |
| HWY-01 본선 합류 | [HWY-01 결과](SCENARIOS/town06-highway/results/HWY-01/batch-20261211_175116-1446397/run-01/) | `drive.csv`의 합류 경로와 `drive.json`의 주행 거리·마지막 위치. `objects.log`의 객체 수는 0 |
| HWY-02 곡선 진출 램프 | [HWY-02 결과](SCENARIOS/town06-highway/results/HWY-02/batch-20261211_175704-1513268/run-01/) | `drive.csv`의 곡선 경로와 `drive.json`의 마지막 위치. `objects.log`의 객체 수는 0 |
| HWY-03 정지 차량 장애물 | [HWY-03 결과](SCENARIOS/town06-highway/results/HWY-03/batch-20261211_180232-1577885/run-01/) | `objects.log`의 정지 차량 5대 주입 기록과 `drive.csv`의 장애물 접근 속도 |

모든 시나리오의 각 `run-XX/`에 다음 파일이 있다.

| 파일 | 기록 내용 |
|---|---|
| `drive.csv` | Odometry 시계열. `mono_ns`는 단조 시계 수신 시각, `stamp_sec`·`stamp_nsec`는 ROS 메시지 시각이며 `x`, `y`는 지도 좌표(m), `speed_kph`는 실제 차속(km/h)이다. |
| `drive.json` | 회차 요약. Odometry·궤적 메시지 수, 실제·계획 궤적 최고속도, 이동 거리, 마지막 속도와 시작·마지막 좌표 등을 담는다. |
| `trajectory-stamps.csv` | 수신한 계획 궤적 메시지마다 수신 시각(`received_ns`), ROS 타임스탬프, 궤적 점 수(`point_count`)를 기록한다. 궤적 발행 주기 분석에 사용한다. |
| `trajectory.json` | 경로와 입력이 준비된 후 받은 **비어 있지 않은 계획 궤적 1개**의 타임스탬프, 좌표계, 점별 `(x, y)` 좌표다. 회차 전체 궤적의 발행 시각은 `trajectory-stamps.csv`에서 확인한다. |
| `map.sha256` | 실행에 사용한 `lanelet2_map.osm`의 SHA256 해시와 지도 파일 경로다. |

Town01(URB-01~03)의 각 회차에는 다음 파일이 추가된다.

| 파일 | 기록 내용 |
|---|---|
| `inputs.log` | 신호·보행자 입력 발행기의 JSON 이벤트 줄. 시나리오에 따라 입력 시작, 신호 전환, 보행자 주입 등이 나타난다. |
| `analysis.json` | `drive.csv`와 `inputs.log`를 이용해 계산한 목표점 거리(`goal_error_m`), 중간 정지 위치·시간, 재출발 여부, 입력 이벤트다. |
| `frames.jsonl` | 줄마다 계획 궤적 한 프레임과 당시 차량 위치·속도, 신호·객체 상태, 궤적 점의 위치·속도 등 상세 값을 담는다. |
| `recorder.log` | `frames.jsonl` 기록 프로세스의 표준 출력·오류다. 위 2026-12-11 배치에서는 프로세스 종료 시 `ExternalShutdownException` 추적이 남아 있으므로, 기록 유무와 분량은 `frames.jsonl`에서 직접 확인한다. |

Town06(HWY-01~03)의 각 회차에는 다음 파일이 추가된다.

| 파일 | 기록 내용 |
|---|---|
| `objects.log` | 객체 발행 기록. HWY-01/02는 `objects: 0`이며, HWY-03은 정지 차량 5대의 발행 시작 이벤트를 담는다. |
| `visualize.log` | RViz용 차량·속도 마커 발행 프로세스의 표준 출력·오류다. 정상 실행 중에도 빈 파일일 수 있다. |

반복 실행의 궤적 메시지 수와 최저·최고·평균 출력 주파수는 패키지 루트에서 `./LOG/trajectory_period.py`를 실행해 확인한다. 모든 `results/`를 자동 집계하며, 타임스탬프가 없는 결과는 궤적 수만 표시하고 주파수 분석 회차에서 제외한다. Town01의 초기 위치 미리보기로 생기는 5초 준비 공백은 주파수 계산에서 제외한다.

Town01 RViz의 `Ego Odometry`는 현재 자세 화살표 1개만 표시한다. 파란 주행 이력은 `Ego Vehicle + Speed + Trail`에서 나오며, 회차 시작과 차량 위치 초기화 시 이전 마커를 지운다. RViz가 이미 열려 있다면 변경된 `MAP/carla-town01-urban/town01.rviz` 설정은 RViz를 다시 열 때 적용된다.

이 패키지는 6건의 AA 주행과 입력 재현을 위한 것이다. Town01의 ROS native 비교와 Town06의 AA↔native 동등성 판정을 자동으로 수행하는 단계는 포함하지 않는다.

새 경로에서 수행한 짧은 실행 점검은 [verification/README.md](verification/README.md)에 기록했다. 전체 시나리오의 완료 여부는 위 실행 시간으로 각각 주행해 확인한다.
