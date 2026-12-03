#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PY="$HOME/gateball/.venvs/gateball_gui/bin/python"
if [[ ! -x "$PY" ]]; then echo "Missing GUI venv: $PY" >&2; exit 1; fi
export ROS_DOMAIN_ID=60
export PYTHONDONTWRITEBYTECODE=1
if [[ "${1:-}" == --check ]]; then
    "$PY" install.py --check
    "$PY" test_offline.py
    "$PY" test_hud.py
    QT_QPA_PLATFORM=offscreen "$PY" test_ui.py
    "$PY" -c 'import PyQt5.QtWidgets, pyvista, pyvistaqt, cv2, numpy, trimesh; print("GUI imports OK")'
    exit
fi
if [[ $# != 0 ]]; then echo 'Usage: run.sh [--check]' >&2; exit 2; fi
"$PY" install.py --check
mkdir -p "$HOME/gateball/self_virtual_logs"
LOG="$HOME/gateball/self_virtual_logs/$(date +%Y%m%d_%H%M%S).log"
export QT_QPA_PLATFORM=xcb
"$PY" -u virtual_game.py 2>&1 | tee "$LOG"
