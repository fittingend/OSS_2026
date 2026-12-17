# HWY-03 / URB-03 객체 발행부터 Decision 처리까지 5단계 평균

각 시나리오에서 지도와 경로를 준비한 뒤, 같은 `PredictedObjects`를 AP(ROS 도메인 42/44)와 native(45/46)에 직접 발행했다. 장애물 메시지는 **총 5회**, 약 **3초 간격**으로 발행했다. 주행 모드 전환은 요청하지 않고 정지 상태에서 계획 루프를 실행했다. 두 스택은 같은 Docker 네트워크에 두되 ROS 도메인으로 분리했다.

주입기의 각 도메인 `publish()` 호출 직전 단조 시각을 기준으로 삼았다. `(header.stamp.sec, header.stamp.nanosec, 첫 객체 ID)`로 다섯 단계의 로그를 대응했다. 아래 단위는 ms이며 모두 **발행→해당 단계의 평균**이다.

| 시나리오 | native_recv | native_use | ap_bridge_recv | ap_recv | ap_use | 단계별 대응 |
|---|---:|---:|---:|---:|---:|---:|
| HWY-03 | 0.486 | 82.566 | 0.402 | 0.884 | 16.450 | 모두 5/5 |
| URB-03 | 0.558 | 60.811 | 0.385 | 0.989 | 18.204 | 모두 5/5 |

`native_recv`는 원래 polling 구독 경로와 같은 ROS 토픽에 추가한 **계측용 수신 콜백** 시각이다. `native_use`는 원래 `takeData()` 이후 계획 함수가 객체를 꺼내 사용한 시각이다. `ap_bridge_recv`는 ServiceCreator의 ROS 수신 콜백 시작, `ap_recv`는 Decision AP 입력 콜백, `ap_use`는 Decision AP 계획 루프에서 객체를 꺼낸 시각이다. 따라서 `native_recv`는 원래 polling 구독 객체의 DDS 내부 도착 순간과 완전히 같은 지점은 아니다.

이번 실행에서 native 수신은 AP 브리지 수신과 비슷한 0.4~0.6ms였고, native 계획 사용까지의 차이는 대부분 계획 단계에서 발생했다. native_use와 ap_use의 평균 차이는 HWY-03에서 66.116ms, URB-03에서 42.607ms다. 이 차이는 계획 주기와 콜백 실행 시각을 포함하며 순수 객체 인지 알고리즘 계산 시간으로 해석할 수 없다. 각 시나리오 1회, 메시지 5건의 정지 상태 측정이다.

- HWY-03: [메시지별 CSV](../../SCENARIOS/town06-highway/results/object-latency-20261217/HWY-03/five-stage/five-stage-samples.csv), [요약 JSON](../../SCENARIOS/town06-highway/results/object-latency-20261217/HWY-03/five-stage/five-stage-summary.json), [AP 입력 로그](../../SCENARIOS/town06-highway/results/object-latency-20261217/HWY-03/five-stage/ap-results/HWY-03/run-01/inputs.log)
- URB-03: [메시지별 CSV](../../SCENARIOS/town01-urban/results/object-latency-20261217/URB-03/five-stage/five-stage-samples.csv), [요약 JSON](../../SCENARIOS/town01-urban/results/object-latency-20261217/URB-03/five-stage/five-stage-summary.json), [AP 입력 로그](../../SCENARIOS/town01-urban/results/object-latency-20261217/URB-03/five-stage/ap-results/URB-03/run-01/inputs.log)
- [분석기](../../SCENARIOS/common/compare_five_stage_latency.py), [재실행 스크립트](../../SCENARIOS/common/run_five_stage.sh)
