# 게이트볼 팀원 배포본 — Ubuntu 24.04 설치 지원 / 17단계 통합

## 포함 내용 및 제한
- 기존 3D 게임, 로비, 카메라 설정/맵 인식, ROS2 메시지, Core, Agent, GUI, 1~17단계 패치 적용 소스.
- `--pc`: 실제 Agent/GPT/음성/디버깅창과 가상 캐릭터 자동 경기. PC 자동 경기는 AI SOLO만 구현됨. 로컬 기하학 전략으로 타격을 계산하며 GPT는 대화/설명에 사용.
- `--camera`: 원래 로비의 연습게임/AI 대결/AI SOLO 및 카메라 인식, Agent, 전략 미리보기. **실제 로봇 자동 타격·실제 득점 연동은 미완료이며 이 실행기로 로봇을 구동하지 않습니다.** 기존 모션 소스만 보존. 외부 Doosan/OnRobot 드라이버 원본은 초기 ZIP에 실질적으로 없어서 미포함. 실물 연결 및 충돌 검증 필요.
- `--pc-offline`: API/DB 없는 로컬 AI SOLO 시뮬레이션. 기존 지도 또는 기본 지도 선택 후 시작.
- PC 모델은 평지이며 나무/언덕의 실제 높이 및 장애물은 복제하지 않음. 음성 끼어들기 실제 장비 확인 필요.
- 원본 보정 파일은 `reference/original_calibration/`에 참고용 보관. 팀원 카메라에서 새로 보정하고 맵 인식할 것. 실제 로봇 field_config 값은 별도 캘리브레이션 및 현장 확인 필요.
- 개발 PC의 가상환경, ROS 빌드 산출물, git 기록, 기존 DB 기록, 로그는 포함하지 않음. 요청에 따라 기존 Agent 배포본의 OpenAI API 키만 `.env`에 포함. 다른 비밀값은 복사하지 않음. `reference/`의 기존 문서는 초기 설계 참고용이며 현재 실행 방법은 이 README를 따를 것.

## 1. 준비 및 대상 환경
- Ubuntu 24.04 LTS Desktop, x86_64 (Intel/AMD 64비트), Python 3.12, ROS 2 Jazzy 기준. 팀원마다 사용자 이름이나 기존 가상환경이 달라도 설치 가능하도록 구성.
- Ubuntu 22.04/Humble, 26.04, ARM, WSL, 서버(디스플레이 없음)는 검증하지 않았으며 설치기는 지원 범위 밖에서 중단합니다.
- 인터넷, sudo 권한, 충분한 저장 공간(ROS2/모델/가상환경 설치에 필요), 정상 작동하는 그래픽 드라이버 필요. 가상 경기에는 로봇/카메라 불필요. 음성 입력에는 마이크 필요.
- 사용자 이름은 자유이지만 프로젝트 위치는 기존 소스 호환성을 위해 `~/gateball` 고정. 한 컴퓨터에서 기존 프로젝트를 덮어쓰지 마세요.
- ROS_DOMAIN_ID=60 고정. 기존 DDS 설정을 바꾸지 않습니다. 같은 ROS 그래프에서 다른 팀원의 프로그램과 동시에 실행하지 마세요.
- 라이브러리 다운로드 방식입니다. 바이너리 wheel, ROS2 패키지, MongoDB 이미지, 모델 파일 전부를 ZIP에 포함한 오프라인 설치본은 아닙니다.

## 2. 설치 (일반 사용자 터미널, 한 번만)

기존 ROS2/게임 노드 종료 후 실행. 기존 `~/gateball`이 있다면 반드시 별도로 백업하고 아래 명령을 진행합니다. 파일 관리자에서 압축을 풀어도 됩니다.

```bash
cd ~/Downloads
unzip gateball_team_ubuntu24_step17.zip
# ~/gateball이 없는 경우에만 실행:
mv -T ~/Downloads/gateball ~/gateball
bash ~/gateball/setup_team.sh --system
```

`--system`은 sudo를 이용해 Ubuntu 시스템 의존성, 필요한 경우 ROS2 Jazzy 공식 apt 저장소, ROS2 및 개발 도구, Docker, 오디오/그래픽 라이브러리를 설치합니다. 시스템 패키지가 이미 준비되어 있다면 `--system`은 생략 가능합니다. 실제 설치되는 목록은 `install_system.sh`에 있습니다. ROS2 공식 안내: https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html

이어서 프로젝트 전용 `.venvs/gateball_agent`, `.venvs/gateball_gui`를 Python 3.12로 생성하고 각각 requirements 파일을 설치합니다. 기존 `~/.venvs` 가상환경은 건드리지 않습니다. ROS2 4개 패키지를 `install_self`에 빌드하고, 기존 MongoDB 컨테이너가 없으면 localhost에만 노출되도록 생성합니다. 한국어 호출어 모델을 준비한 다음 환경 검사 2개를 실행합니다. `SETUP OK`가 나오면 설치 과정이 완료된 것입니다.

Docker 오류가 나면 먼저 `docker info`를 확인하세요. 일반적인 Ubuntu 시스템 Docker의 경우:

```bash
sudo systemctl start docker
# Docker 사용 권한을 부여할 필요가 있을 때만 (신뢰할 사용자에 한함):
sudo usermod -aG docker "$USER"
```

