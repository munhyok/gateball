#!/usr/bin/env bash
set -e
if [[ "$#" != 1 || ( "$1" != --check && "$1" != --run ) ]]; then
    echo 'Usage: bash run.sh --check | --run'; exit 2
fi
if [[ -n "${ROS_DOMAIN_ID:-}" && "$ROS_DOMAIN_ID" != 60 ]]; then
    echo 'Current domain is not 60. Stop and check your terminal configuration.'; exit 1
fi
export ROS_DOMAIN_ID=60
source /opt/ros/jazzy/setup.bash
source "$HOME/gateball/cobot2_ws/install_self/local_setup.bash"
# Keep all DDS settings unchanged; do not source the stale install directory.
exec "$HOME/gateball/.venvs/gateball_agent/bin/python" "$(dirname "$(realpath "$0")")/runner.py" "$1"
