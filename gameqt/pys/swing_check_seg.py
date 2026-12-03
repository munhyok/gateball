#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
swing_check_seg.py  -  세그멘테이션 결과로 "이 방향으로 칠 수 있나?" 판단하기

[담당 범위]
  나무(tree), 암초(rock) = YOLO 세그 장애물만 처리
  게이트, 공, 막대 등 나머지는 OpenCV 담당 팀원이 처리 (이 코드에서는 안 다룸)

[하는 일]
  1. 맵 위 고정 카메라 사진에서 YOLO 세그 모델(best_seg.pt)로 장애물 모양을 찾는다
  2. 맵 네 모서리를 이용해 사진을 "위에서 본 맵 그림"으로 편다  (1픽셀 = 1mm)
  3. 그 그림에 장애물 마스크(장애물 자리만 흰색인 흑백 그림)를 만든다
  4. 채가 지나갈 띠를 같은 크기 그림에 그리고, 장애물 마스크와 겹치는지 본다
  5. 겹치면 "칠 수 없음", 0~360도를 1도씩 검사해서 "칠 수 있는 방향"도 구한다

[좌표 규칙]  game.py 와 같음
  맵 450 x 450 mm, 맵 정중앙 = (0, 0), x 오른쪽 +, y 위쪽 +
  각도 0도 = 오른쪽(+x), 반시계 방향이 +

[실행 방법]
  python3 swing_check_seg.py --demo                 <- 모델/카메라 없이 가짜 장애물로 연습
  python3 swing_check_seg.py --image 사진.jpg        <- 사진 한 장으로 테스트 (best_seg.pt 필요)
  python3 swing_check_seg.py --cam 0                 <- 맵 위 고정 카메라로 실시간

  처음 실행할 때 맵 모서리 4개를 클릭하라고 나옴 (좌상 -> 우상 -> 우하 -> 좌하 순서)
  한 번 클릭하면 map_corners.npy 로 저장돼서 다음부터는 안 물어봄

[조작]
  마우스 왼쪽 클릭 : 공 위치 정하기 (오른쪽 "위에서 본 맵" 화면에서)
  A / D           : 조준 왼쪽 / 오른쪽 5도
  Q               : 끄기
