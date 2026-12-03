#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pure geometry/persistence for the supplied tree/rock segmentation model.

No Qt, PyVista, ROS or model import at module import time.
Raw CAM1 -> the SAME four field corners -> 450 px map (1 px = 1 mm).
A segmentation outline is a planar projection, NOT a measured 3-D shape,
trunk contact point, plant species, or a certified robot collision boundary.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import math
import os
import tempfile
from typing import Any, Iterable

import cv2
import numpy as np

MAP_MM = 450.0
MAP_PX = 450
NAMES_KO = {"tree": "나무", "rock": "암초"}
COLORS_BGR = {"tree": (70, 195, 65), "rock": (190, 150, 120)}


@dataclass(frozen=True)
class ScanConfig:
    model_path: str = "models/best_seg.pt"
    confidence: float = 0.5
    device: str = "cpu"
    imgsz: int = 640
    scan_frames: int = 3
    min_observations: int = 2
    sample_interval_ms: int = 250
    capture_timeout_s: float = 8.0
    max_frame_age_s: float = 2.0
    match_iou: float = 0.20
    min_area_mm2: float = 16.0
    tree_display_height_mm: float = 55.0
    rock_display_height_mm: float = 20.0
    show_labels: bool = True
    show_projection_outline: bool = True

    def validate(self) -> "ScanConfig":
        if not isinstance(self.model_path, str) or not self.model_path:
            raise ValueError("model_path가 비어 있습니다.")
        if not isinstance(self.device, str) or not self.device:
            raise ValueError("device는 cpu 또는 CUDA 장치 문자열이어야 합니다.")
        for name in ("scan_frames", "min_observations", "sample_interval_ms", "imgsz"):
            if type(getattr(self, name)) is not int:
                raise ValueError(f"{name}는 정수여야 합니다.")
        for name in ("show_labels", "show_projection_outline"):
            if type(getattr(self, name)) is not bool:
                raise ValueError(f"{name}는 true/false여야 합니다.")
        for name in ("confidence", "capture_timeout_s", "max_frame_age_s", "match_iou",
                     "min_area_mm2", "tree_display_height_mm", "rock_display_height_mm"):
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise ValueError(f"{name} 값이 올바르지 않습니다.")
        if not 0 < self.confidence <= 1:
            raise ValueError("confidence는 0 초과 1 이하입니다.")
        if not 1 <= self.scan_frames <= 10:
            raise ValueError("scan_frames는 1~10입니다.")
        if not 1 <= self.min_observations <= self.scan_frames:
            raise ValueError("min_observations는 1~scan_frames입니다.")
        if not 50 <= self.sample_interval_ms <= 2000:
            raise ValueError("sample_interval_ms는 50~2000입니다.")
        if self.capture_timeout_s <= self.scan_frames * self.sample_interval_ms / 1000:
            raise ValueError("capture_timeout_s가 프레임 수집 시간보다 짧습니다.")
        if self.max_frame_age_s <= 0 or not 0 < self.match_iou <= 1:
            raise ValueError("max_frame_age_s / match_iou 범위를 확인하세요.")
        if not 1 <= self.min_area_mm2 <= MAP_MM**2:
            raise ValueError("min_area_mm2 범위를 확인하세요.")
        if not 32 <= self.imgsz <= 2048 or self.imgsz % 32:
            raise ValueError("imgsz는 32~2048 사이의 32 배수입니다.")
        if not (1 <= self.tree_display_height_mm <= 300 and 1 <= self.rock_display_height_mm <= 300):
            raise ValueError("표시 높이는 1~300mm입니다.")
        return self


def load_config(base_dir: str | Path) -> ScanConfig:
    path = Path(base_dir) / "jsons" / "plant_scan_config.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(data, dict):
        raise ValueError("plant_scan_config.json은 JSON object여야 합니다.")
    unknown = set(data) - {f.name for f in fields(ScanConfig)}
    if unknown:
        raise ValueError(f"알 수 없는 plant_scan_config 항목: {sorted(unknown)}")
    return ScanConfig(**data).validate()


