# Town01 도심로 시나리오 입력과 발행 주기

Town01의 URB-01~03 시험은 `publish_inputs.py`가 신호, 인지 객체, 빈 장애물 점군을 ROS 2 토픽으로 발행하고, [공통 start_drive.py](../common/start_drive.py)가 자차 초기 위치와 목적지를 설정한다. [공통 시각화 코드](../common/visualize_drive.py)는 자차 방향과 실제 주행 흔적을 RViz에 표시한다. 신호·객체·점군과 RViz 마커의 목표 발행률은 **10Hz(100ms 간격)**다. 이 주기는 판단 파티션의 궤적 출력 주기와 별개다. 설정값은 [scenarios.json](scenarios.json), 주입 동작은 [publish_inputs.py](publish_inputs.py)에 정의되어 있다.

## 주입 토픽

| 토픽 | 메시지 | 주입 내용 | 목표 주기 |
|---|---|---|---:|
| `/perception/traffic_light_recognition/traffic_signals` | `TrafficLightGroupArray` | 시나리오의 신호 그룹 ID와 RED 또는 GREEN. 각 그룹의 신호는 `CIRCLE`, `SOLID_ON`, 신뢰도 1.0 | 10Hz |
| `/perception/object_recognition/objects` | `PredictedObjects` | 활성 객체의 ID, 분류, 위치·방향·속도, 크기, 예측 경로. 활성 객체가 없을 때도 빈 `objects` 배열 발행 | 10Hz |
| `/perception/obstacle_segmentation/pointcloud` | `PointCloud2` | `base_link` 기준 점 0개의 빈 점군. native의 장애물 기반 속도 계획 입력을 준비 상태로 유지 | 10Hz |
| `/urban/traffic_signal_markers` | `MarkerArray` | 주입 신호와 같은 색·ID를 RViz에 표시 | 10Hz |
| `/urban/scenario_objects` | `MarkerArray` | 객체와 예측 경로를 RViz에 표시. 객체 설정이 있는 URB-03에서만 발행 | 10Hz |
| `/urban/ego_markers` | `MarkerArray` | 자차 Odometry로 만든 빨간 주행 방향 화살표(`id=1`)와 하늘색 실제 주행 흔적(`id=2`)을 RViz에 표시 | 10Hz |

