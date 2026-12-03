#!/usr/bin/env bash
set -eo pipefail
source /etc/os-release
[[ "$ID" == ubuntu && "$VERSION_ID" == 24.04 && "$(uname -m)" == x86_64 ]] || { echo 'Ubuntu 24.04 x86_64 required.'; exit 1; }
[[ "$EUID" != 0 ]] || { echo 'Run as normal user; this script uses sudo for apt.'; exit 1; }
# ROS repository configuration follows Jazzy Ubuntu deb installation guidance.
sudo apt update
sudo apt install -y software-properties-common curl ca-certificates
sudo add-apt-repository -y universe
sudo apt update
if ! apt-cache show ros-jazzy-ros-base >/dev/null 2>&1; then
    VERSION="$(curl -fsSL https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest | /usr/bin/python3 -c 'import json,sys; print(json.load(sys.stdin)["tag_name"])')"
    [[ "$VERSION" =~ ^[0-9][0-9A-Za-z._-]*$ ]] || { echo 'Invalid ROS apt source release'; exit 1; }
    TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
    curl -fsSL -o "$TMP/ros2-apt-source.deb" "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${VERSION}/ros2-apt-source_${VERSION}.noble_all.deb"
    sudo apt install -y "$TMP/ros2-apt-source.deb"
    sudo apt update
fi
sudo apt install -y ros-jazzy-ros-base ros-dev-tools \
    ros-jazzy-rosidl-default-generators ros-jazzy-geometry-msgs ros-jazzy-sensor-msgs \
    ros-jazzy-cv-bridge ros-jazzy-action-msgs ros-jazzy-ament-cmake \
    python3-venv python3-dev python3-colcon-common-extensions build-essential \
    libportaudio2 portaudio19-dev ffmpeg libgl1 libegl1 libglx0 libglu1-mesa libgl1-mesa-dri \
    libxkbcommon-x11-0 libxcb-cursor0 libxcb-xinerama0 libxcb-icccm4 libxcb-image0 \
    libxcb-keysyms1 libxcb-render-util0 libxcb-xkb1 libx11-xcb1 libsm6 libice6 \
    fonts-noto-cjk unzip
if ! command -v docker >/dev/null 2>&1; then sudo apt install -y docker.io; fi
# Existing Docker contexts and user permissions are not changed automatically.
echo 'System packages ready. If docker info fails, see README_TEAM.md.'
