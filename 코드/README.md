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
| [`../01_궤적생성주기/`](../01_궤적생성주기/README.md) | 궤적 수와 출력 주파수(Hz) 집계·그래프 |
| `work/decision-ap/docker/`, `work/decision-ap/ros/` | AA 스택 실행에 필요한 런타임 스크립트 |

두 시나리오 폴더는 `SCENARIO_INPUTS.md`, `scenarios.json`, `run_rviz.sh`, `run_scenario.sh`, `run_once.sh`, `publish_inputs.py`를 같은 구성으로 둔다. 반복 실행·지도 준비·차량 출발·주행 시각화는 `SCENARIOS/common/`의 스크립트를 함께 사용한다. Town01에만 주행 분석·native 비교 코드가 추가로 있다. RViz 설정은 `MAP/` 아래에 있다.

Town01과 Town06은 **별도 스택**에서 실행한다. Docker와 X11/RViz 환경이 필요하며, 이 PC에 다음 amd64 Docker 이미지가 있어야 한다.

| 용도 | 이미지 |
|---|---|
| Perception | `ghcr.io/oss-test-group/adsw-perception:latest` |
| Control | `ghcr.io/oss-test-group/adsw-control:latest` |
| Town01·Town06 AA | `decision-ap-integrated:scenario-8hz` |

### 실행 이미지와 시나리오 입력 인터페이스

아래는 평가에 사용하는 주요 ROS 인터페이스다. 화살표는 발행자에서 구독자로 향한다. Town01과 Town06은 같은 구조로 각각 별도 스택에서 실행한다.

```mermaid
flowchart LR
    Map["Lanelet2 / PCD 지도 파일"] --> P
    Overlay["시나리오용 launch 설정<br/>객체 추적·예측 및 빈 객체 발행기 제외"] -. "객체 출력 경로 제거" .-> P

    subgraph Images[Docker 이미지]
        P["Perception<br/>adsw-perception"]
        D["Decision<br/>decision-ap-integrated:scenario-8hz"]
        C["Control<br/>adsw-control"]
        Sim["차량 시뮬레이터<br/>adsw-control 내부"]
    end

    subgraph Scenario[시나리오 실행 코드]
        U["Town01 / Town06 입력 주입기"]
        Start["출발·경로 설정"]
        Limit["Town06 속도 상한 발행기"]
    end

    P -- "/map/vector_map" --> D
    P -- "/map/vector_map" --> C
    P -- "/perception/obstacle_segmentation/pointcloud" --> D
    U -- "/perception/object_recognition/objects<br/>PredictedObjects · 10 Hz" --> D
    U -- "/perception/object_recognition/objects" --> C
    U -- "Town01: /perception/traffic_light_recognition/traffic_signals" --> D
    U -- "Town01: 빈 /perception/obstacle_segmentation/pointcloud" --> D
    Limit -- "/planning/scenario_planning/max_velocity_default" --> D
    Start -- "/initialpose3d · 경로/자율주행 API 서비스" --> C
    C -- "/control/command/control_cmd" --> Sim
    Sim -- "/localization/kinematic_state · Odometry" --> D
    Sim -- "/localization/kinematic_state" --> U
    D -- "/planning/scenario_planning/trajectory<br/>목표 8 Hz" --> C
```

`/perception/object_recognition/objects`는 주입기가 단독으로 발행한다. Perception 이미지의 해당 출력을 메시지 중간에서 가로채는 방식이 아니라, [시나리오용 launch 설정](SCENARIOS/common/perception_overlay/perception_simulator_component.launch.xml)에서 객체 추적·예측 노드와 빈 객체 발행기를 시작하지 않는다. URB-01/02와 HWY-01/02는 빈 객체 배열을, URB-03은 보행자를, HWY-03은 정지 차량 5대를 주입한다. Town01의 빈 점군은 시나리오 입력이며 Perception 이미지도 같은 점군 토픽을 발행할 수 있다. 출발·경로 설정은 주기적 인지 주입과 별도로 수행한다.

Perception과 Control의 표준 이미지는 스택 실행기가 필요할 때 GHCR에서 받을 수 있다. AA 이미지는 이 패키지에 포함되지 않으며 Docker에 이미 로드되어 있어야 한다. 이 패키지는 **실행용**이다. AA 이미지 재빌드에 필요한 전체 `decision-ap` 소스와 SDK는 포함하지 않았다.

Town01과 Town06은 같은 `scenario-8hz` AA 이미지를 사용한다. 이 이미지는 별도 `decision-ap` 소스의 최종 궤적 Event 12506 발행 목표를 9Hz에서 **8Hz(125ms)**로 바꿔 다시 빌드한 것이다. Odometry 입력(40Hz)의 타임스탬프를 기준으로 발행 시점을 결정한다. 기존 스택이 실행 중이면 종료한 뒤 다시 시작해야 새 이미지가 적용된다.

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