def resolve_model_path(base_dir: str | Path, config: ScanConfig) -> Path:
    p = Path(os.path.expandvars(config.model_path)).expanduser()
    return p.resolve() if p.is_absolute() else (Path(base_dir) / p).resolve()


def validate_corners(corners: Iterable, frame_shape: tuple[int, ...]) -> np.ndarray:
    pts = np.asarray(corners, dtype=np.float32)
    if pts.shape != (4, 2) or not np.isfinite(pts).all():
        raise ValueError("CAM1 경기장 모서리 4점이 필요합니다.")
    h, w = frame_shape[:2]
    if h <= 0 or w <= 0:
        raise ValueError("카메라 영상 크기가 올바르지 않습니다.")
    if np.any(pts < 0) or np.any(pts[:, 0] > w) or np.any(pts[:, 1] > h):
        raise ValueError("모서리가 카메라 영상 범위를 벗어납니다. 4점을 다시 찍으세요.")
    cnt = pts.reshape(-1, 1, 2)
    if not cv2.isContourConvex(cnt) or cv2.contourArea(cnt) < 100:
        raise ValueError("모서리를 좌상→우상→우하→좌하 순서로 다시 찍으세요.")
    # Image y points down: that order must have positive signed area.
    if cv2.contourArea(cnt, oriented=True) <= 0:
        raise ValueError("모서리 순서가 반대입니다. 좌상→우상→우하→좌하 순서입니다.")
    return pts


def calibration_signature(corners: Iterable, frame_shape: tuple[int, ...],
                          swapped: bool, camera_tag: str) -> dict[str, Any]:
    pts = validate_corners(corners, frame_shape)
    return {"corners_cam1_px": pts.tolist(), "frame_shape": list(frame_shape[:2]),
            "swap_webcams": bool(swapped), "camera_tag": str(camera_tag),
            "field_size_mm": MAP_MM, "map_pixels": MAP_PX}


def map_to_mm(poly: np.ndarray) -> np.ndarray:
    p = np.asarray(poly, dtype=np.float64).reshape(-1, 2).copy()
    p[:, 0] = p[:, 0] * MAP_MM / MAP_PX - MAP_MM / 2
    p[:, 1] = MAP_MM / 2 - p[:, 1] * MAP_MM / MAP_PX
    return p


def mm_to_map(poly: np.ndarray) -> np.ndarray:
    p = np.asarray(poly, dtype=np.float64).reshape(-1, 2).copy()
    p[:, 0] = (p[:, 0] + MAP_MM / 2) * MAP_PX / MAP_MM
    p[:, 1] = (MAP_MM / 2 - p[:, 1]) * MAP_PX / MAP_MM
    return p


def clip_polygon(poly: np.ndarray, extent: float = MAP_PX) -> np.ndarray:
    """Sutherland-Hodgman clip, instead of clamping vertices individually."""
    p = np.asarray(poly, dtype=np.float64).reshape(-1, 2)
    if len(p) < 3 or not np.isfinite(p).all():
        return np.empty((0, 2), dtype=np.float32)
    for axis, limit, keep_lower in ((0, 0., False), (0, extent, True),
                                     (1, 0., False), (1, extent, True)):
        out = []
        if len(p) == 0:
            break
        prev = p[-1]
        prev_in = prev[axis] <= limit if keep_lower else prev[axis] >= limit
        for cur in p:
            cur_in = cur[axis] <= limit if keep_lower else cur[axis] >= limit
            if cur_in != prev_in:
                t = (limit - prev[axis]) / (cur[axis] - prev[axis])
                out.append(prev + t * (cur - prev))
            if cur_in:
                out.append(cur)
            prev, prev_in = cur, cur_in
        p = np.asarray(out, dtype=np.float64).reshape(-1, 2)
    return p.astype(np.float32)


