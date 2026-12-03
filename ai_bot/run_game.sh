#!/usr/bin/env bash
set -euo pipefail
if [[ -n "${ROS_DOMAIN_ID:-}" && "$ROS_DOMAIN_ID" != 60 ]]; then echo 'ROS_DOMAIN_ID must be 60' >&2; exit 1; fi
case "${1:-}" in
  ''|--camera) exec bash "$HOME/gateball/self_preview_runner/run.sh" --run ;;
  --pc) exec bash "$HOME/gateball/self_pc_agent/run.sh" --run ;;
  --pc-check) exec bash "$HOME/gateball/self_pc_agent/run.sh" --check ;;
  --pc-offline) exec bash "$HOME/gateball/self_virtual_game/run.sh" ;;
  --check) exec bash "$HOME/gateball/self_preview_runner/run.sh" --check ;;
  *) echo 'Usage: run_game.sh [--camera|--pc|--pc-check|--pc-offline|--check]'; exit 2 ;;
esac
