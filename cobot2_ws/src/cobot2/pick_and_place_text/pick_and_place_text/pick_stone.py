#!/usr/bin/env python3
"""
realsense.py(ROS 2 ImgNode 바둑알 인식) + robot_move.py(Doosan 로봇 & OnRobot 그리퍼 제어) 결합 스크립트.

ROS 2 카메라 토픽 화면에서 인식된 바둑알을 마우스 왼쪽 버튼으로 클릭하면,
해당 바둑알의 3D 카메라 좌표(mm)를 로봇 베이스 좌표계로 변환하여 집어 올립니다.
"""

import argparse
import math
import os
import queue
import sys
import threading
import time

import cv2
import numpy as np
import rclpy

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

try:
    from pick_and_place_text.realsense import ImgNode
except ImportError:
    from realsense import ImgNode


# ==============================================================================
# 로봇 / 그리퍼 / 바둑알 검출 설정
# ==============================================================================
ROBOT_ID = "dsr01"
ROBOT_MODEL = "m0609"
VELOCITY = 60
ACC = 60
JREADY = [0, 0, 90, 0, 90, 0]
BUCKET_POS = [445.5, -242.6, 174.4, 156.4, 180.0, -112.5]

DEPTH_OFFSET = -35.0       # mm (example/robot_move.py 기준)
APPROACH_Z_OFFSET = 50.0   # mm (바둑알 위에서 수직 하강하기 위한 접근 높이)
LIFT_Z_OFFSET = 20.0       # mm (집은 뒤 들어올리는 높이)

GRIPPER_NAME = "rg2"
TOOLCHANGER_IP = "192.168.1.1"
TOOLCHANGER_PORT = "502"

# 바둑알 인식 및 뎁스 필터 파라미터 (depthtest.py 기준)
MIN_DEPTH_M = 0.20
MAX_DEPTH_M = 0.50
CLICK_MARGIN_PX = 6


def find_calibration_file(explicit_path=None):
    """T_gripper2camera.npy 파일 경로를 탐색합니다."""
    candidates = []
    if explicit_path:
        candidates.append(explicit_path)

    candidates.extend([
        os.path.join(SCRIPT_DIR, "T_gripper2camera.npy"),
        os.path.join(SCRIPT_DIR, "example", "T_gripper2camera.npy"),
        os.path.join(SCRIPT_DIR, "resource", "T_gripper2camera.npy"),
    ])

    try:
        from ament_index_python.packages import get_package_share_directory
        pkg_path = get_package_share_directory("pick_and_place_text")
        candidates.append(os.path.join(pkg_path, "resource", "T_gripper2camera.npy"))
    except Exception:
        pass

    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def get_stone_distance_m(depth_frame, cx, cy, win=2):
    """중심점 뎁스(m)를 읽고, 0이면 주변 패치 중앙값으로 보완합니다."""
    dh, dw = depth_frame.shape[:2]
    if not (0 <= cx < dw and 0 <= cy < dh):
        return 0.0

    is_float = np.issubdtype(depth_frame.dtype, np.floating)
    val = float(depth_frame[cy, cx])
    if math.isfinite(val) and val > 0.0:
        return val if is_float else val / 1000.0

    x0, x1 = max(0, cx - win), min(dw, cx + win + 1)
    y0, y1 = max(0, cy - win), min(dh, cy + win + 1)
    patch = depth_frame[y0:y1, x0:x1]
    if is_float:
        valid = patch[np.isfinite(patch) & (patch > 0.0)]
        return float(np.median(valid)) if valid.size > 0 else 0.0

    valid = patch[patch > 0]
    if valid.size == 0:
        return 0.0
    return float(np.median(valid)) / 1000.0


def pixel_to_camera_coords_mm(intrinsics, cx, cy, dist_m):
    """픽셀 좌표와 깊이(m)를 카메라 좌표계 3D 좌표(mm)로 변환합니다."""
    z_mm = dist_m * 1000.0
    x_mm = (cx - intrinsics["ppx"]) * z_mm / intrinsics["fx"]
    y_mm = (cy - intrinsics["ppy"]) * z_mm / intrinsics["fy"]
    return np.array([x_mm, y_mm, z_mm], dtype=np.float64)