def polygon_mask(poly: np.ndarray) -> np.ndarray:
    mask = np.zeros((MAP_PX, MAP_PX), np.uint8)
    p = clip_polygon(poly)
    if len(p) >= 3:
        # Field boundary at 450mm has no sample at pixel index 450.
        coords = np.clip(np.rint(p), 0, MAP_PX - 1).astype(np.int32)
        cv2.fillPoly(mask, [coords], 255)
    return mask


def normalize_detection(raw: dict[str, Any], config: ScanConfig) -> dict[str, Any] | None:
    name = str(raw.get("name", ""))
    conf = float(raw.get("conf", 0.0))
    if name not in NAMES_KO or not math.isfinite(conf) or not config.confidence <= conf <= 1:
        return None
    p = clip_polygon(raw.get("poly", []))
    if len(p) < 3:
        return None
    # Keep model silhouette, only remove sub-millimetre redundant vertices.
    p = cv2.approxPolyDP(p.reshape(-1, 1, 2), 0.35, True).reshape(-1, 2)
    if len(p) < 3:
        return None
    m = cv2.moments(p)
    area = abs(float(m["m00"])) * (MAP_MM / MAP_PX)**2
    if area < config.min_area_mm2:
        return None
    center_map = np.array([[m["m10"] / m["m00"], m["m01"] / m["m00"]]])
    world = map_to_mm(p)
    center_mm = map_to_mm(center_map)[0]
    height = config.tree_display_height_mm if name == "tree" else config.rock_display_height_mm
    return {"name": name, "name_ko": NAMES_KO[name], "confidence": conf,
            "centroid_mm": center_mm.tolist(), "polygon_map_px": p.tolist(),
            "polygon_mm": world.tolist(), "area_mm2": area,
            "bbox_mm": [float(world[:, 0].min()), float(world[:, 1].min()),
                        float(world[:, 0].max()), float(world[:, 1].max())],
            "display_height_mm": float(height), "height_source": "configured_visual_proxy",
            "position_source": "planar_projection_of_segmentation_centroid"}


def mask_iou(a: np.ndarray, b: np.ndarray) -> float:
    inter = cv2.countNonZero(cv2.bitwise_and(a, b))
    union = cv2.countNonZero(cv2.bitwise_or(a, b))
    return inter / union if union else 0.0


def aggregate_detections(frames: list[list[dict[str, Any]]], config: ScanConfig) -> dict[str, Any]:
    """One-to-one matching within a class. Each track gets at most one hit/frame.

    Highest-confidence outline is retained (not a union of ghosts). Objects with
    fewer than min_observations are reported separately, never silently approved.
    This is temporal filtering, not a guarantee that every physical object exists
    in the result. The scene must remain stationary during capture.
    """
    config.validate()
    if len(frames) != config.scan_frames:
        raise ValueError("수집 프레임 수와 scan_frames가 일치하지 않습니다.")
    tracks: list[dict[str, Any]] = []
    filtered_count = 0
    for frame_index, detections in enumerate(frames):
        objects = []
        for raw in detections:
            item = normalize_detection(raw, config)
            if item is not None:
                objects.append((item, polygon_mask(item["polygon_map_px"])))
            else:
                filtered_count += 1
        # Global greedy assignment avoids consuming the same track twice.
        edges = []
        for ti, t in enumerate(tracks):
            for oi, (obj, mask) in enumerate(objects):
                if t["best"]["name"] == obj["name"]:
                    score = mask_iou(t["mask"], mask)
                    if score >= config.match_iou:
                        edges.append((score, ti, oi))
        used_t, used_o = set(), set()
        for _, ti, oi in sorted(edges, reverse=True):
            if ti in used_t or oi in used_o:
                continue
            used_t.add(ti)
            used_o.add(oi)
            obj, mask = objects[oi]
            track = tracks[ti]
            track["hits"].append(frame_index)
            track["scores"].append(obj["confidence"])
            if obj["confidence"] > track["best"]["confidence"]:
                track["best"], track["mask"] = obj, mask
        for oi, (obj, mask) in enumerate(objects):
            if oi not in used_o:
                tracks.append({"best": obj, "mask": mask, "hits": [frame_index],
                               "scores": [obj["confidence"]]})
    accepted, unstable = [], []
    for t in tracks:
        obj = dict(t["best"])
        obj["observed_frames"] = len(t["hits"])
        obj["total_frames"] = len(frames)
        obj["mean_confidence"] = float(np.mean(t["scores"]))
        (accepted if len(t["hits"]) >= config.min_observations else unstable).append(obj)
    counts = {name: 0 for name in NAMES_KO}
    for item in sorted(accepted, key=lambda o: (o["name"], -o["centroid_mm"][1], o["centroid_mm"][0])):
        counts[item["name"]] += 1
        item["id"] = f'{item["name"]}_{counts[item["name"]]:02d}'
    return {"objects": accepted, "unstable_objects": unstable,
            "filtered_detection_count": filtered_count, "counts": counts,
            "captured_frames": len(frames)}