"""

import os
import sys
import math
import numpy as np
import cv2


# ==============================================================================
# [설정]  숫자를 바꿀 땐 여기만 고치면 됨
# ==============================================================================
# 치는 방식: 그리퍼가 공 바로 위로 와서 내려옴 -> 뒤로 3cm 뺐다가 -> 거기서 앞으로 4cm
#   => 채는 [공 뒤 30mm ~ 공 앞 10mm] 를 지나감
SWING_BACK_MM = 30       # 공 뒤로 채를 빼는 거리
SWING_FOLLOW_MM = 10     # 공보다 앞으로 나가는 거리 (= 앞으로 40 - 뒤로 30)
CLUB_WIDTH_MM = 5        # 채 두께 (위에서 보면 거의 점인 얇은 막대)
SAFETY_MM = 5            # 안전 여유: 장애물 모양을 이만큼 바깥으로 부풀림

MAP_MM = 450             # 맵 한 변 길이 (mm). 위에서 본 맵 그림도 450 x 450 픽셀

# Integrated default; no hard-coded user home directory.
MODEL_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "models", "best_seg.pt"))
CONF = 0.5               # YOLO 결과 중 이 점수(0~1) 이상만 장애물로 인정
CORNERS_FILE = "map_corners.npy"   # 맵 모서리 4점 저장 파일

NAMES_KO = {"tree": "나무", "rock": "암초"}   # 화면/문구에 쓸 한글 이름
OBSTACLE_CLASSES = ["tree", "rock"]          # 장애물로 볼 클래스


# ==============================================================================
# 1. 좌표 바꾸기: 맵 mm  <->  위에서 본 맵 그림의 픽셀
#    그림은 왼쪽 위가 (0,0) 이고 아래로 갈수록 y 가 커짐
#    맵 mm 는 가운데가 (0,0) 이고 위로 갈수록 y 가 커짐  -> 그래서 y 에 - 를 붙임
# ==============================================================================
def mm_to_px(x_mm, y_mm):
    """맵 mm -> 그림 픽셀 (1mm = 1픽셀)"""
    return (int(round(MAP_MM / 2 + x_mm)), int(round(MAP_MM / 2 - y_mm)))


def px_to_mm(u, v):
    """그림 픽셀 -> 맵 mm"""
    return (u - MAP_MM / 2, MAP_MM / 2 - v)


# ==============================================================================
# 2. 카메라 사진 -> 위에서 본 맵 그림  (호모그래피)
#    맵 네 모서리가 사진에서 어디 있는지(픽셀)만 알면,
#    비스듬히 찍힌 사진을 정사각형 맵 그림으로 펼 수 있음
# ==============================================================================
def make_homography(corners_px):
    """
    corners_px : 사진 속 맵 모서리 4점 [좌상, 우상, 우하, 좌하]  (픽셀)
    반환       : 사진 -> 위에서 본 맵 그림 으로 바꾸는 3x3 행렬
    """
    src = np.array(corners_px, dtype=np.float32)
    dst = np.array([[0, 0], [MAP_MM, 0], [MAP_MM, MAP_MM], [0, MAP_MM]], dtype=np.float32)
    return cv2.getPerspectiveTransform(src, dst)


def warp_points(H, pts):
    """사진 픽셀 점들 -> 위에서 본 맵 그림 픽셀 점들 (H 로 변환)"""
    pts = np.asarray(pts, dtype=np.float32).reshape(-1, 1, 2)
    return cv2.perspectiveTransform(pts, H).reshape(-1, 2)


def ask_corners(frame):
    """사진에서 맵 모서리 4점을 마우스로 클릭해서 받기"""
    pts = []
    names = ["왼쪽 위", "오른쪽 위", "오른쪽 아래", "왼쪽 아래"]
    win = "map corners"

    def on_mouse(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and len(pts) < 4:
            pts.append((x, y))
            print(f"  {names[len(pts) - 1]} 모서리: ({x}, {y})")

    cv2.namedWindow(win)
    cv2.setMouseCallback(win, on_mouse)
    print("맵 모서리를 클릭하세요: 왼쪽 위 -> 오른쪽 위 -> 오른쪽 아래 -> 왼쪽 아래")
    while len(pts) < 4:
        show = frame.copy()
        for i, p in enumerate(pts):
            cv2.circle(show, p, 6, (0, 0, 255), -1)
        cv2.putText(show, f"click corner {len(pts) + 1}/4", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        cv2.imshow(win, show)
        if cv2.waitKey(20) & 0xFF == ord("q"):
            sys.exit(0)
    cv2.destroyWindow(win)
    np.save(CORNERS_FILE, np.array(pts))
    print(f"모서리 저장: {CORNERS_FILE}")
    return pts


# ==============================================================================
# 3. 장애물 찾기 (YOLO 세그) -> 위에서 본 맵 그림 위의 다각형(poly) 목록
#    poly = 물체 테두리 점들을 순서대로 적은 표  [[x0,y0], [x1,y1], ...]
# ==============================================================================
class SegDetector:
    def __init__(self, model_path=MODEL_PATH, confidence=CONF, device="cpu", imgsz=640):
        from ultralytics import YOLO          # 필요할 때만 불러옴 (--demo 는 설치 없이 돌게)
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"[에러] 모델 파일이 없어요: {model_path}")
        self.model = YOLO(model_path, task="segment")
        self.confidence = float(confidence)
        self.device = device
        self.imgsz = int(imgsz)
        if getattr(self.model, "task", None) != "segment":
            raise ValueError("best_seg.pt는 segmentation 모델이어야 합니다.")
        names = self.model.names
        available = set(names.values() if isinstance(names, dict) else names)
        if not available.intersection(OBSTACLE_CLASSES):
            raise ValueError(f"tree/rock 클래스가 없는 모델입니다: {names}")
        print(f"모델 불러옴: {model_path}  클래스: {self.model.names}")

    def detect(self, frame, H):
        """
        frame : 카메라 사진 (BGR)
        H     : 사진 -> 맵 그림 변환 행렬
        반환  : [{"name": "tree", "conf": 0.93, "poly": 맵 그림 픽셀 다각형}, ...]
        """
        r = self.model(frame, conf=self.confidence, device=self.device,
                       imgsz=self.imgsz, verbose=False)[0]
        if r.masks is None:                   # 아무것도 못 찾았을 때
            return []
        out = []
        for poly_px, cls, conf in zip(r.masks.xy,                     # 사진 픽셀 기준 테두리 점들
                                      r.boxes.cls.cpu().numpy(),
                                      r.boxes.conf.cpu().numpy()):
            name = self.model.names[int(cls)]
            if name not in OBSTACLE_CLASSES or len(poly_px) < 3:
                continue
            poly_map = warp_points(H, poly_px)                        # 사진 -> 위에서 본 맵 그림
            out.append({"name": name, "conf": float(conf), "poly": poly_map})
        return out


# ==============================================================================
# 4. 장애물 마스크 만들기
#    마스크 = 맵과 같은 크기(450x450) 흑백 그림. 장애물 자리만 흰색(255)
#    클래스별로 따로 만들어 두면 "무엇 때문에" 막혔는지 알 수 있음
# ==============================================================================
def build_masks(obstacles):
    """
    반환: {"tree": 마스크, "rock": 마스크}
          각 마스크는 안전 여유만큼 이미 부풀려져 있음
    """
    # 안전 여유용 동그란 붓: 지름 = 2 x 여유 + 1 픽셀
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * SAFETY_MM + 1,) * 2)
    masks = {}
    for name in OBSTACLE_CLASSES:
        m = np.zeros((MAP_MM, MAP_MM), np.uint8)               # 까만 빈 그림
        for o in obstacles:
            if o["name"] == name:
                cv2.fillPoly(m, [np.round(o["poly"]).astype(np.int32)], 255)   # 장애물 모양을 흰색으로 칠함
        masks[name] = cv2.dilate(m, kernel)                    # 흰 부분을 여유만큼 두껍게
    return masks


# ==============================================================================
# 5. 채가 지나갈 띠 그리기
#    공에서 뒤로 SWING_BACK 간 점(s) 부터 앞으로 SWING_FOLLOW 간 점(e) 까지
#    채 두께만큼 굵은 선을 그림
# ==============================================================================
def swing_strip(ball_mm, deg):
    """
    ball_mm : 공 위치 (맵 mm)
    deg     : 치는 방향 (도)
    반환    : 띠만 흰색인 450x450 흑백 그림
    """
    rad = math.radians(deg)
    dx, dy = math.cos(rad), math.sin(rad)                     # 치는 방향 (길이 1인 화살표)
    s = mm_to_px(ball_mm[0] - dx * SWING_BACK_MM, ball_mm[1] - dy * SWING_BACK_MM)     # 시작점 (뒤)
    e = mm_to_px(ball_mm[0] + dx * SWING_FOLLOW_MM, ball_mm[1] + dy * SWING_FOLLOW_MM)  # 끝점 (앞)
    strip = np.zeros((MAP_MM, MAP_MM), np.uint8)
    cv2.line(strip, s, e, 255, CLUB_WIDTH_MM)                 # 채 두께만큼 굵은 선
    return strip


# ==============================================================================
# 6. 핵심 판단: 이 방향으로 칠 수 있나?
#    띠 그림과 장애물 마스크를 겹쳐서(AND) 둘 다 흰 픽셀이 있으면 막힘
# ==============================================================================
def check_shot(ball_mm, deg, masks):
    """
    반환: {"ok": True/False, "blocked_by": "나무"/"암초"/"", "message": 화면에 띄울 문구}
    """
    strip = swing_strip(ball_mm, deg)
    hits = {}
    for name, m in masks.items():
        n = cv2.countNonZero(cv2.bitwise_and(strip, m))       # 띠와 장애물이 겹친 픽셀 수
        if n > 0:
            hits[name] = n
    if hits:
        name = max(hits, key=hits.get)                        # 가장 많이 겹친 장애물을 이유로
        ko = NAMES_KO.get(name, name)
        return {"ok": False, "blocked_by": ko,
                "message": f"스윙 영역에 {ko}{josa(ko)} 있어 이 방향({deg:.0f}도)으로는 칠 수 없습니다"}
    return {"ok": True, "blocked_by": "",
            "message": f"이 방향({deg:.0f}도)으로 칠 수 있습니다"}


def free_directions(ball_mm, masks, step=1):
    """0~359도를 step 간격으로 검사해서 칠 수 있는 각도 목록 반환"""
    return [d for d in range(0, 360, step) if check_shot(ball_mm, d, masks)["ok"]]


def ranges_text(free, step=1):
    """[29, 30, 31, ..., 96, 180, ...] -> "29~96도, 180~301도" 처럼 묶기"""
    if len(free) == 0:
        return "없음"
    if len(free) * step >= 360:
        return "전부"
    fs = set(free)
    ranges, start = [], None
    for d in range(0, 360 + step, step):
        on = (d in fs) if d < 360 else False
        if on and start is None:
            start = d
        if not on and start is not None:
            ranges.append([start, d - step])
            start = None
    # 355~359도 와 0~10도 처럼 0도를 넘어 이어지는 구간은 하나로 합치기
    if len(ranges) >= 2 and ranges[0][0] == 0 and ranges[-1][1] == 360 - step:
        ranges[0][0] = ranges[-1][0]
        ranges.pop()
    return ", ".join(f"{a}~{b}도" if a != b else f"{a}도" for a, b in ranges)


def josa(word):
    """받침 있으면 '이', 없으면 '가'  (나무가 / 암초가)"""
    c = word[-1]
    if "가" <= c <= "힣":
        return "이" if (ord(c) - 0xAC00) % 28 else "가"
    return "가"


# ==============================================================================
# 7. 화면 그리기
# ==============================================================================
def put_texts(img, items):
    """한글 글씨 쓰기 (OpenCV 는 한글을 못 써서 PIL 사용)"""
    try:
        from PIL import Image, ImageDraw, ImageFont
        font = None
        for p in ["/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
                  "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
                  "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]:
            if os.path.exists(p):
                font = ImageFont.truetype(p, 18)
                break
        if font is None:
            raise ImportError
        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        d = ImageDraw.Draw(pil)
        for t, (x, y), (b, g, r) in items:
            d.text((x, y), t, font=font, fill=(r, g, b), stroke_width=2, stroke_fill=(0, 0, 0))
        return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
    except ImportError:
        for t, (x, y), c in items:
            cv2.putText(img, t.encode("ascii", "replace").decode(), (x, y + 16),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, c, 1)
        return img


def draw_view(top, obstacles, masks, ball_mm, aim):
    """
    top     : 위에서 본 맵 그림 (450x450 컬러). 없으면 초록 바탕
    반환    : 결과를 그린 그림 (확대해서 보기 좋게)
    """
    img = top.copy() if top is not None else np.full((MAP_MM, MAP_MM, 3), (55, 105, 55), np.uint8)
    any_mask = np.zeros((MAP_MM, MAP_MM), np.uint8)
    for m in masks.values():
        any_mask |= m

    texts = []
    if ball_mm is not None:
        # (1) 채가 갈 수 있는 영역(초록) / 막힌 영역(빨강): 모든 방향의 띠를 모아서 칠함
        ok_area = np.zeros_like(any_mask)
        ng_area = np.zeros_like(any_mask)
        free = []
        for d in range(360):
            st = swing_strip(ball_mm, d)
            if cv2.countNonZero(cv2.bitwise_and(st, any_mask)) == 0:
                ok_area |= st
                free.append(d)
            else:
                ng_area |= st
        ng_area[ok_area > 0] = 0
        over = img.copy()
        over[ng_area > 0] = (60, 60, 220)
        over[ok_area > 0] = (80, 220, 80)
        img = cv2.addWeighted(over, 0.6, img, 0.4, 0)

    # (2) 안전 여유(회색 테두리)와 장애물 모양
    over = img.copy()
    over[any_mask > 0] = (200, 200, 200)
    img = cv2.addWeighted(over, 0.35, img, 0.65, 0)
    for o in obstacles:
        col = (40, 170, 40) if o["name"] == "tree" else (150, 110, 90)
        p = np.round(o["poly"]).astype(np.int32)
        cv2.polylines(img, [p], True, col, 2, cv2.LINE_AA)

    if ball_mm is not None:
        # (3) 지금 조준 방향의 띠와 화살표
        res = check_shot(ball_mm, aim, masks)
        st = swing_strip(ball_mm, aim)
        img[st > 0] = (0, 0, 255) if not res["ok"] else (255, 255, 255)
        b = mm_to_px(*ball_mm)
        tip = mm_to_px(ball_mm[0] + 40 * math.cos(math.radians(aim)),
                       ball_mm[1] + 40 * math.sin(math.radians(aim)))
        cv2.arrowedLine(img, b, tip, (255, 255, 255), 1, cv2.LINE_AA, tipLength=0.3)
        cv2.circle(img, b, 3, (255, 255, 255), -1)

    # (4) 2배로 키우고 글씨 쓰기
    big = cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
    canvas = np.full((60 + big.shape[0] + 80, big.shape[1], 3), 30, np.uint8)   # 위 글씨칸 60 + 맵 + 아래 글씨칸 80
    canvas[60:60 + big.shape[0]] = big
    if ball_mm is None:
        texts.append(("오른쪽 맵 화면에서 공 위치를 클릭하세요", (10, 8), (255, 255, 255)))
    else:
        texts.append((res["message"], (10, 8), (80, 230, 80) if res["ok"] else (60, 60, 240)))
        texts.append((f"칠 수 있는 방향: {ranges_text(free)}", (10, 60 + big.shape[0] + 10), (80, 230, 80)))
        texts.append((f"공 위치: ({ball_mm[0]:.0f}, {ball_mm[1]:.0f}) mm   A/D 조준  Q 끄기",
                       (10, 60 + big.shape[0] + 44), (200, 200, 200)))
    return put_texts(canvas, texts)


# ==============================================================================
# 8. 연습용 가짜 장애물 (--demo)
# ==============================================================================
def demo_obstacles():
    rng = np.random.default_rng(7)

    def blob(cx_mm, cy_mm, r, n=16):
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)
        rr = r * (1 + rng.uniform(-0.3, 0.3, n))
        return np.array([mm_to_px(cx_mm + rr[i] * math.cos(a[i]), cy_mm + rr[i] * math.sin(a[i]))
                         for i in range(n)], np.float32)

    return [{"name": "tree", "conf": 1.0, "poly": blob(-32, 6, 13)},
            {"name": "rock", "conf": 1.0, "poly": blob(26, -26, 15)},
            {"name": "tree", "conf": 1.0, "poly": blob(12, 38, 12)}]


# ==============================================================================
# 9. 실행
# ==============================================================================
class App:
    WIN = "swing_check_seg"

    def __init__(self):
        self.ball = None        # 공 위치 (맵 mm)
        self.aim = 0            # 조준 각도
        cv2.namedWindow(self.WIN)
        cv2.setMouseCallback(self.WIN, self.on_mouse)

    def on_mouse(self, event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and y >= 60:
            u, v = x / 2, (y - 60) / 2            # 화면은 2배 + 위 글씨칸 60픽셀
            if 0 <= u < MAP_MM and 0 <= v < MAP_MM:
                self.ball = px_to_mm(u, v)
                print(f"공 위치: ({self.ball[0]:.0f}, {self.ball[1]:.0f}) mm")

    def keys(self):
        k = cv2.waitKey(30) & 0xFF
        if k in (ord("q"), ord("Q")):
            return False
        if k in (ord("a"), ord("A")):
            self.aim = (self.aim + 5) % 360       # 왼쪽 = 반시계 = +
        if k in (ord("d"), ord("D")):
            self.aim = (self.aim - 5) % 360
        return True

    def show(self, top, obstacles):
        masks = build_masks(obstacles)
        cv2.imshow(self.WIN, draw_view(top, obstacles, masks, self.ball, self.aim))


def load_corners(frame):
    if os.path.exists(CORNERS_FILE):
        c = np.load(CORNERS_FILE)
        print(f"모서리 불러옴: {CORNERS_FILE}")
        return c
    return ask_corners(frame)


def main():
    app = App()

    # (가) 연습 모드: 모델/카메라 없이
    if "--demo" in sys.argv:
        app.ball = (0.0, 0.0)
        obs = demo_obstacles()
        while app.keys():
            app.show(None, obs)
        return

    det = SegDetector()

    # (나) 사진 한 장
    if "--image" in sys.argv:
        frame = cv2.imread(sys.argv[sys.argv.index("--image") + 1])
        if frame is None:
            sys.exit("[에러] 사진을 못 열었어요")
        H = make_homography(load_corners(frame))
        top = cv2.warpPerspective(frame, H, (MAP_MM, MAP_MM))     # 위에서 본 맵 그림
        obs = det.detect(frame, H)
        print(f"찾은 장애물: {[o['name'] for o in obs]}")
        while app.keys():
            app.show(top, obs)
        return

    # (다) 고정 카메라 실시간
    cam = int(sys.argv[sys.argv.index("--cam") + 1]) if "--cam" in sys.argv else 0
    cap = cv2.VideoCapture(cam, cv2.CAP_V4L2)
    ok, frame = cap.read()
    if not ok:
        sys.exit(f"[에러] 카메라 {cam} 번을 못 열었어요")
    H = make_homography(load_corners(frame))
    while app.keys():
        ok, frame = cap.read()
        if not ok:
            continue
        top = cv2.warpPerspective(frame, H, (MAP_MM, MAP_MM))
        app.show(top, det.detect(frame, H))


if __name__ == "__main__":
    main()