def detect_stones(color_img, depth_frame, intrinsics):
    """ROS 2 ImgNode 컬러/뎁스 프레임으로 바둑알을 검출하고 3D 좌표(mm)를 계산합니다."""
    gray = cv2.cvtColor(color_img, cv2.COLOR_BGR2GRAY)
    blurred = cv2.medianBlur(gray, 7)

    circles = cv2.HoughCircles(
        blurred,
        cv2.HOUGH_GRADIENT,
        dp=1.2,
        minDist=26,
        param1=50,
        param2=32,
        minRadius=12,
        maxRadius=28,
    )

    detected_stones = []
    if circles is None:
        return detected_stones

    h, w = gray.shape[:2]
    circles_rounded = np.around(circles[0]).astype(int)

    for (cx, cy, r) in circles_rounded:
        cx, cy, r = int(cx), int(cy), int(r)
        if not (0 <= cx < w and 0 <= cy < h):
            continue

        dist_m = get_stone_distance_m(depth_frame, cx, cy)
        if not (MIN_DEPTH_M < dist_m < MAX_DEPTH_M):
            continue

        stone_color = "WHITE" if int(gray[cy, cx]) > 100 else "BLACK"

        detected_stones.append({
            "pixel": (cx, cy),
            "radius": r,
            "color": stone_color,
            "dist_m": dist_m,
            "xyz_mm": pixel_to_camera_coords_mm(intrinsics, cx, cy, dist_m),
        })

    return detected_stones


def find_clicked_stone(stones, click_x, click_y, margin_px=CLICK_MARGIN_PX):
    """클릭한 픽셀 좌표에 해당하는 바둑알을 반환합니다."""
    best_stone = None
    best_dist = float("inf")
    for stone in stones:
        cx, cy = stone["pixel"]
        r = stone["radius"]
        d = math.hypot(click_x - cx, click_y - cy)
        if d <= (r + margin_px) and d < best_dist:
            best_dist = d
            best_stone = stone
    return best_stone


# ==============================================================================
# 로봇 제어 (example/robot_move.py 로직)
# ==============================================================================
class StonePickRobot:
    """Doosan 로봇 + OnRobot 그리퍼를 이용한 바둑알 피킹 제어기."""

    def __init__(self, calib_path, place_bucket=False, dry_run=False):
        self.place_bucket = place_bucket
        self.dry_run = dry_run
        self.gripper2cam = np.load(calib_path) if calib_path else np.eye(4)

        if self.dry_run:
            print("[DRY-RUN] 로봇/그리퍼 연결 없이 RealSense 토픽 인식 및 클릭 좌표만 확인합니다.")
            self.dsr_node = None
            self.gripper = None
            return

        from scipy.spatial.transform import Rotation
        import DR_init

        self._Rotation = Rotation

        if not rclpy.ok():
            rclpy.init()

        DR_init.__dsr__id = ROBOT_ID
        DR_init.__dsr__model = ROBOT_MODEL
        self.dsr_node = rclpy.create_node("stone_pick_move", namespace=ROBOT_ID)
        DR_init.__dsr__node = self.dsr_node

        from DSR_ROBOT2 import movej, movel, get_current_posx, mwait, trans
        self.movej = movej
        self.movel = movel
        self.get_current_posx = get_current_posx
        self.mwait = mwait
        self.trans = trans

        try:
            from pick_and_place_text.onrobot import RG
        except ImportError:
            from onrobot import RG
            
        self.gripper = RG(GRIPPER_NAME, TOOLCHANGER_IP, TOOLCHANGER_PORT)

    def get_robot_pose_matrix(self, x, y, z, rx, ry, rz):
        if self.dry_run:
            return np.eye(4)
        R = self._Rotation.from_euler("ZYZ", [rx, ry, rz], degrees=True).as_matrix()
        T = np.eye(4)
        T[:3, :3] = R
        T[:3, 3] = [x, y, z]
        return T

    def transform_to_base(self, camera_coords_mm, robot_pos):
        coord = np.append(np.asarray(camera_coords_mm, dtype=np.float64), 1.0)
        base2gripper = self.get_robot_pose_matrix(*robot_pos)
        base2cam = base2gripper @ self.gripper2cam
        td_coord = base2cam @ coord
        return td_coord[:3]

    def init_robot(self):
        if self.dry_run:
            return
        self.movej(JREADY, vel=VELOCITY, acc=ACC)
        self.gripper.open_gripper()
        self.mwait()

    def pick_stone(self, stone):
        xyz_mm = stone["xyz_mm"]
        if self.dry_run:
            print(
                f"[DRY-RUN] 선택된 {stone['color']} 바둑알 "
                f"pixel={stone['pixel']}, cam_xyz_mm={np.round(xyz_mm, 1).tolist()}"
            )
            time.sleep(0.3)
            return

        robot_posx = list(self.get_current_posx()[0])
        td_coord = self.transform_to_base(xyz_mm, robot_posx)

        if td_coord[2] and np.sum(td_coord) != 0:
            td_coord[2] += DEPTH_OFFSET
            td_coord[2] = max(td_coord[2], 2.0)

        target_pos = list(td_coord[:3]) + list(robot_posx[3:])
        target_pos[3] += 10

        print(f"[ROBOT] {stone['color']} 바둑알 피킹 이동: {np.round(target_pos, 2).tolist()}")

        approach_pos = self.trans(target_pos, [0, 0, APPROACH_Z_OFFSET, 0, 0, 0]).tolist()
        self.movel(approach_pos, vel=VELOCITY, acc=ACC)
        self.mwait()

        self.movel(target_pos, vel=VELOCITY, acc=ACC)
        self.mwait()

        self.gripper.close_gripper()
        time.sleep(1.5)

        target_pos_up = self.trans(target_pos, [0, 0, LIFT_Z_OFFSET, 0, 0, 0]).tolist()
        self.movel(target_pos_up, vel=VELOCITY, acc=ACC)
        self.mwait()

        if self.place_bucket:
            bucket_above = self.trans(BUCKET_POS, [0, 0, APPROACH_Z_OFFSET, 0, 0, 0]).tolist()
            self.movel(bucket_above, vel=VELOCITY, acc=ACC)
            self.mwait()
            self.movel(BUCKET_POS, vel=VELOCITY, acc=ACC)
            self.mwait()

        self.gripper.open_gripper()
        while self.gripper.get_status()[0]:
            time.sleep(0.5)

        if self.place_bucket:
            bucket_above = self.trans(BUCKET_POS, [0, 0, APPROACH_Z_OFFSET, 0, 0, 0]).tolist()
            self.movel(bucket_above, vel=VELOCITY, acc=ACC)
            self.mwait()

        self.init_robot()


