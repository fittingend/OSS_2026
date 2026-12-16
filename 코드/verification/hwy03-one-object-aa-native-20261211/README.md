# HWY-03 주행 차선 장애물 1대 비교 (2026-12-11)

최종 `SCENARIOS/town06-highway/scenarios.json`은 수정하지 않았다. 이 검증에서만
`trial-scenarios.json`의 HWY-03 객체 ID 194 하나를 사용했다.

## 공통 입력

- 지도: `MAP/carla-town06-highway/lanelet2_map.osm` (SHA-256 `7fb71e8820868024ee39575158512049f75a14df7d55310e03861b40ee3e3c84`)
- 출발 `(100.0, -248.1)`, 목표 `(400.0, -248.2)` (map 좌표, m)
- 정지 차량 1대: ID 194, 중심 `(260.0, -248.2)`, 길이 4.5m, 너비 1.9m, 속도 0m/s
- 객체 입력: `/perception/object_recognition/objects`에 40Hz로 지속 발행
- 속도 상한 입력: Control `max_vel=16.6666666667m/s`와 `/planning/scenario_planning/max_velocity_default`에 동일한 60km/h 값 발행
- 기록: 각각 80초, odometry 3,200개

## 결과

| 항목 | AA 판단 파티션 | ROS2 네이티브 판단 파티션 |
|---|---:|---:|
| 최종 위치 x, y (m) | 249.895, -248.111 | 249.972, -248.111 |
| 장애물 중심까지 남은 x 거리 (m) | 10.105 | 10.028 |
| 최고 실제 속도 (km/h) | 35.548 | 15.062 |
| 최고 계획 속도 (km/h) | 36.014 | 15.012 |
| 최종 속도 (km/h) | 0.0 | 0.0 |
| 차량의 `y=-248.2` 기준 최대 편차 (m) | 0.138 | 0.138 |
| 궤적 메시지 수 | 3,196 | 801 |
| 차선 변경 / 목표 도착 | 없음 / 없음 | 없음 / 없음 |

두 파티션 모두 주행 차선을 유지하며 장애물 앞에서 정지했다. 정지점의 x 차이는
약 0.076m다. **최종 행동은 같지만 속도와 궤적 발행 주기는 다르므로 주행 과정 전체가
동일하다고 해석할 수 없다.** 네이티브는 60km/h 상한 입력이 있었지만 이번 주행의
계획 속도는 약 15km/h까지였다. 그 원인은 이 검증에서 분리하지 않았다.

각 `aa/`, `native/` 폴더의 `drive.csv`는 시간 순서의 실제 위치와 속도,
`drive.json`은 집계값, `trajectory.json`은 주행 시작 시점의 계획 궤적이다.
`objects.log`는 객체 주입 시작 기록이다. `aa/rviz.png`는 AA 정지 상태의
RViz 화면이다.

AA 이미지: `decision-ap-integrated:cpp-probe` (`892e9ac170ded40c1d2e7ad9d5bf3f282c63f8bf515ef05cffa4d2b8c2db3659`)

네이티브 이미지: `ghcr.io/oss-test-group/adsw-decision:v0.2.0` (`e68f5ba8109d70de205ab4364059a9c1b014cc588d875bbec98328b6cefe166c`)