`run_scenario.sh`가 열린 지도·스택을 재사용한다. HWY-02/03은 ID만 바꿔 같은 두 번째 터미널에서 실행한다. 5회 동안 지도를 다시 로드하지 않으며, 각 회차 결과는 `SCENARIOS/town06-highway/results/HWY-XX/batch-.../run-01`부터 `run-05`까지 저장한다. 기본 기록 시간은 회차당 HWY-01/02가 100초, HWY-03이 70초다. Town06의 Control·계획 속도 상한은 [공통 설정](SCENARIOS/town06-highway/config/common.param.yaml)의 60km/h이며 실제 차속은 경로와 가감속 제약에 따라 달라진다. 시간을 바꾸려면 세 번째 인수를 사용한다(예: `HWY-01 5 180`). 첫 번째 터미널을 종료하면 지도·스택·RViz도 종료된다. 입력과 장애물 배치는 [Town06 시나리오 입력 사양](SCENARIOS/town06-highway/SCENARIO_INPUTS.md)을 참조한다.

`run_scenario.sh`만 실행해도 지도·스택·RViz를 한 번 시작하고 5회 후 자동으로 종료한다. Town01과 마찬가지로 시나리오별 실행 래퍼 없이 `run_scenario.sh`의 첫 번째 인수로 ID를 지정한다.


## 계획 궤적 생성 주기 집계

집계 방법·결과·그래프는 [01_궤적생성주기](../01_궤적생성주기/README.md)에서 관리한다.

Town01 RViz의 `Ego Odometry`는 현재 자세 화살표 1개만 표시한다. 파란 주행 이력은 `Ego Vehicle + Speed + Trail`에서 나오며, 회차 시작과 차량 위치 초기화 시 이전 마커를 지운다. RViz가 이미 열려 있다면 변경된 `MAP/carla-town01-urban/town01.rviz` 설정은 RViz를 다시 열 때 적용된다.

## 장애물 입력의 Decision 처리 시각 단독 시험

URB-03 보행자 또는 HWY-03 정지 차량을 **한 번의 시험에서 3초 간격으로 5번** 발행한다. AP와 native는 **별도 실행**한다. 각 실행에서 지도·경로를 준비하고 5초 기다린 뒤 장애물을 발행하며, 주행 모드로 전환하지 않은 정지 상태에서 계측한다. 필요한 로컬 이미지는 `decision-ap-integrated:five-stage-20261217`과 `decision-latency:five-stage-20261217`이다.

**AP 시험:** 첫 번째 터미널에서 스택을 유지하고, 두 번째 터미널에서 시험을 한 번 실행한다.

```bash
cd /home/sujin/Documents/01_GIT/01_OSS/OSS_입회평가/코드
./SCENARIOS/object-latency/run_ap_stack.sh URB-03
```

```bash
cd /home/sujin/Documents/01_GIT/01_OSS/OSS_입회평가/코드
./SCENARIOS/object-latency/run_scenario.sh URB-03 ap
```

AP 시험 후 첫 번째 터미널에서 Ctrl-C로 스택을 종료한다. **native 시험:** 같은 방식으로 스택을 따로 시작한다.

```bash
./SCENARIOS/object-latency/run_native_stack.sh URB-03
```

```bash
./SCENARIOS/object-latency/run_scenario.sh URB-03 native
```

native 스택 스크립트도 RViz를 띄운다. Town01은 `MAP/carla-town01-urban/town01.rviz`, Town06은 `MAP/carla-town06-highway/town06.rviz` 설정을 사용한다. 화면 연결이 없는 환경에서는 RViz만 생략한다. 화면이 있어도 RViz 없이 실행하려면 `NATIVE_RVIZ=false ./SCENARIOS/object-latency/run_native_stack.sh URB-03`을 사용한다. 이미 실행 중인 native 스택에는 설정이 적용되지 않으므로 첫 번째 터미널을 종료하고 다시 시작한다.

고속도로 장애물 시험은 네 명령의 `URB-03`을 `HWY-03`으로 바꾼다. `run_scenario.sh`에는 반복 횟수 인수가 없으며, 실행할 때마다 5개 메시지를 기록한 새 결과 폴더를 만든다. 예를 들면 `SCENARIOS/town01-urban/results/URB-03/object-latency/run-날짜-번호-ap/`와 `...-native/`다. 시험 스크립트는 `metadata.json`, `setup.log`, `publisher.jsonl`, `ap-events.log` 또는 `native-events.log`만 저장한다. `samples.csv`와 `summary.json`은 사용자가 분석 스크립트를 실행할 때 생성된다. 스택 기동 로그는 `logs/object-latency/` 아래에 저장한다.

### 객체 지연 시험 결과 파일

아래 설명은 실제 AP 시험 폴더 `SCENARIOS/town01-urban/results/URB-03/object-latency/run-20261217_135534-1325717-ap/`를 기준으로 한다. native 시험 폴더는 `ap-events.log` 대신 `native-events.log`를 생성한다.