Docker 그룹은 관리자에 준하는 권한을 갖습니다. 그룹 변경 후 로그아웃했다가 로그인하고 `docker info`가 성공하는지 확인한 뒤 `bash ~/gateball/setup_team.sh`를 다시 실행합니다. 기존 Docker 설치 방식이나 원격 컨텍스트가 다른 경우에는 관리자에게 확인하세요. 기존 컨테이너와 볼륨은 자동 삭제/재설정하지 않습니다. 포트 27017 충돌이나 외부에 노출된 DB 바인딩은 확인 후 처리해야 합니다.

## 3. 공유 API 키 (포함됨)

이 배포본은 요청에 따라 기존 Agent의 `.env`에서 OpenAI API 키 항목만 가져와 프로젝트 루트 `.env`에 포함했습니다. 별도 입력이 필요하지 않으며, 실행기는 환경변수에 이미 설정된 키가 있으면 그 키를 우선하고 없으면 프로젝트 `.env`를 읽습니다. 설치 시 파일 권한을 600으로 설정합니다. 키의 유효성/잔액은 확인하지 않았으며 실제 사용 시 API 비용이 발생할 수 있습니다.

**ZIP 전체에 API 키가 평문으로 포함되어 있으므로 허가받은 팀원에게만 비공개로 전달하세요. 공개 GitHub, Slack 공개 채널, 공유 링크에는 올리지 마세요.** 팀원에게 접근을 허용하면 키에 허용된 API 사용 권한과 비용을 공유하는 셈입니다. 가능하면 프로젝트 전용 제한 키를 사용하고 프로젝트 종료 후 회전/폐기하세요. `.env.example`은 나중에 키 교체 시 사용하는 빈 양식입니다. 키는 화면에 출력하거나 로그에 기록하지 않습니다.

## 4. 라이브러리 및 모델
- `requirements-agent.txt`: OpenAI SDK, MongoDB, Edge TTS, dotenv, NumPy, PyYAML.
- `requirements-gui.txt`: PyQt5, PyVista/PyVistaQt/VTK(의존성), OpenCV, SciPy, Trimesh, 오디오 및 한국어 호출어 관련 라이브러리.
- `requirements-gesture.txt`: 선택적인 MediaPipe 손 제스처 인식. 필요하면 설치 시 `--gesture`를 추가합니다. 예: `bash ~/gateball/setup_team.sh --gesture`. 버전 충돌은 설치기가 pip 검사로 확인하며, 카메라 및 제스처 자체 동작은 현장에서 확인해야 합니다.
- `install_system.sh`: apt 시스템/ROS2 의존성. `setup_team.sh`가 호출합니다.
- 호출어 모델 다운로드 실패 시 수동 마이크를 사용할 수 있습니다. 나중에 아래 명령으로 준비할 수 있습니다. 설치 때 모델 다운로드를 건너뛰려면 `--no-model`을 추가합니다.

```bash
~/gateball/.venvs/gateball_gui/bin/python ~/gateball/cobot2_ws/src/gateball_gui/gateball_gui/korean_wake.py --prepare-only
```

## 5. 실행 전 검사

```bash
bash ~/gateball/run_game.sh --pc-check
bash ~/gateball/run_game.sh --check
```

필수 조건이 모두 맞으면 CHECK OK. 검사만 실행하며 실제 장비나 API를 시작하지 않음. DB 컨테이너가 정지 중이면 실행 시 시작.

## 6. 실행 (한 번에 한 모드)

```bash
bash ~/gateball/run_game.sh --pc
```

로비에서 AI SOLO → 맵 선택 → 사용자 경기 시작. 가상 캐릭터 타격, 실제 Agent 채팅, 음성, 디버깅. DB는 gateball_pc_test.

```bash
bash ~/gateball/run_game.sh --camera
```

원래 로비 → 게임 모드 선택 → 기존 카메라 맵 인식 → 사용자 시작. 미리보기 전용, 실제 로봇 자동 구동하지 않음. DB는 gateball_self_test.

```bash
bash ~/gateball/run_game.sh --pc-offline
```

로컬 가상 게임, API 없이 동작. 종료 Ctrl+C. DB 컨테이너는 유지.

## 7. 오프라인 회귀 테스트

```bash
cd ~/gateball/self_virtual_game
~/gateball/.venvs/gateball_gui/bin/python test_offline.py
~/gateball/.venvs/gateball_gui/bin/python test_hud.py
cd ~/gateball/self_pc_agent
~/gateball/.venvs/gateball_agent/bin/python test_offline.py
```

배포 소스 재구성 기준 16+19+10=45개 통과, 기본 맵 6타 5점. 두 실행기 소스/ROS 엔드포인트 검사 통과. 이번 배포 작업 환경에서는 ROS2 빌드, Ubuntu 신규 설치, 의존성 다운로드/해결, 실제 Qt 렌더링, GPT 호출, 카메라, 마이크, 물리 로봇 통합 실행을 검증하지 못함. 지원 범위 내에서도 PC별 그래픽/카메라 장치 및 네트워크 설정 확인이 필요함. 이 배포본은 현재 사용자 PC 전체를 직접 복제한 것이 아니라 초기 ZIP과 제공된 패치의 재구성본이며 이후 사용자/팀원의 별도 변경은 미포함.
