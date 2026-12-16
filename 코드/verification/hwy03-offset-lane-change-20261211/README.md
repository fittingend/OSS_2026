# HWY-03 장애물 위치·차로 연결 시험 (2026-12-11)

확정본 `SCENARIOS/town06-highway/scenarios.json`과 원본 `MAP/carla-town06-highway`는 수정하지 않았다. ROS2 네이티브 판단 이미지 `ghcr.io/oss-test-group/adsw-decision:v0.2.0`에서 시험했다. 각 주행은 80초 동안 기록했고, 객체 1대(ID 194, CAR, 정지, 4.5×1.9m)를 40Hz로 주입했다. 출발점은 `(100,-248.1)`, 장애물 중심은 `(260,-249.3)`이다.

## 결과

| 시험 | 지도·목표 | 최종 위치 (m) | 최대 y (m) | 판정 |
|---|---|---|---:|---|
| `native/` | 원본 지도, `(400,-248.2)` | `(249.959,-248.111)` | -248.062 | 장애물 앞 정지 |
| `connected-map-native/` | 시험용 연결 지도, `(400,-248.2)` | `(399.972,-248.200)` | -246.597 | 차로 내 좌측 회피 후 복귀·목표 도착 |
| `left-goal-native/` | 시험용 연결 지도, `(400,-244.7)` | `(227.059,-248.103)` | -248.062 | 차선 변경 후보 생성, 실제 주행은 정지 |

실제 위치는 각 폴더의 `drive.csv`, 집계는 `drive.json`에 있다. `trajectory-comparison.png`는 장애물 인근의 세 주행을 비교한다. 두 번째 시험의 최대 좌측 이동은 원래 차로 중심 `y≈-248.11`에서 약 1.51m이다. 왼쪽 차로 중심 `y≈-244.61`까지 이동한 것은 아니므로 **완전한 차선 변경으로 판정하지 않는다.**

## 지도 변경과 원인 확인

원본 지도에서 주행 차로 lanelet `6967`과 왼쪽 lanelet `6960`은 같은 위치의 경계를 별도 way ID로 사용한다. Lanelet2 경로 그래프에서 `6967.left()`는 `None`이다. 시험용 지도 `MAP/carla-town06-highway-lanechange-trial`에서는 lanelet `6960`의 오른쪽 경계를 `6962`로 바꾸어 `6967`의 왼쪽 경계와 공유하고, way `6962`에 `type=line_thin`, `subtype=dashed`를 설정했다. 경로 그래프에서 `15728→6967` 연결과 `6967.left()=6960`을 모두 확인했다. 앞 구간과의 연결을 끊는 첫 지도 수정은 사용하지 않았다.

기존 목적지가 원래 차로이면 시험 이미지의 `getLaneChangeTarget()`은 선호 차로 방향의 대상을 얻지 못한다. 목표를 왼쪽 차로로 바꾼 세 번째 시험에서는 `/planning/path_candidate/avoidance_by_lane_change`에 점이 있는 후보 경로와 `/planning/cooperate_status/avoidance_by_lane_change_left`의 `safe: true`를 관찰했다. 그러나 실제 차량은 x≈227에서 정지했다. 아래 코드 추적에서 후보가 실제 주행 경로로 승격되지 않는 원인을 확인했다.

### 차선 변경이 실행되지 않은 코드 원인

이미지 `ghcr.io/oss-test-group/adsw-decision:v0.2.0`의 revision 라벨은 `5c72f096c2c7d1dfc9c01cc3297899e2f6aec05e`이고, 로컬 `katech-autoware` HEAD와 일치한다. 실행 중 노드의 `enable_all_modules_auto_mode`는 `true`였다. 따라서 외부 RTC 명령을 기다리는 설정은 아니다. `requested: false`는 `RTCInterface::updateCooperateStatus()`의 기본 인수이고, `auto_mode: true`에서는 `safe: true`이면 `isActivated()`가 참을 반환한다.

하지만 `AvoidanceByLaneChangeInterface::processOnEntry()`가 `waitApproval()`을 호출한 뒤, 이 모듈에는 실행 중 `clearWaitingApproval()` 호출이 없다. 공통 `SceneModuleInterface::isWaitingApproval()`은 내부 `is_waiting_approval_` 또는 `WAITING_APPROVAL` 상태 중 하나라도 참이면 참이다. 공통 `run()`은 그 값으로 `planWaitingApproval()`을 계속 선택한다. 이 함수는 후보를 발행하면서 주행 경로에 정지점을 삽입한다. `clearWaitingApproval()`은 `onExit()`에서만 호출된다. 따라서 이번 이미지에서 모듈이 자동 승인 상태로 바뀌더라도 후보 경로가 실제 주행 경로로 승격되지 않는 코드 경로가 확인된다. 주행 중 RViz 후보 경로가 보이면서 차량이 x≈227에서 멈춘 현상과 일치한다.

2026-12-11 재실행에서도 최종 위치 `(227.072,-248.103)`, 최고 속도 `15.060km/h`, 최대 횡방향 편차 약 `0.038m`로 실제 차선 변경이 없었다. 이전 실행 자료는 `left-goal-native-initial/`에 보관했다.

## 재현

패키지 루트에서 첫 터미널에 `bash verification/hwy03-offset-lane-change-20261211/connected_run_native_stack.sh`, 두 번째 터미널에 `bash verification/hwy03-offset-lane-change-20261211/connected_run_native_trial.sh`를 실행한다. 왼쪽 목표 시험은 두 스크립트 이름의 `connected_`를 `left_goal_`로 바꾼다. 각 시험 후 첫 터미널을 Ctrl+C로 종료해 컨테이너와 로그를 정리한다. 동일한 컨테이너 이름을 사용하므로 시험을 동시에 실행하지 않는다.

## RViz에서 후보 경로 확인

왼쪽 목표 시험의 스택을 실행한 뒤 `bash verification/hwy03-offset-lane-change-20261211/run_native_rviz.sh`로 RViz를 열고, `left_goal_run_native_trial.sh`를 실행한다. 기본 Town06 RViz 설정의 **Displays → Planning → BehaviorPlanning → PathChangeCandidate_AvoidanceByLC**가 이미 켜져 있으며 `/planning/path_candidate/avoidance_by_lane_change`를 구독한다. 후보 경로가 있는 동안 실제 RViz 화면을 `rviz-candidate-live.png`로 저장했다. 같은 주행 중 `ros2 topic echo --once`로 확인한 후보 메시지에는 경로점 70개가 있었다. 후보 경로 표시와 차량의 실제 차선 변경은 별개이며, 이 시험의 차량은 정지했다. RViz 종료는 `docker stop hwy03-native-rviz`로 한다.