| 파일 | 내용과 확인할 항목 |
|---|---|
| `metadata.json` | 시나리오(`scenario`), 대상 스택(`target`), native 분석 대상 모듈(`native_module`), 예상 장애물 메시지 수(`expected_messages`: 5). 분석기가 읽는 시험 설정이다. |
| `setup.log` | 차량 초기 위치, 정지 모드 전환, 경로 설정 서비스의 응답. 초기 위치·경로 설정에 실패했다면 먼저 확인한다. 지도 기동 오류는 `logs/object-latency/`의 스택 로그에서 확인한다. |
| `publisher.jsonl` | 주입기가 기록한 JSON 이벤트. `object_publish`가 정확히 5줄인지 확인한다. 각 줄의 `stamp_sec`, `stamp_nsec`, `id0`는 단계별 로그와 대응하는 키이고, `injector_pub_start_mono_ns`는 해당 스택의 `publish()` 호출 직전 단조 시각이다. AP와 native를 따로 실행하므로 `mirror_pub_*` 값은 `null`이다. `inputs_started`는 주입기 시작 이벤트이며 장애물 발행 건수에 포함하지 않는다. |
| `ap-events.log` | AP Decision 컨테이너에서 추출한 객체 계측 원본 줄. `ap_bridge_recv`는 ServiceCreator ROS 콜백 수신, `ap_recv`는 Decision AP 입력 콜백, `ap_use`는 계획 루프에서 객체를 꺼낸 시점이다. 각 줄의 `mono_ns`는 해당 단계의 단조 시각이다. |
| `native-events.log` | native 시험에서 생성된다. `native_recv`는 같은 객체 토픽의 계측용 수신 콜백, `native_use`는 원래 `takeData()` 이후 계획 함수의 객체 사용 시점이다. 여러 계획 모듈의 줄이 들어갈 수 있으며 분석기는 `metadata.json`의 모듈만 선택한다. |
| `samples.csv` | **분석 스크립트 실행 후 생성.** 장애물 메시지 1건당 1행, 정상 시험이면 5행. `*_ms` 열은 **해당 단계의 `mono_ns` − `injector_pub_start_mono_ns`**를 ms로 환산한 값이다. 단계에 대응하는 로그가 없으면 해당 칸이 빈다. |
| `summary.json` | **분석 스크립트 실행 후 생성.** 발행 건수(`published`), 단계별 대응 건수(`stage_count`), 단계별 지연 평균 ms(`stage_mean_ms`), 누락된 메시지·단계(`missing`). `missing`이 비어 있고 각 단계가 5건이면 전체 대응에 성공한 것이다. |

예를 들어 위 AP 폴더의 첫 장애물은 `publisher.jsonl`의 `stamp_sec=1797483348`, `stamp_nsec=192266398`, `id0=212`가 `ap-events.log`의 세 단계와 일치한다. `ap_use`의 `mono_ns`에서 발행 직전 시각을 빼면 `samples.csv` 첫 행의 `ap_use_ms=8.2`가 된다. `stamp`는 **메시지 대응용 ROS 시각**, `mono_ns`는 **지연 계산용 단조 시각**이다.

AP와 native 양쪽 결과 폴더를 분석하면 두 실행의 평균 비교가 **터미널에 출력**된다. `comparison.json`은 생성하지 않는다. 두 실행은 독립적이므로 같은 발행 메시지끼리 짝지은 결과로 해석하지 않는다. 스택 기동 로그는 실행 결과 폴더가 아닌 `logs/object-latency/`에 저장된다.

시험 중에는 분석이 자동 실행되지 않는다. 두 시험을 마친 뒤 최신 AP·native 실행 로그를 찾아 분석하고 비교하려면 사용자가 다음처럼 실행한다.

```bash
./ANALYSIS/02_object_latency/analyze.py URB-03
./ANALYSIS/02_object_latency/analyze.py HWY-03
```

분석기는 주입기의 `header.stamp`와 첫 객체 ID로 각 단계의 로그를 연결하고 5건 중 빠진 단계를 표시한다. AP에서는 `ap_bridge_recv`, `ap_recv`, `ap_use`를, native에서는 `native_recv`, `native_use`를 기록한다. 각 단계의 지연은 **그 실행의 주입기 `publish()` 호출 직전**부터 계산한다. AP와 native는 별도 실행이므로 서로 다른 실행의 메시지를 같은 발행 건으로 직접 대응시키지 않는다.

특정 실행만 분석하려면 해당 결과 폴더를 한 인수로 준다. AP와 native 결과 폴더를 **두 인수**로 주면 선택한 두 실행의 비교값을 터미널에 출력한다. 서로 다른 실행의 평균 비교이며 메시지별 짝 비교는 아니다.

위 5건 시험은 객체를 계획에 사용하기까지의 지연을 측정한다. 10Hz 장애물 입력 후 궤적 출력 시점을 비교하는 시험은 별도 폴더 [02_객체인지출력시점비교](../02_객체인지출력시점비교/README.md)로 옮겼다.

## 10Hz 장애물 입력 → 궤적 출력 시험

실행 스크립트, 지도, 분석기, 결과 로그는 [별도 시험 폴더](../02_객체인지출력시점비교/README.md)에 있다. 이 폴더에서 명령을 실행하고 새 결과를 저장한다.

새 경로에서 수행한 짧은 실행 점검은 [verification/README.md](verification/README.md)에 기록했다. 전체 시나리오의 완료 여부는 위 실행 시간으로 각각 주행해 확인한다.
