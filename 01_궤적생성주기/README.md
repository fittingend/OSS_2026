## 계획 궤적 생성 주기 시나리오 실행·집계

이 폴더에서 URB-01~03과 HWY-01~03을 실행하고 결과를 `results/<시나리오>/`에 저장한다. 지도, 스택, 입력 주입기 등 공통 실행 코드는 `../코드/`를 사용한다. ARM64 보드에서 Docker와 X11/RViz를 사용한다. 화면 없이 실행하려면 첫 번째 터미널에서 스택 시작 전에 `export KATECH_RVIZ=false`를 설정한다.

`arm64_env.sh`에서 공통 런처의 `ARCH=aarch64`(Docker 플랫폼 `linux/arm64`)와 Decision-AP 이미지를 지정한다.

- Decision-AP는 보드에서 빌드한 `decision-ap-integrated:local-aarch64`를 사용한다. 다시 빌드한 뒤에는 스택을 종료하고 다시 시작한다.
- Perception과 Control은 기본적으로 `ghcr.io/oss-test-group/adsw-perception:latest`와 `ghcr.io/oss-test-group/adsw-control:latest`를 사용한다. 공통 런처가 로컬에 없는 기본 이미지만 GHCR에서 받는다. 다른 로컬 ARM64 이미지를 쓰려면 `KATECH_PERCEPTION_IMAGE`, `KATECH_CONTROL_IMAGE`에 해당 태그를 지정한다.
- 아래 8Hz는 평가 목표다. 로컬 빌드의 실제 주기는 실행 후 집계 표에서 확인한다.

Town01과 Town06은 서로 다른 지도·스택을 사용한다. **첫 번째 터미널**에서 Town01 스택을 시작하고 지도가 준비될 때까지 기다린다. 이 터미널은 시나리오 실행 중 열어 둔다. 스택 로그는 이 폴더의 `logs/town01-map/stack-logs/`에 저장된다.

```bash
cd "$HOME/Desktop/OSS_입회시험_2026/01_궤적생성주기"
./run_stack.sh URB
```

**두 번째 터미널**에서 URB-01~03을 순서대로 실행한다. 기본 반복 횟수는 시나리오당 5회다. 세 시나리오는 첫 번째 터미널의 Town01 지도·스택을 재사용한다. 끝나면 집계 표를 출력하고 그래프를 갱신한다.

```bash
cd "$HOME/Desktop/OSS_입회시험_2026/01_궤적생성주기"
./run_all.sh URB 5
```

Town01 실행이 끝나면 첫 번째 터미널에서 Ctrl-C로 스택을 종료한다. 이어서 첫 번째 터미널에서 Town06 스택을 띄운다. 스택 로그는 `logs/town06-map/stack-logs/`에 저장된다.

```bash
./run_stack.sh HWY
```

Town06 지도가 준비되면 두 번째 터미널에서 HWY-01~03을 실행한다. 세 시나리오는 같은 Town06 스택을 재사용한다.

```bash
./run_all.sh HWY 5
```

시나리오 하나만 실행하려면 스택을 먼저 띄운 뒤 `./run_scenario.sh URB-01 5` 또는 `./run_scenario.sh HWY-03 5 70`을 사용한다. 두 번째 인수는 반복 횟수(기본 1회), 세 번째 인수는 회차당 기록 시간(초)이다. 실행 스크립트는 해당 스택이 없으면 오류를 내고 시작하지 않는다.

집계는 이 폴더의 `results/`만 읽는다. 아래 명령은 결과가 저장된 뒤 별도로 다시 실행할 수 있다.

```bash
./trajectory_period.py
```

스크립트는 URB-01~03과 HWY-01~03의 모든 `results/**/run-*` 폴더를 찾아 `trajectory-stamps.csv`의 연속된 `/planning/scenario_planning/trajectory` 메시지 header 시각 차이로 Hz를 계산한다. 파일이 없으면 `frames.jsonl`의 시각을 사용한다. `궤적수`는 `drive.json`의 수신 메시지 수이며, `주기회차`는 연속 시각이 2개 이상 있어 주기를 계산한 회차 수다. `최저·최고`는 개별 메시지 간격의 역수, `평균`은 전체 간격의 평균을 Hz로 환산한 값이다. `표준편차(Hz)`는 각 간격을 Hz로 환산한 값들의 모집단 표준편차다. 회차 사이의 공백과 Town01의 주행 전 5초 미리보기 공백 및 그 직후 간격은 제외한다. 이 값은 저장된 ROS 메시지 시각으로 구한 **관측 주기**이며, 판단 파티션 내부 함수의 실행 시간을 직접 측정한 값은 아니다.

아래 값은 2026-12-17에 `../코드/SCENARIOS/`에 저장한 기존 `scenario-8hz` 이미지의 Town06 기록이다. 새 `results/`의 집계에는 포함되지 않는다. 평균은 전체 메시지 간격의 평균을 Hz로 환산한 값이다.

| 시나리오 | 완료 회차 | 궤적 수 | 평균(Hz) | 표준편차(Hz) |
|---|---:|---:|---:|---:|
| HWY-01 | 2 | 1,597 | 7.980 | 0.200 |
| HWY-02 | 2 | 1,599 | 7.995 | 0.100 |
| HWY-03 | 2 | 1,121 | 8.001 | 0.060 |

시나리오별 주파수 시간 그래프와 분포 이미지는 다음 명령으로 다시 만든다. `matplotlib`이 필요하며, 표와 동일한 메시지 간격 제외 규칙을 사용한다. 점선은 평가 목표 **8Hz**다.

```bash
./plot_trajectory_frequency.py
```

| Town01 | Town06 |
|---|---|
| [URB-01 그래프](plots/URB-01-frequency.png) | [HWY-01 그래프](plots/HWY-01-frequency.png) |
| [URB-02 그래프](plots/URB-02-frequency.png) | [HWY-02 그래프](plots/HWY-02-frequency.png) |
| [URB-03 그래프](plots/URB-03-frequency.png) | [HWY-03 그래프](plots/HWY-03-frequency.png) |

그래프는 마지막으로 그래프 생성 명령을 실행했을 때의 `results/`를 나타낸다. 현재 파일에는 아직 새 실행 결과가 없어 데이터 없음으로 표시된다. 새 결과가 생긴 뒤 명령을 다시 실행하면 채워진다.