신호·객체·점군 토픽은 `RELIABLE`, depth 10이다. RViz 마커 토픽은 `RELIABLE`, `TRANSIENT_LOCAL`, depth 1이다. 마커는 시각화용이며 판단 파티션의 인지 입력이 아니다. 모든 입력과 마커를 같은 10Hz 루프에서 발행하고, 각 메시지에는 현재 ROS 시각을 기록한다. 실제 간격에는 실행 환경의 지연이 생길 수 있다. 사용 중인 Perception 이미지의 다중 객체 추적기 설정(`/opt/autoware/share/autoware_launch/config/perception/object_recognition/tracking/multi_object_tracker/multi_object_tracker_node.param.yaml`)은 `publish_rate: 10.0`이다. 이 평가 스택에 신호등 인식 발행 노드는 없으므로 신호 입력도 [Autoware 시뮬레이션 신호 발행기의 10Hz 기본값](https://github.com/autowarefoundation/autoware_universe/blob/main/simulator/autoware_dummy_traffic_light_publisher/README.md)에 맞췄다.

주입기는 `/localization/kinematic_state` (`Odometry`)를 **구독**하여 자차 위치와 속도를 확인한다. 이 토픽은 주입기가 발행하지 않는다.

`/urban/ego_markers`는 별도 시각화 코드가 같은 Odometry를 구독해 만든다. 빨간 화살표는 최신 차량 자세를, 하늘색 선은 지나간 위치를 연결한 `LINE_STRIP`을 나타낸다. 주행 흔적에는 이전 점에서 0.25m 이상 이동한 위치를 추가하고, 회차 시작 시 차량 위치가 크게 바뀌면 이전 흔적을 지운다. 이 선은 판단 파티션의 `/planning/scenario_planning/trajectory` 계획 궤적이 아니다. `/urban/scenario_objects` 역시 시각화 토픽이지만 보행자 입력을 표시하므로 자차 흔적 토픽과 구별한다.

## 시나리오별 입력값

좌표는 지도 `map` 프레임의 미터, 방향은 도 단위다.

| 시나리오 | 자차 출발 위치·방향 → 목적지 위치·방향 | 신호 입력 | 인지 객체 입력 |
|---|---|---|---|
| URB-01 | `(250, -1.96, 0°)` → `(375, -1.98, 0°)` | 그룹 `29952`: RED로 시작, 정지 감지 후 2초가 지나면 GREEN | 없음. 빈 객체 배열은 계속 발행 |
| URB-02 | `(380, 2.02, 180°)` → `(334.95, -35, -90°)` | 그룹 `29981`: GREEN 유지 | 없음. 빈 객체 배열은 계속 발행 |
| URB-03 | `(185, -1.94, 0°)` → `(290, -1.95, 0°)` | 그룹 `29952`: GREEN 유지 | 보행자 ID `212` 1명. 조건 충족 시 22초간 주입 |

URB-01은 자차가 출발점 반경 2m 안에서 관측된 뒤 3m 넘게 이동하고, 기준점 `(320.17, -1.96)`에서 13m 이내이며 속도가 0.2m/s 미만이면 정지한 것으로 판단한다. 그 시각부터 2초가 지나면 신호 입력을 RED에서 GREEN으로 바꾼다. 정지 조건이 충족되지 않으면 RED가 유지된다.

URB-02의 GREEN은 **일반 원형 녹색 신호**다. 전용 좌회전 화살표를 주입하지 않는다. `expect_intermediate_stop: false`는 실행 결과 판정용 설정값으로, 인지 토픽에 발행되는 항목이 아니다.

URB-03은 자차가 출발점 `(185, -1.94)`에서 **직선거리 10m 이상** 떨어지면 보행자를 활성화한다. 15m 조건으로 실행한 기존 결과에서는 보행자와 차량이 `x=225m` 횡단 위치에 비슷한 시각에 도달해 차량 중심이 횡단 위치에서 정지했다. 보행자는 `(225, -7)`에서 `(225, 7)`로 0.8m/s로 이동한다. 이동 거리 14m를 약 17.5초에 마친 뒤 끝점에서 속도 0으로 남아 있으며, 활성화 시각부터 22초가 되면 객체 배열에서 제거된다. 객체 분류는 `PEDESTRIAN`, 크기는 길이·너비·높이 `0.6 × 0.6 × 1.7m`다. Town01 실행 지도에는 표지된 횡단보도가 없으므로 비표지 도로 횡단 입력이다.

10m 조건의 [재실행 결과](results/URB-03/run-01/)에서 차량은 `x=219.279m`와 `x=219.458m`에서 잠시 정지하고 재출발해 목표점 약 0.048m 앞에서 끝났다. 차량 중심의 정지 위치는 횡단 위치 `x=225m`보다 약 5.5m 앞이다. 이전 15m 조건의 5회는 차량 중심이 `x≈225.1~225.7m`에서 정지했다. 이 결과는 10m 조건의 1회 확인값이다.

활성 객체 메시지에는 현재 위치·방향·속도와 **0.5초 간격 25개 자세**의 예측 경로가 들어 있다. 첫 자세는 현재 시각, 마지막 자세는 12초 뒤다. 객체 존재 확률, 분류 확률, 예측 경로 신뢰도는 각각 1.0이다. 객체가 비활성인 전후에도 `/perception/object_recognition/objects` 자체는 10Hz로 계속 발행된다.

## 시작 절차와 발행 시간

`run_scenario.sh`는 주입기를 `--hold`로 실행해 시나리오 실행이 끝날 때까지 10Hz 인지 입력과 RViz 마커 발행을 유지한다. 실행 인자의 기본 주행 제한 시간은 70초지만, **객체의 22초 활성 시간은 이 제한 시간과 별개**다. 주입기는 필요한 신호 토픽 구독자와, 객체가 있는 경우 객체 토픽 구독자를 최대 20초 기다린 후 발행을 시작한다.

자차 시작은 [공통 start_drive.py](../common/start_drive.py)가 별도로 처리한다. `/initialpose3d`는 위치 확인 전까지 반복 발행하고, `/api/routing/set_route_points`로 목적지를 설정하며, `/api/operation_mode/change_to_autonomous`로 자율주행 모드를 요청한다. 이 설정 호출은 주입기의 주기적 발행 루프에 포함되지 않는다. `Trajectory`는 각 판단 파티션의 **출력**으로, 주입기가 발행하지 않는다.

URB-03에서 보행자 객체가 든 입력 메시지의 이론상 수는 `22초 × 10Hz = 약 220건`이다. 실제 송수신 횟수는 실행 시각과 계측 위치에 따라 달라질 수 있다. 궤적 프레임 수는 객체 입력 메시지 수와 별도로 집계한다.

## 코드와 실행

- 시나리오 설정: [scenarios.json](scenarios.json)
- 10Hz 인지 입력과 마커 발행: [publish_inputs.py](publish_inputs.py)
- 10Hz 자차 방향·실제 주행 흔적: [공통 visualize_drive.py](../common/visualize_drive.py)
- 자차 시작과 경로 설정: [공통 start_drive.py](../common/start_drive.py)
- 시험 실행: [run_scenario.sh](run_scenario.sh)

패키지 루트 `OSS_입회평가/코드`에서 예를 들면 `./SCENARIOS/town01-urban/run_scenario.sh URB-03 5`로 5회 실행한다. RViz 실행 및 결과 파일 위치는 [README](../../README.md)의 실행 절을 따른다.

시나리오 스택에서는 Perception 이미지의 객체 추적·예측 및 빈 객체 발행기를 제외한다. `/perception/object_recognition/objects`는 Town01 주입기만 발행한다.