def annotate_top_view(top_bgr: np.ndarray, objects: list[dict[str, Any]]) -> np.ndarray:
    image = top_bgr.copy()
    overlay = image.copy()
    for obj in objects:
        p = np.clip(np.rint(obj["polygon_map_px"]), 0, MAP_PX - 1).astype(np.int32)
        cv2.fillPoly(overlay, [p], COLORS_BGR[obj["name"]])
    image = cv2.addWeighted(image, 0.65, overlay, 0.35, 0)
    for obj in objects:
        color = COLORS_BGR[obj["name"]]
        p = np.clip(np.rint(obj["polygon_map_px"]), 0, MAP_PX - 1).astype(np.int32)
        cv2.polylines(image, [p], True, color, 2, cv2.LINE_AA)
        c = mm_to_map(np.asarray([obj["centroid_mm"]]))[0]
        u, v = [int(round(x)) for x in c]
        cv2.circle(image, (u, v), 3, (255, 255, 255), -1)
        label = f'{obj["id"]} {obj["confidence"]:.2f}'
        pos = (min(max(u + 5, 2), MAP_PX - 120), min(max(v - 6, 15), MAP_PX - 4))
        cv2.putText(image, label, pos, cv2.FONT_HERSHEY_SIMPLEX, .36, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(image, label, pos, cv2.FONT_HERSHEY_SIMPLEX, .36, (255, 255, 255), 1, cv2.LINE_AA)
    return image


def file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def save_scan(path: str | Path, result: dict[str, Any], metadata: dict[str, Any],
              config: ScanConfig) -> dict[str, Any]:
    """Atomic JSON replacement. Prior scan is never implicitly reused for a new game."""
    payload = {
        "schema": "gateball.plant_scan/v1", "confirmed_at_utc": datetime.now(timezone.utc).isoformat(),
        "coordinate_system": {"unit": "mm", "origin": "field_center", "x": "right", "y": "up",
                              "field_size_mm": MAP_MM},
        "scan_status": "operator_reviewed", "all_objects_detected_guarantee": False,
        "objects": result["objects"], "counts": result["counts"],
        "unstable_objects": result.get("unstable_objects", []),
        "filtered_detection_count": result.get("filtered_detection_count", 0),
        "captured_frames": result["captured_frames"], "config": asdict(config),
        "metadata": metadata,
        "limitations": ["tree/rock only", "planar projection, not 3-D reconstruction",
                        "display heights are configured, not measured",
                        "not a robot safety interlock", "scene must stay stationary during scan"],
    }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         suffix=".tmp", delete=False) as f:
            temp_name = f.name
            json.dump(payload, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_name, path)
    finally:
        if temp_name and os.path.exists(temp_name):
            os.unlink(temp_name)
    return payload
