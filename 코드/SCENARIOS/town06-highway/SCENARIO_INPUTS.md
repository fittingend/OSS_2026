# Town06 자동차 전용도로 시나리오 입력과 발행 주기

Town06의 HWY-01~03 시험은 [객체 주입기](publish_inputs.py)가 ROS 2 인지 토픽에 객체 메시지를 발행한다. HWY-01/02는 빈 객체 배열을, HWY-03은 정지 차량을 발행한다. 세 시나리오 모두 [공통 시각화 코드](../common/visualize_drive.py)가 계획 속도 상한과 RViz 마커를 발행하고, [공통 start_drive.py](../common/start_drive.py)가 자차 초기 위치와 목적지를 설정한다. 설정값은 [scenarios.json](scenarios.json)과 [Control 공통 설정](config/common.param.yaml)에 있다. 입력 발행률은 판단 파티션의 궤적 출력 주기와 별개다.

## 주입 토픽

| 토픽 | 메시지 | 주입 내용 | 목표 주기 |
|---|---|---|---:|
| `/perception/object_recognition/objects` | `PredictedObjects` | HWY-01/02는 빈 배열, HWY-03은 정지 차량 ID 191~195 다섯 대 | 10Hz |
| `/planning/scenario_planning/max_velocity_default` | `VelocityLimit` | 세 시나리오에서 `max_velocity: 16.6666666667`m/s(60km/h), `sender: town06_scenario_limit` | 구독자 연결 후 1회 |
| `/highway/ego_markers` | `MarkerArray` | 자차 Odometry로 만든 빨간 주행 방향 화살표(`id=1`), 하늘색 실제 주행 흔적(`id=2`), 차속 텍스트(`id=3`)의 RViz 표시 | 10Hz |