def draw_overlay(color_img, stones, state):
    """검출된 바둑알과 현재 로봇/선택 상태를 화면에 표시합니다."""
    vis = color_img.copy()
    selected_px = state["active_pixel"]

    for stone in stones:
        cx, cy = stone["pixel"]
        r = stone["radius"]
        dist_m = stone["dist_m"]

        is_active = selected_px is not None and math.hypot(cx - selected_px[0], cy - selected_px[1]) <= r
        if is_active:
            circle_color = (255, 0, 255)
            thickness = 3
        else:
            circle_color = (0, 255, 0) if stone["color"] == "WHITE" else (0, 165, 255)
            thickness = 2

        cv2.circle(vis, (cx, cy), r, circle_color, thickness)
        cv2.circle(vis, (cx, cy), 2, (0, 0, 255), -1)
        cv2.putText(
            vis,
            f"{dist_m * 1000:.0f}mm",
            (max(0, cx - 15), max(12, cy - r - 4)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.4,
            (255, 255, 255),
            1,
        )

    cv2.putText(
        vis,
        f"Stones Detected: {len(stones)}",
        (20, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (0, 255, 255),
        2,
    )

    status_color = (0, 0, 255) if state["is_busy"] else (0, 255, 0)
    cv2.putText(
        vis,
        state["status_text"],
        (20, 60),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        status_color,
        2,
    )
    return vis


def parse_args():
    parser = argparse.ArgumentParser(
        description="RealSense 바둑알 검출 + 클릭 시 Doosan 로봇 피킹"
    )
    parser.add_argument(
        "--calib",
        default=None,
        help="T_gripper2camera.npy 경로 (생략 시 자동 탐색)",
    )
    parser.add_argument(
        "--place-bucket",
        action="store_true",
        help="바둑알을 집은 뒤 BUCKET_POS로 이동하여 내려놓기",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="로봇을 움직이지 않고 RealSense 클릭/좌표만 테스트",
    )
    args, _ = parser.parse_known_args()
    return args


def main():
    args = parse_args()

    calib_path = find_calibration_file(args.calib)
    if calib_path is None:
        if not args.dry_run:
            print(
                "[ERROR] T_gripper2camera.npy 캘리브레이션 파일을 찾을 수 없습니다.\n"
                "        --calib /path/to/T_gripper2camera.npy 옵션을 주거나,\n"
                "        현재 폴더(/home/ubuntu/Desktop/test3) 또는 pick_and_place_text 패키지에 배치하세요."
            )
            sys.exit(1)
        print("[WARN] T_gripper2camera.npy를 찾지 못해 dry-run에서는 단위행렬을 사용합니다.")
    else:
        print(f"[INFO] 캘리브레이션 파일 로드: {calib_path}")

    if not rclpy.ok():
        rclpy.init()

    robot = StonePickRobot(
        calib_path=calib_path,
        place_bucket=args.place_bucket,
        dry_run=args.dry_run,
    )
    print("[INFO] 로봇 초기 자세(JReady)로 이동 중...")
    robot.init_robot()

    # realsense.py의 ImgNode를 통해 ROS 2 카메라 토픽 구독
    img_node = ImgNode()
    print("[INFO] ROS 2 카메라 토픽(color/depth/camera_info) 대기 중...")
    last_log_time = time.time()
    while rclpy.ok():
        img_node.spin_once(timeout_sec=0.1)
        if (
            img_node.get_color_frame() is not None
            and img_node.get_depth_frame() is not None
            and img_node.get_camera_intrinsic() is not None
        ):
            break
        if time.time() - last_log_time >= 3.0:
            print("[INFO] 카메라 토픽 대기 중 (/camera/color/image_raw, /camera/aligned_depth_to_color/image_raw, /camera/color/camera_info)...")
            last_log_time = time.time()

    state_lock = threading.Lock()
    state = {
        "stones": [],
        "is_busy": False,
        "active_pixel": None,
        "status_text": "READY - Click a stone ('q': quit)",
    }
    pick_queue = queue.Queue(maxsize=1)
    stop_event = threading.Event()

    def robot_worker():
        while not stop_event.is_set():
            try:
                stone = pick_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            if stone is None:
                pick_queue.task_done()
                break

            try:
                robot.pick_stone(stone)
            except Exception as exc:
                print(f"[ERROR] 로봇 피킹 중 오류 발생: {exc}")
            finally:
                with state_lock:
                    state["is_busy"] = False
                    state["active_pixel"] = None
                    state["status_text"] = "READY - Click a stone ('q': quit)"
                pick_queue.task_done()

    worker = threading.Thread(target=robot_worker, daemon=True)
    worker.start()

    window_name = "Go Stone Picker"
    cv2.namedWindow(window_name)

    def on_mouse(event, x, y, flags, param):
        if event != cv2.EVENT_LBUTTONDOWN:
            return

        with state_lock:
            if state["is_busy"]:
                print("[INFO] 로봇이 이동 중입니다. 완료 후 다시 클릭하세요.")
                return
            current_stones = list(state["stones"])

        clicked_stone = find_clicked_stone(current_stones, x, y)
        if clicked_stone is None:
            print(f"[INFO] 클릭 위치 ({x}, {y}) 근처에 인식된 바둑알이 없습니다.")
            return

        with state_lock:
            state["is_busy"] = True
            state["active_pixel"] = clicked_stone["pixel"]
            state["status_text"] = f"PICKING {clicked_stone['color']} @ {clicked_stone['pixel']}"

        print(
            f"[CLICK] {clicked_stone['color']} 바둑알 선택: "
            f"pixel={clicked_stone['pixel']}, xyz_mm={np.round(clicked_stone['xyz_mm'], 1).tolist()}"
        )
        pick_queue.put(clicked_stone)

    cv2.setMouseCallback(window_name, on_mouse)
    print("[INFO] RealSense 바둑알 클릭 피킹 시작 (바둑알을 클릭하세요, 'q' 또는 ESC로 종료)")

    try:
        while rclpy.ok():
            img_node.spin_once(timeout_sec=0.03)
            color_img = img_node.get_color_frame()
            depth_frame = img_node.get_depth_frame()
            intrinsics = img_node.get_camera_intrinsic()
            if color_img is None or depth_frame is None or intrinsics is None:
                continue

            stones = detect_stones(color_img, depth_frame, intrinsics)

            with state_lock:
                state["stones"] = stones
                snapshot = dict(state)

            vis = draw_overlay(color_img, stones, snapshot)
            cv2.imshow(window_name, vis)

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q") or key == 27:
                break
    finally:
        stop_event.set()
        try:
            pick_queue.put_nowait(None)
        except queue.Full:
            pass
        worker.join(timeout=2.0)
        cv2.destroyAllWindows()
        img_node.destroy_node()
        if getattr(robot, "dsr_node", None) is not None:
            robot.dsr_node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
