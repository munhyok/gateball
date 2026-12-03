#!/usr/bin/env bash
set -eo pipefail
umask 077
ROOT="$(cd "$(dirname "$0")" && pwd -P)"
SYSTEM=0; GESTURE=0; MODEL=1
for arg in "$@"; do
    case "$arg" in
      --system) SYSTEM=1;;
      --gesture) GESTURE=1;;
      --no-model) MODEL=0;;
      *) echo 'Usage: setup_team.sh [--system] [--gesture] [--no-model]'; exit 2;;
    esac
done
[[ "$EUID" != 0 ]] || { echo 'Run as your normal user, not sudo.'; exit 1; }
[[ "$ROOT" == "$HOME/gateball" ]] || { echo 'Move extracted gateball folder to ~/gateball first; do not merge projects.'; exit 1; }
source /etc/os-release
[[ "$ID" == ubuntu && "$VERSION_ID" == 24.04 && "$(uname -m)" == x86_64 ]] || { echo 'Supported target: Ubuntu 24.04 LTS desktop (x86_64). Other versions/architectures are not verified.'; exit 1; }
if [[ -n "${ROS_DOMAIN_ID:-}" && "$ROS_DOMAIN_ID" != 60 ]]; then echo 'ROS_DOMAIN_ID must be 60; use a clean terminal.'; exit 1; fi
export ROS_DOMAIN_ID=60
chmod 600 "$ROOT/.env" 2>/dev/null || true
if (( SYSTEM )); then bash "$ROOT/install_system.sh"; fi
[[ -f /opt/ros/jazzy/setup.bash ]] || { echo 'ROS Jazzy missing. Run setup_team.sh --system.'; exit 1; }
for cmd in /usr/bin/python3 /usr/bin/colcon; do [[ -x "$cmd" ]] || { echo "Missing $cmd. Use --system."; exit 1; }; done
command -v docker >/dev/null || { echo 'Docker missing. Use --system.'; exit 1; }
/usr/bin/python3 -c 'import sys; assert sys.version_info[:2]==(3,12), "Python 3.12 required"'
# Fail early before expensive installs when Docker is unavailable.
if ! docker info >/dev/null 2>&1; then
    echo 'Docker not accessible. See README_TEAM.md (service and group permissions); rerun setup afterwards.'; exit 1
fi
# Build with the system ROS Python, not a previously activated venv/overlay.
unset PYTHONPATH AMENT_PREFIX_PATH COLCON_PREFIX_PATH CMAKE_PREFIX_PATH ROS_DISTRO ROS_VERSION ROS_PYTHON_VERSION VIRTUAL_ENV
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
source /opt/ros/jazzy/setup.bash
mkdir -p "$ROOT/.venvs"
for kind in agent gui; do
    V="$ROOT/.venvs/gateball_$kind"
    if [[ ! -x "$V/bin/python" ]]; then /usr/bin/python3 -m venv --system-site-packages "$V"; fi
    "$V/bin/python" -c 'import sys; assert sys.version_info[:2]==(3,12), "Python 3.12 venv required"'
    "$V/bin/python" -m pip install -r "$ROOT/requirements-$kind.txt"
    "$V/bin/python" -m pip check
 done
if (( GESTURE )); then
    "$ROOT/.venvs/gateball_gui/bin/python" -m pip install -r "$ROOT/requirements-gui.txt" -r "$ROOT/requirements-gesture.txt"
    "$ROOT/.venvs/gateball_gui/bin/python" -m pip check
fi
cd "$ROOT/cobot2_ws"
/usr/bin/colcon --log-base log_self build --build-base build_self --install-base install_self --symlink-install --packages-select gateball_msgs gateball_core gateball_agent gateball_gui
source install_self/local_setup.bash
# Do not delete/reconfigure an existing container or volume.
if ! docker inspect gateball-mongodb >/dev/null 2>&1; then
    docker run -d --name gateball-mongodb --restart unless-stopped -p 127.0.0.1:27017:27017 -v gateball_mongo_data:/data/db mongo:7
fi
if (( MODEL )); then
    if ! "$ROOT/.venvs/gateball_gui/bin/python" "$ROOT/cobot2_ws/src/gateball_gui/gateball_gui/korean_wake.py" --prepare-only; then
        echo 'WARNING: Wake model not ready. Manual microphone is still available; see README.'
    fi
fi
# No API call or hardware startup: source/installed module and DB checks only.
bash "$ROOT/run_game.sh" --pc-check
bash "$ROOT/run_game.sh" --check
echo 'SETUP OK — start the desired mode with run_game.sh. No robot was started.'
