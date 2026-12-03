#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline smoke test. Does not open cameras or start a robot/ROS node.

  python tools/plant_scan_cli.py --demo --output outputs/plant_demo
  python tools/plant_scan_cli.py --image field.jpg --corners gameqt/npys/corners_webcam_450mm.npy
  python tools/plant_scan_cli.py --check-model

Demo output is synthetic and never installed as a game calibration.
An image-mode test uses one observation, not three copies of the same photo.
"""
from pathlib import Path
import argparse
from dataclasses import asdict, replace
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "gameqt" / "pys"))

import cv2
import numpy as np
from plant_scan_core import (MAP_PX, aggregate_detections, annotate_top_view,
                             calibration_signature, load_config, resolve_model_path,
                             file_sha256)
from swing_check_seg import SegDetector, demo_obstacles, make_homography


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--image", type=Path)
    mode.add_argument("--check-model", action="store_true")
    parser.add_argument("--corners", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "outputs" / "plant_scan_test")
    args = parser.parse_args()
    try:
        config = load_config(ROOT / "gameqt")
        model_path = resolve_model_path(ROOT / "gameqt", config)
        if args.check_model:
            model = SegDetector(model_path, config.confidence, config.device, config.imgsz)
            print(json.dumps({"path": str(model_path), "sha256": file_sha256(model_path),
                              "task": model.model.task, "names": model.model.names}, ensure_ascii=False, indent=2))
            # Blank input tests model execution, not detection accuracy.
            model.detect(np.zeros((480, 640, 3), np.uint8),
                         make_homography([[0, 0], [640, 0], [640, 480], [0, 480]]))
            print("Blank-image inference completed. This is NOT a field accuracy test.")
            return 0
        config = replace(config, scan_frames=1, min_observations=1)
        if args.demo:
            source = "SYNTHETIC_DEMO_NOT_A_CAMERA_SCAN"
            detections = demo_obstacles()
            top = np.full((MAP_PX, MAP_PX, 3), (55, 105, 55), np.uint8)
            metadata = {"source": source}
        else:
            if args.corners is None:
                raise ValueError("--image에는 해당 사진과 같은 카메라/해상도의 --corners .npy가 필요합니다.")
            image = cv2.imread(str(args.image))
            if image is None:
                raise ValueError(f"사진을 열지 못했습니다: {args.image}")
            corners = np.load(args.corners, allow_pickle=False)
            metadata = calibration_signature(corners, image.shape, False, "still_image")
            metadata["source"] = "single_still_image_not_live_scan"
            H = make_homography(corners)
            model = SegDetector(model_path, config.confidence, config.device, config.imgsz)
            detections = model.detect(image, H)
            metadata["model_sha256"] = file_sha256(model_path)
            top = cv2.warpPerspective(image, H, (MAP_PX, MAP_PX))
        result = aggregate_detections([detections], config)
        preview = annotate_top_view(top, result["objects"])
        args.output.mkdir(parents=True, exist_ok=True)
        report = {"status": "offline_test_not_operator_reviewed", "metadata": metadata,
                  "config": asdict(config), **result}
        (args.output / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        if not cv2.imwrite(str(args.output / "preview.png"), preview):
            raise OSError("미리보기 이미지 저장 실패")
        print(json.dumps(result["counts"], ensure_ascii=False))
        for obj in result["objects"]:
            print(f'{obj["id"]}: {obj["name_ko"]} xy={obj["centroid_mm"]} mm')
        print(f"Test output: {args.output.resolve()}")
        return 0
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