객체 토픽은 `RELIABLE`, depth 10이다. 속도 상한과 RViz 마커 토픽은 `RELIABLE`, `TRANSIENT_LOCAL`, depth 1이다. 주입기는 필요한 객체 토픽 구독자를 최대 20초 기다린 뒤 발행한다. 객체 메시지와 속도 상한 메시지에는 발행 시점의 ROS 시각을 기록한다. 객체 10Hz는 `time.sleep()` 기반, 마커 10Hz는 ROS 타이머 기반 목표값이므로 실제 메시지 간격에는 실행 환경의 지연이 생길 수 있다. 10Hz 객체 주기는 사용 중인 Perception 이미지의 다중 객체 추적기 설정(`/opt/autoware/share/autoware_launch/config/perception/object_recognition/tracking/multi_object_tracker/multi_object_tracker_node.param.yaml`)에 있는 `publish_rate: 10.0`을 기준으로 한다. 속도 상한은 [Autoware 원본 RViz 패널](https://github.com/autowarefoundation/autoware_universe/blob/main/visualization/tier4_state_rviz_plugin/src/autoware_state_panel.cpp)의 사용자 적용 시 단발 발행 방식에 맞춰, 구독자 연결을 확인한 뒤 한 번 발행하고 `TRANSIENT_LOCAL`로 유지한다.

시각화 코드는 `/localization/kinematic_state` (`Odometry`)를 **구독**해 자차 마커를 만든다. 빨간 화살표는 최신 차량 자세를, 하늘색 `LINE_STRIP`은 지나간 위치를 연결한 실제 주행 흔적을 나타낸다. 주행 흔적에는 이전 점에서 0.25m 이상 이동한 위치를 추가하고, 회차 시작 시 차량 위치가 크게 바뀌면 이전 흔적을 지운다. 이 선은 `/planning/scenario_planning/trajectory`의 계획 궤적과 다르다. Odometry 토픽은 시나리오 코드가 발행하지 않으며, Town06 주입기는 신호등이나 빈 장애물 점군을 발행하지 않는다.

## 시나리오별 입력값

좌표는 지도 `map` 프레임의 미터, 방향은 도 단위다. 출발 방향은 세 시나리오 모두 0°이며, 목적지 방향도 HWY-02를 제외하면 0°다.

| 시나리오 | 자차 출발 위치·방향 → 목적지 위치·방향 | 인지 객체 입력 |
|---|---|---|
| HWY-01 | `(80, -237.6, 0°)` → `(625, -152.53, 0°)` | 빈 객체 배열 |
| HWY-02 | `(300, -137.2, 0°)` → `(560, 24.2, 180°)` | 빈 객체 배열 |
| HWY-03 | `(100, -248.1, 0°)` → `(400, -248.2, 0°)` | `x=260`의 5개 차로에 정지 차량 ID 191~195 |

HWY-03의 차량은 `y=-237.7, -241.2, -244.7, -248.2, -251.7`에 각각 한 대씩 놓인다. 모두 `CAR`로 분류하고 길이·너비·높이 `4.5 × 1.9 × 1.6m`, 속도 `vx=0m/s`로 발행한다. `PredictedObjects` 메시지의 `frame_id`는 `map`이며, 객체 ID·존재 확률 1.0·분류 확률 1.0·위치·방향·속도·크기를 채운다. 이 주입기는 차량의 **예측 경로를 넣지 않는다**. 설정상 `x` 위치는 `x + vx × 경과 시간`으로 계산하지만, 이 시나리오에서는 `vx=0`이므로 차량이 계속 같은 위치에 있다.

HWY-01/02는 객체가 없는 상태를 빈 `PredictedObjects`로 주기적으로 발행한다. 시나리오 스택은 Perception 이미지의 객체 추적·예측 및 빈 객체 발행기를 제외해, 이 토픽의 발행자를 주입기 하나로 유지한다. 세 시나리오의 계획 속도 상한 60km/h는 목표 상한이며 실제 최고속도는 경로 형상과 가감속 제약에 따라 달라질 수 있다.

## 시작 절차와 발행 시간

`run_scenario.sh`는 회차마다 시각화 코드를 시작해 속도 상한 토픽의 구독자 연결을 확인한 뒤 한 번 발행한다. 이후 발행기가 살아 있는 동안 마지막 값이 유지되며 주기적으로 재발행하지 않는다. 모든 HWY 시나리오에서 객체 주입기를 `--hold`로 실행해 10Hz 발행을 유지한다. 객체 발행기는 구독자가 연결된 뒤 시작하고, 자차 출발·경로 설정 전에 실행된다. 객체의 별도 활성화 거리나 시간 조건은 없다. 회차 종료 시 객체 발행기를 중지하며, `--hold` 실행에서는 종료할 때 빈 객체 메시지를 별도로 발행하지 않는다. 시각화 코드는 고정 기록 시간이 끝난 뒤 차량이 계속 움직일 때도 10Hz 마커 발행과 속도 상한의 마지막 값 제공을 유지하다가 다음 회차 시작 또는 스택 종료 시 중지된다.

기본 기록 시간은 HWY-01/02가 회차당 100초, HWY-03이 70초다. 이 시간은 객체 발행 주기와 별개이며 실행 명령의 세 번째 인수로 바꿀 수 있다. [공통 start_drive.py](../common/start_drive.py)는 `/initialpose3d`에 초기 위치를 확인될 때까지 반복 발행하고, `/api/routing/set_route_points` **서비스**로 목적지를 설정하며, `/api/operation_mode/change_to_autonomous` **서비스**로 자율주행을 요청한다. 반복 회차에서는 정지와 이전 경로 삭제 서비스도 호출한다. 이 설정 호출은 주기적 객체 발행 루프에 포함되지 않는다. `/planning/scenario_planning/trajectory`는 판단 파티션의 **출력**이며 주입기가 발행하지 않는다.

## 코드와 실행

- 시나리오 좌표와 객체 설정: [scenarios.json](scenarios.json)
- HWY-03 객체 생성과 10Hz 발행: [publish_inputs.py](publish_inputs.py)
- Control·계획 속도 상한: [config/common.param.yaml](config/common.param.yaml)
- 시작 시 단발 속도 상한과 10Hz RViz 마커: [공통 visualize_drive.py](../common/visualize_drive.py)
- 자차 시작과 경로 설정: [공통 start_drive.py](../common/start_drive.py)
- 반복 시험 실행: [run_scenario.sh](run_scenario.sh)

패키지 루트 `OSS_입회평가/코드`에서 예를 들면 `./SCENARIOS/town06-highway/run_scenario.sh HWY-03 5`로 5회 실행한다. RViz 실행 및 결과 파일 위치는 [패키지 README](../../README.md)의 실행·결과 절을 따른다.

새 회차의 결과 폴더에는 Town01과 같은 `inputs.log`, `frames.jsonl`, `analysis.json`을 저장한다. `frames.jsonl`의 `signals.colors`는 빈 객체이고 `signals.received_ns`는 `null`이며, 나머지 궤적·자차·객체 필드 구조는 Town01과 같다. 이전 회차의 `objects.log`와 `visualize.log`는 변경하지 않는다.
