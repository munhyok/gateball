#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""카리나(Karina) 3D .glb 스키닝 애니메이션 로더 및 인게임 나이스샷 컷인 오버레이 모듈"""

import json
import os
import struct
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

try:
    import pyvista as pv
    from pyvistaqt import QtInteractor
except ImportError:
    pv = None
    QtInteractor = object

from PyQt5.QtCore import Qt, QTimer, QEasingCurve, QPropertyAnimation
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import QWidget, QLabel, QGraphicsOpacityEffect


_COMPONENT_DTYPE = {
    5120: np.int8,
    5121: np.uint8,
    5122: np.int16,
    5123: np.uint16,
    5125: np.uint32,
    5126: np.float32,
}
_TYPE_COUNTS = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT2": 4,
    "MAT3": 9,
    "MAT4": 16,
}


def resolve_karina_glb_dir(base_dir: str) -> Path:
    """프로젝트 루트(gateball-main), gameqt, plys 등 후보 경로에서 .glb 위치를 탐색한다."""
    base_p = Path(base_dir).resolve()
    candidates = [
        base_p.parent,          # gateball-main/ (현재 ls 기준 기본 위치)
        base_p,                 # gameqt/
        base_p / "plys",        # gameqt/plys/
        base_p / "models",      # gameqt/models/
        base_p.parent.parent,   # 상위 폴백
    ]
    marker_files = ("ka_hello.glb", "ka_swing.glb", "ka_happy.glb", "pick_ka_move_ninza.glb")
    for cand in candidates:
        try:
            if cand.is_dir() and any((cand / mf).is_file() for mf in marker_files):
                return cand
        except Exception:
            continue
    return base_p.parent


def _quat_to_mat3(q: np.ndarray) -> np.ndarray:
    x, y, z, w = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    n = x * x + y * y + z * z + w * w
    if n < 1e-12:
        return np.eye(3, dtype=np.float32)
    s = 2.0 / n
    xx, yy, zz = x * x * s, y * y * s, z * z * s
    xy, xz, yz = x * y * s, x * z * s, y * z * s
    wx, wy, wz = w * x * s, w * y * s, w * z * s
    return np.array([
        [1.0 - (yy + zz), xy - wz,         xz + wy],
        [xy + wz,         1.0 - (xx + zz), yz - wx],
        [xz - wy,         yz + wx,         1.0 - (xx + yy)],
    ], dtype=np.float32)


def _quat_slerp(q0: np.ndarray, q1: np.ndarray, t: float) -> np.ndarray:
    q0 = np.asarray(q0, dtype=np.float32)
    q1 = np.asarray(q1, dtype=np.float32)
    dot = float(np.dot(q0, q1))
    if dot < 0.0:
        q1 = -q1
        dot = -dot
    if dot > 0.9995:
        out = q0 + float(t) * (q1 - q0)
        n = float(np.linalg.norm(out))
        return out / n if n > 1e-8 else np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float32)
    theta_0 = float(np.arccos(np.clip(dot, -1.0, 1.0)))
    sin_0 = float(np.sin(theta_0))
    theta = theta_0 * float(t)
    s0 = float(np.cos(theta)) - dot * float(np.sin(theta)) / max(sin_0, 1e-8)
    s1 = float(np.sin(theta)) / max(sin_0, 1e-8)
    return (s0 * q0 + s1 * q1).astype(np.float32)


def _trs_to_mat4(t: np.ndarray, r: np.ndarray, s: np.ndarray) -> np.ndarray:
    M = np.eye(4, dtype=np.float32)
    R = _quat_to_mat3(r)
    M[:3, 0] = R[:, 0] * float(s[0])
    M[:3, 1] = R[:, 1] * float(s[1])
    M[:3, 2] = R[:, 2] * float(s[2])
    M[:3, 3] = [float(t[0]), float(t[1]), float(t[2])]
    return M


class GlbSkinnedClip:
    """단일 Mixamo .glb 파일의 메쉬·텍스처·스켈레톤·키프레임 애니메이션을 파싱하고 스키닝한다."""

    def __init__(self, glb_path: Path):
        self.glb_path = Path(glb_path)
        if not self.glb_path.is_file() or self.glb_path.stat().st_size < 64:
            raise ValueError(f"유효하지 않은 GLB 파일: {self.glb_path}")

        raw = self.glb_path.read_bytes()
        magic, version, total_len = struct.unpack_from("<III", raw, 0)
        if magic != 0x46546C67:  # 'glTF'
            raise ValueError(f"glTF 매직 헤더 불일치: {self.glb_path}")

        offset = 12
        json_bytes = None
        bin_bytes = b""
        while offset + 8 <= len(raw) and offset < total_len:
            chunk_len, chunk_type = struct.unpack_from("<II", raw, offset)
            offset += 8
            chunk_data = raw[offset : offset + chunk_len]
            offset += chunk_len
            if chunk_type == 0x4E4F534A:    # JSON
                json_bytes = chunk_data
            elif chunk_type == 0x004E4942:  # BIN
                bin_bytes = chunk_data

        if not json_bytes:
            raise ValueError(f"JSON 청크 누락: {self.glb_path}")

        self.gltf = json.loads(json_bytes.decode("utf-8"))
        self.bin = memoryview(bin_bytes)

        self._parse_nodes()
        self._parse_skin()
        self._parse_animation()
        self._parse_textures()
        self._parse_primitives()
        self._compute_normalization()

    def _read_accessor(self, acc_idx: int) -> np.ndarray:
        acc = self.gltf["accessors"][acc_idx]
        bv = self.gltf["bufferViews"][acc["bufferView"]]
        dtype = _COMPONENT_DTYPE[acc["componentType"]]
        cnt = int(acc["count"])
        num_comp = _TYPE_COUNTS[acc["type"]]
        item_bytes = np.dtype(dtype).itemsize * num_comp
        byte_offset = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
        stride = int(bv.get("byteStride", item_bytes))

        if stride == item_bytes:
            arr = np.frombuffer(self.bin, dtype=dtype, count=cnt * num_comp, offset=byte_offset)
            arr = arr.reshape((cnt, num_comp)) if num_comp > 1 else arr.reshape((cnt,))
        else:
            raw_slice = np.frombuffer(
                self.bin, dtype=np.uint8, count= max(0, (cnt - 1) * stride + item_bytes), offset=byte_offset
            )
            arr = np.ndarray(
                shape=(cnt, num_comp) if num_comp > 1 else (cnt,),
                dtype=dtype,
                buffer=raw_slice,
                strides=(stride, np.dtype(dtype).itemsize) if num_comp > 1 else (stride,),
            )

        if acc["type"] == "MAT4":
            # glTF column-major MAT4 -> NumPy row-major (N, 4, 4)
            return np.transpose(arr.reshape((cnt, 4, 4)), (0, 2, 1)).astype(np.float32, copy=True)
        return arr.copy()

    def _parse_nodes(self):
        nodes = self.gltf.get("nodes", [])
        n_nodes = len(nodes)
        self.base_t = np.zeros((n_nodes, 3), dtype=np.float32)
        self.base_r = np.zeros((n_nodes, 4), dtype=np.float32)
        self.base_r[:, 3] = 1.0
        self.base_s = np.ones((n_nodes, 3), dtype=np.float32)
        self.base_mat = [None] * n_nodes
        self.children: List[List[int]] = [[] for _ in range(n_nodes)]
        has_parent = [False] * n_nodes

        for i, nd in enumerate(nodes):
            if "matrix" in nd:
                m = np.array(nd["matrix"], dtype=np.float32).reshape((4, 4)).T
                self.base_mat[i] = m
            else:
                if "translation" in nd:
                    self.base_t[i] = nd["translation"]
                if "rotation" in nd:
                    self.base_r[i] = nd["rotation"]
                if "scale" in nd:
                    self.base_s[i] = nd["scale"]
            for ch in nd.get("children", []):
                self.children[i].append(int(ch))
                has_parent[int(ch)] = True

        scene_idx = int(self.gltf.get("scene", 0))
        scenes = self.gltf.get("scenes", [])
        if scenes and 0 <= scene_idx < len(scenes):
            roots = [int(r) for r in scenes[scene_idx].get("nodes", [])]
        else:
            roots = [i for i, hp in enumerate(has_parent) if not hp]

        self.topo_order: List[Tuple[int, int]] = []
        stack = [(r, -1) for r in reversed(roots)]
        while stack:
            nid, pid = stack.pop()
            self.topo_order.append((nid, pid))
            for ch in reversed(self.children[nid]):
                stack.append((ch, nid))

    def _parse_skin(self):
        skins = self.gltf.get("skins", [])
        if not skins:
            self.joints = np.array([], dtype=np.int32)
            self.ibm = np.zeros((0, 4, 4), dtype=np.float32)
            return
        sk = skins[0]
        self.joints = np.array(sk["joints"], dtype=np.int32)
        self.ibm = self._read_accessor(int(sk["inverseBindMatrices"]))

    def _parse_animation(self):
        self.duration = 1.0
        self.anim_channels: Dict[int, Dict[str, Tuple[np.ndarray, np.ndarray, str]]] = {}
        anims = self.gltf.get("animations", [])
        if not anims:
            return
        anim = anims[0]
        samplers = anim.get("samplers", [])
        max_t = 0.0
        for ch in anim.get("channels", []):
            target = ch.get("target", {})
            nid = target.get("node")
            path = target.get("path")
            if nid is None or path not in ("translation", "rotation", "scale"):
                continue
            smp = samplers[int(ch["sampler"])]
            times = self._read_accessor(int(smp["input"])).astype(np.float32)
            vals = self._read_accessor(int(smp["output"])).astype(np.float32)
            interp = str(smp.get("interpolation", "LINEAR"))
            if times.size > 0:
                max_t = max(max_t, float(times[-1]))
            self.anim_channels.setdefault(int(nid), {})[path] = (times, vals, interp)
        if max_t > 1e-4:
            self.duration = max_t

    def _parse_textures(self):
        self.material_textures: Dict[int, object] = {}
        self.material_colors: Dict[int, np.ndarray] = {}
        if pv is None:
            return
        images = self.gltf.get("images", [])
        textures = self.gltf.get("textures", [])
        decoded_imgs: Dict[int, np.ndarray] = {}

        for m_idx, mat in enumerate(self.gltf.get("materials", [])):
            pbr = mat.get("pbrMetallicRoughness", {})
            bcf = pbr.get("baseColorFactor", [1.0, 1.0, 1.0, 1.0])
            self.material_colors[m_idx] = np.clip(np.array(bcf[:3]) * 255.0, 0, 255).astype(np.uint8)
            bct = pbr.get("baseColorTexture")
            if not bct:
                continue
            tex_idx = int(bct["index"])
            if not (0 <= tex_idx < len(textures)):
                continue
            src_idx = int(textures[tex_idx].get("source", -1))
            if not (0 <= src_idx < len(images)):
                continue
            if src_idx not in decoded_imgs:
                img_info = images[src_idx]
                if "bufferView" in img_info:
                    bv = self.gltf["bufferViews"][int(img_info["bufferView"])]
                    bo = int(bv.get("byteOffset", 0))
                    bl = int(bv["byteLength"])
                    buf = np.frombuffer(self.bin, dtype=np.uint8, count=bl, offset=bo)
                    bgr = cv2.imdecode(buf, cv2.IMREAD_COLOR)
                    if bgr is not None:
                        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                        decoded_imgs[src_idx] = np.flipud(rgb).copy()
            if src_idx in decoded_imgs:
                try:
                    self.material_textures[m_idx] = pv.numpy_to_texture(decoded_imgs[src_idx])
                except Exception:
                    pass

    def _parse_primitives(self):
        """머티리얼별로 프리미티브를 병합하여 액터 수를 최소화하고 스키닝 속도를 극대화한다."""
        grouped: Dict[int, dict] = {}
        for nd in self.gltf.get("nodes", []):
            if "mesh" not in nd:
                continue
            mesh_def = self.gltf["meshes"][int(nd["mesh"])]
            for prim in mesh_def.get("primitives", []):
                attrs = prim.get("attributes", {})
                if "POSITION" not in attrs or "indices" not in prim:
                    continue
                m_idx = int(prim.get("material", -1))
                pos = self._read_accessor(int(attrs["POSITION"])).astype(np.float32)
                idx = self._read_accessor(int(prim["indices"])).astype(np.int32).reshape((-1, 3))
                uv = (
                    self._read_accessor(int(attrs["TEXCOORD_0"])).astype(np.float32)
                    if "TEXCOORD_0" in attrs
                    else np.zeros((len(pos), 2), dtype=np.float32)
                )
                if "JOINTS_0" in attrs and "WEIGHTS_0" in attrs:
                    jnt = self._read_accessor(int(attrs["JOINTS_0"])).astype(np.int32)
                    wgt = self._read_accessor(int(attrs["WEIGHTS_0"])).astype(np.float32)
                    w_sum = np.sum(wgt, axis=1, keepdims=True)
                    wgt = np.divide(wgt, w_sum, out=np.zeros_like(wgt), where=w_sum > 1e-6)
                else:
                    jnt = np.zeros((len(pos), 4), dtype=np.int32)
                    wgt = np.zeros((len(pos), 4), dtype=np.float32)

                g = grouped.setdefault(m_idx, {"pos": [], "uv": [], "jnt": [], "wgt": [], "idx": [], "v_off": 0})
                g["idx"].append(idx + g["v_off"])
                g["pos"].append(pos)
                g["uv"].append(uv)
                g["jnt"].append(jnt)
                g["wgt"].append(wgt)
                g["v_off"] += len(pos)

        self.parts = []
        for m_idx, g in grouped.items():
            V = np.vstack(g["pos"])
            UV = np.vstack(g["uv"])
            J = np.vstack(g["jnt"])
            W = np.vstack(g["wgt"])
            F = np.vstack(g["idx"])
            Vh = np.hstack([V, np.ones((len(V), 1), dtype=np.float32)])
            pv_faces = np.hstack([np.full((len(F), 1), 3, dtype=np.int32), F]).ravel()
            self.parts.append({
                "mat_idx": m_idx,
                "Vh": Vh,
                "UV": UV,
                "J": J,
                "W": W,
                "pv_faces": pv_faces,
                "tex": self.material_textures.get(m_idx),
                "col": self.material_colors.get(m_idx, np.array([215, 215, 220], dtype=np.uint8)),
            })

    def evaluate_joint_matrices(self, t_sec: float, loop: bool = True) -> np.ndarray:
        if len(self.joints) == 0:
            return np.zeros((0, 4, 4), dtype=np.float32)
        t = (float(t_sec) % self.duration) if (loop and self.duration > 1e-4) else float(np.clip(t_sec, 0.0, self.duration))

        n_nodes = len(self.base_t)
        world_mats = [None] * n_nodes

        for nid, pid in self.topo_order:
            if self.base_mat[nid] is not None and nid not in self.anim_channels:
                local_m = self.base_mat[nid]
            else:
                tr = self.base_t[nid]
                rot = self.base_r[nid]
                sc = self.base_s[nid]
                ch_map = self.anim_channels.get(nid)
                if ch_map:
                    if "translation" in ch_map:
                        tr = self._sample_vec(ch_map["translation"], t)
                    if "rotation" in ch_map:
                        rot = self._sample_quat(ch_map["rotation"], t)
                    if "scale" in ch_map:
                        sc = self._sample_vec(ch_map["scale"], t)
                local_m = _trs_to_mat4(tr, rot, sc)
            world_mats[nid] = local_m if pid < 0 else (world_mats[pid] @ local_m)

        joint_world = np.stack([world_mats[j] for j in self.joints], axis=0)
        return joint_world @ self.ibm

    @staticmethod
    def _sample_vec(track: Tuple[np.ndarray, np.ndarray, str], t: float) -> np.ndarray:
        times, vals, interp = track
        if len(times) <= 1 or t <= float(times[0]):
            return vals[0]
        if t >= float(times[-1]):
            return vals[-1]
        idx = int(np.searchsorted(times, t, side="right")) - 1
        idx = max(0, min(idx, len(times) - 2))
        if interp == "STEP":
            return vals[idx]
        t0, t1 = float(times[idx]), float(times[idx + 1])
        u = (t - t0) / max(t1 - t0, 1e-6)
        return vals[idx] * (1.0 - u) + vals[idx + 1] * u

    @staticmethod
    def _sample_quat(track: Tuple[np.ndarray, np.ndarray, str], t: float) -> np.ndarray:
        times, vals, interp = track
        if len(times) <= 1 or t <= float(times[0]):
            return vals[0]
        if t >= float(times[-1]):
            return vals[-1]
        idx = int(np.searchsorted(times, t, side="right")) - 1
        idx = max(0, min(idx, len(times) - 2))
        if interp == "STEP":
            return vals[idx]
        t0, t1 = float(times[idx]), float(times[idx + 1])
        u = (t - t0) / max(t1 - t0, 1e-6)
        return _quat_slerp(vals[idx], vals[idx + 1], u)

    def _compute_normalization(self):
        """t=0 기준 스키닝 정점을 측정하여 기존 캐릭터 키(~31.5mm)와 발바닥 Z=0에 정규화한다."""
        skin_mats = self.evaluate_joint_matrices(0.0, loop=False)
        sample_pts = []
        for part in self.parts:
            pts = self._skin_part_raw(part, skin_mats)
            sample_pts.append(pts)
        if sample_pts:
            all_v = np.vstack(sample_pts)
            # glTF Y-up (+Z 정면) -> 게임 월드 Z-up (+Y 정면): X'=X, Y'=Z, Z'=Y
            gx = all_v[:, 0]
            gy = all_v[:, 2]
            gz = all_v[:, 1]
            height = float(np.max(gz) - np.min(gz))
            self.norm_scale = 31.5 / max(height, 1e-3)
            self.foot_z = float(np.min(gz))
            self.center_x = float(0.5 * (np.max(gx) + np.min(gx)))
            self.center_y = float(0.5 * (np.max(gy) + np.min(gy)))
        else:
            self.norm_scale = 15.0
            self.foot_z = 0.0
            self.center_x = 0.0
            self.center_y = 0.0

    @staticmethod
    def _skin_part_raw(part: dict, skin_mats: np.ndarray) -> np.ndarray:
        Vh = part["Vh"]
        if len(skin_mats) == 0:
            return Vh[:, :3].copy()
        J = part["J"]
        W = part["W"]
        M_blend = (
            W[:, 0, None, None] * skin_mats[J[:, 0]]
            + W[:, 1, None, None] * skin_mats[J[:, 1]]
            + W[:, 2, None, None] * skin_mats[J[:, 2]]
            + W[:, 3, None, None] * skin_mats[J[:, 3]]
        )
        skinned = np.einsum("nij,nj->ni", M_blend[:, :3, :], Vh)
        return skinned

    def compute_game_vertices(
        self, part_idx: int, skin_mats: np.ndarray, extra_scale: float = 1.0, clip_ref: "GlbSkinnedClip" = None
    ) -> np.ndarray:
        ref = clip_ref if clip_ref is not None else self
        raw_v = self._skin_part_raw(self.parts[part_idx], skin_mats)
        sc = ref.norm_scale * float(extra_scale)
        out = np.empty_like(raw_v)
        # glTF (X right, Y up, Z forward) -> Game local (X right, Y forward, Z up)
        out[:, 0] = (raw_v[:, 0] - ref.center_x) * sc
        out[:, 1] = (raw_v[:, 2] - ref.center_y) * sc
        out[:, 2] = (raw_v[:, 1] - ref.foot_z) * sc
        return out


_CLIP_CACHE: Dict[str, GlbSkinnedClip] = {}


def load_glb_clip_cached(glb_path: Path) -> GlbSkinnedClip:
    key = str(Path(glb_path).resolve())
    if key not in _CLIP_CACHE:
        _CLIP_CACHE[key] = GlbSkinnedClip(Path(glb_path))
    return _CLIP_CACHE[key]


class KarinaCharacterRig:
    """인게임 및 프리뷰 공용 카리나 3D 캐릭터 리그 (ka_twerk 에러 시 ka_happy 자동 Fallback)"""

    def __init__(self, base_dir: str, scale: float = 1.08):
        self.base_dir = base_dir
        self.scale = float(scale)
        self.glb_dir = resolve_karina_glb_dir(base_dir)

        self.clips: Dict[str, GlbSkinnedClip] = {}
        self._load_all_clips()

        self.base_clip: Optional[GlbSkinnedClip] = (
            self.clips.get("hello")
            or self.clips.get("pick")
            or self.clips.get("swing")
            or self.clips.get("happy")
        )

        self.meshes: List[object] = []
        self.actors: List[object] = []
        self.state = "address"  # address(hello) | swing | celebrate | pick
        self.anim_time = 0.0
        self.swing_progress = 0.0
        self.celebrate_timer = 0.0
        self.celebrate_clip_key = "happy"
        self.pos_xyz = [0.0, 0.0, 0.0]
        self.yaw_deg = 0.0

        self._build_initial_polydata()

    def _load_all_clips(self):
        mapping = {
            "pick": "pick_ka_move_ninza.glb",
            "hello": "ka_hello.glb",
            "swing": "ka_swing.glb",
            "happy": "ka_happy.glb",
        }
        for key, fname in mapping.items():
            fpath = self.glb_dir / fname
            try:
                self.clips[key] = load_glb_clip_cached(fpath)
            except Exception as exc:
                print(f"[KarinaRig] {fname} 로드 경고: {exc}", flush=True)

        # ka_twerk.glb 로드 시도 -> 에러/손상 시 게임이 죽지 않도록 ka_happy.glb로 안전하게 Fallback!
        twerk_path = self.glb_dir / "ka_twerk.glb"
        try:
            self.clips["twerk"] = load_glb_clip_cached(twerk_path)
        except Exception as exc:
            print(f"[KarinaRig] ka_twerk.glb 로드 실패 -> ka_happy.glb로 자동 대체(Fallback): {exc}", flush=True)
            if "happy" in self.clips:
                self.clips["twerk"] = self.clips["happy"]
            elif self.clips:
                self.clips["twerk"] = next(iter(self.clips.values()))

    def _build_initial_polydata(self):
        self.meshes = []
        if pv is None or self.base_clip is None:
            return
        skin0 = self.base_clip.evaluate_joint_matrices(0.0, loop=False)
        for idx, part in enumerate(self.base_clip.parts):
            pts = self.base_clip.compute_game_vertices(idx, skin0, extra_scale=self.scale, clip_ref=self.base_clip)
            poly = pv.PolyData(pts, part["pv_faces"])
            if part["tex"] is not None:
                poly.active_texture_coordinates = part["UV"]
            else:
                rgb_arr = np.tile(part["col"], (len(pts), 1))
                poly.point_data["RGB"] = rgb_arr
            self.meshes.append(poly)

    def add_to_plotter(self, plotter: QtInteractor, prefix: str = "karina"):
        self.actors = []
        if pv is None or self.base_clip is None:
            return
        if not self.meshes:
            self._build_initial_polydata()

        for idx, (poly, part) in enumerate(zip(self.meshes, self.base_clip.parts)):
            if part["tex"] is not None:
                act = plotter.add_mesh(
                    poly,
                    texture=part["tex"],
                    smooth_shading=True,
                    specular=0.22,
                    specular_power=24,
                    name=f"{prefix}_part_{idx}",
                    render=False,
                )
            else:
                act = plotter.add_mesh(
                    poly,
                    scalars="RGB",
                    rgb=True,
                    smooth_shading=True,
                    specular=0.22,
                    specular_power=24,
                    name=f"{prefix}_part_{idx}",
                    render=False,
                )
            self.actors.append(act)
        self.apply_pose()

    def set_visibility(self, visible: bool):
        vis = bool(visible)
        for act in self.actors:
            act.SetVisibility(vis)

    def place_for_address(self, ball_xy, aim_rad: float, surface_z_fn):
        bx, by = float(ball_xy[0]), float(ball_xy[1])
        bz = float(surface_z_fn(bx, by))
        fx, fy = float(np.cos(aim_rad)), float(np.sin(aim_rad))
        rx, ry = fy, -fx

        stand_dist = 21.5 * self.scale
        back_offset = -2.2 * self.scale
        px = bx - rx * stand_dist + fx * back_offset
        py = by - ry * stand_dist + fy * back_offset
        pz = max(float(surface_z_fn(px, py)), bz - 1.5)

        self.pos_xyz = [px, py, pz]
        self.yaw_deg = float(np.rad2deg(np.arctan2(-rx, ry)))

    def trigger_swing(self):
        if self.state != "swing":
            self.state = "swing"
            self.swing_progress = 0.0
            self.anim_time = 0.0

    def trigger_celebration(self, prefer_twerk: bool = False, duration_s: float = 2.4):
        target_key = "twerk" if prefer_twerk else "happy"
        if target_key not in self.clips:
            target_key = "happy" if "happy" in self.clips else "hello"
        self.celebrate_clip_key = target_key
        self.celebrate_timer = float(duration_s)
        self.state = "celebrate"
        self.anim_time = 0.0

    def _active_clip_and_time(self) -> Tuple[Optional[GlbSkinnedClip], float, bool]:
        if self.state == "swing" and "swing" in self.clips:
            clip = self.clips["swing"]
            t = float(np.clip(self.swing_progress, 0.0, 1.0)) * clip.duration
            return clip, t, False
        if self.state == "celebrate":
            clip = self.clips.get(self.celebrate_clip_key) or self.clips.get("happy") or self.base_clip
            return clip, self.anim_time, True
        if self.state == "pick":
            clip = self.clips.get("pick") or self.clips.get("hello") or self.base_clip
            return clip, self.anim_time, True
        clip = self.clips.get("hello") or self.base_clip
        return clip, self.anim_time, True

    def step_animation(self, dt: float = 0.04, swing_duration_s: float = 0.62) -> bool:
        finished_swing = False
        if self.state == "swing":
            self.swing_progress += dt / max(swing_duration_s, 0.25)
            if self.swing_progress >= 1.0:
                self.swing_progress = 0.0
                self.state = "address"
                self.anim_time = 0.0
                finished_swing = True
        elif self.state == "celebrate":
            self.anim_time += dt
            self.celebrate_timer -= dt
            if self.celebrate_timer <= 0.0:
                self.state = "address"
                self.anim_time = 0.0
        else:
            self.anim_time += dt

        self.apply_pose()
        return finished_swing

    @staticmethod
    def _mat4_z(tx: float, ty: float, tz: float, yaw_deg: float) -> np.ndarray:
        rz = np.deg2rad(yaw_deg)
        cz, sz = float(np.cos(rz)), float(np.sin(rz))
        return np.array([
            [cz,  -sz, 0.0, tx],
            [sz,   cz, 0.0, ty],
            [0.0, 0.0, 1.0, tz],
            [0.0, 0.0, 0.0, 1.0],
        ], dtype=np.float64)

    def apply_pose(self):
        if not self.actors or self.base_clip is None:
            return
        clip, t_eval, loop_flag = self._active_clip_and_time()
        if clip is None:
            return
        try:
            skin_mats = clip.evaluate_joint_matrices(t_eval, loop=loop_flag)
            if len(clip.parts) == len(self.meshes):
                for idx, poly in enumerate(self.meshes):
                    new_pts = clip.compute_game_vertices(
                        idx, skin_mats, extra_scale=self.scale, clip_ref=self.base_clip
                    )
                    poly.points = new_pts
        except Exception:
            pass

        M_world = self._mat4_z(self.pos_xyz[0], self.pos_xyz[1], self.pos_xyz[2], self.yaw_deg)
        for act in self.actors:
            act.user_matrix = M_world


class NiceShotCutInOverlay(QWidget):
    """인게임 캐릭터 컷인 및 로고(잘 쳤을 때 ingame_logo3 / 못 쳤을 때 ingame_logo1 등) 반투명 연출"""

    def __init__(self, parent: QWidget, images_dir: str):
        super().__init__(parent)
        self.images_dir = images_dir
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.NoFocus)

        self.lbl_char = QLabel(self)
        self.lbl_char.setAttribute(Qt.WA_TranslucentBackground, True)
        self.lbl_char.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl_char.setStyleSheet("background: transparent; border: none;")

        self.lbl_logo = QLabel(self)
        self.lbl_logo.setAttribute(Qt.WA_TranslucentBackground, True)
        self.lbl_logo.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl_logo.setStyleSheet("background: transparent; border: none;")

        self._opacity_fx = QGraphicsOpacityEffect(self)
        self._opacity_fx.setOpacity(0.0)
        self.setGraphicsEffect(self._opacity_fx)

        self._fade_anim = QPropertyAnimation(self._opacity_fx, b"opacity", self)
        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.timeout.connect(self._start_fade_out)

        self._pix_cache: Dict[Tuple[str, int], QPixmap] = {}
        self.hide()

    def _resolve_image_file(self, fname: str) -> str:
        direct = os.path.join(self.images_dir, fname)
        if os.path.isfile(direct):
            return direct
        stem, _ = os.path.splitext(fname)
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            cand = os.path.join(self.images_dir, stem + ext)
            if os.path.isfile(cand):
                return cand
        return ""

    def _load_transparent_pixmap(self, fname: str, target_w: int) -> QPixmap:
        key = (fname, target_w)
        if key in self._pix_cache:
            return self._pix_cache[key]
        fpath = self._resolve_image_file(fname)
        if not fpath:
            return QPixmap()

        img = cv2.imread(fpath, cv2.IMREAD_UNCHANGED)
        if img is None or img.size == 0:
            return QPixmap()

        h, w = img.shape[:2]
        sc = target_w / float(max(w, 1))
        nw, nh = max(1, int(round(w * sc))), max(1, int(round(h * sc)))
        resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)

        if resized.ndim == 3 and resized.shape[2] == 4:
            rgba = np.ascontiguousarray(cv2.cvtColor(resized, cv2.COLOR_BGRA2RGBA))
            pm = QPixmap.fromImage(QImage(rgba.data, nw, nh, nw * 4, QImage.Format_RGBA8888).copy())
        else:
            rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
            gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
            bright = (gray >= 236).astype(np.uint8) * 255
            ff = np.zeros((nh + 2, nw + 2), dtype=np.uint8)
            for sx in range(0, nw, max(1, nw // 16)):
                if bright[0, sx] == 255 and ff[1, sx + 1] == 0:
                    cv2.floodFill(bright, ff, (sx, 0), 128, loDiff=0, hiDiff=0, flags=4 | (255 << 8))
                if bright[nh - 1, sx] == 255 and ff[nh, sx + 1] == 0:
                    cv2.floodFill(bright, ff, (sx, nh - 1), 128, loDiff=0, hiDiff=0, flags=4 | (255 << 8))
            outer = ff[1:-1, 1:-1] == 255
            alpha = np.full((nh, nw, 1), 255, dtype=np.uint8)
            if 0.05 <= (float(np.count_nonzero(outer)) / float(nw * nh)) <= 0.85:
                alpha[outer] = 0
            rgba = np.ascontiguousarray(np.dstack([rgb, alpha]))
            pm = QPixmap.fromImage(QImage(rgba.data, nw, nh, nw * 4, QImage.Format_RGBA8888).copy())

        self._pix_cache[key] = pm
        return pm

    def show_cutin(self, event_kind: str = "gate", is_karina: bool = False, char_key: str = None):
        """event_kind: 'gate' | 'pole' | 'power' | 'miss' — 1.7초 후 자동 페이드아웃 (비블로킹)"""
        parent = self.parentWidget()
        if parent is None:
            return
        pw, ph = max(320, parent.width()), max(240, parent.height())
        self.setGeometry(0, 0, pw, ph)

        ck = str(char_key or ("karina" if is_karina else "kim")).lower()

        if ck == "lee":
            is_good = event_kind in ("gate", "pole", "power")
            logo_cands = ("ingame_logo3", "ingame_logo") if is_good else ("ingame_logo1", "ingame_logo")
            char_cands = ("ingame_boss_lee", "boss_lee")
        elif ck == "karina":
            if event_kind == "miss":
                return
            logo_map = {
                "gate": ("ingame_logo1", "ingame_logo"),
                "pole": ("ingame_logo2", "ingame_logo"),
                "power": ("ingame_logo", "ingame_logo1"),
            }
            logo_cands = logo_map.get(event_kind, ("ingame_logo",))
            char_cands = ("ingame_sanka1", "ingame_sanka") if event_kind == "pole" else ("ingame_sanka", "ingame_sanka1")
        else:
            if event_kind == "miss":
                return
            logo_map = {
                "gate": ("ingame_logo1", "ingame_logo"),
                "pole": ("ingame_logo2", "ingame_logo"),
                "power": ("ingame_logo", "ingame_logo1"),
            }
            logo_cands = logo_map.get(event_kind, ("ingame_logo",))
            char_cands = ()

        logo_pm = QPixmap()
        logo_w = int(np.clip(pw * 0.34, 240, 440))
        for lf in logo_cands:
            logo_pm = self._load_transparent_pixmap(lf, logo_w)
            if not logo_pm.isNull():
                break

        char_pm = QPixmap()
        char_w = int(np.clip(pw * 0.27, 200, 360))
        for cf in char_cands:
            char_pm = self._load_transparent_pixmap(cf, char_w)
            if not char_pm.isNull():
                break

        if not char_pm.isNull():
            self.lbl_char.setPixmap(char_pm)
            self.lbl_char.resize(char_pm.size())
            cx = max(18, int(pw * 0.04))
            cy = max(48, (ph - char_pm.height()) // 2)
            self.lbl_char.move(cx, cy)
            self.lbl_char.show()
        else:
            self.lbl_char.hide()

        if not logo_pm.isNull():
            self.lbl_logo.setPixmap(logo_pm)
            self.lbl_logo.resize(logo_pm.size())
            lx = (pw - logo_pm.width()) // 2 + (70 if not char_pm.isNull() else 0)
            ly = max(56, int(ph * 0.16))
            self.lbl_logo.move(max(16, min(lx, pw - logo_pm.width() - 16)), ly)
            self.lbl_logo.show()
        else:
            self.lbl_logo.hide()

        self._hold_timer.stop()
        self._fade_anim.stop()
        try:
            self._fade_anim.finished.disconnect()
        except Exception:
            pass

        self.show()
        self.raise_()
        self._fade_anim.setDuration(220)
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(0.96)
        self._fade_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._fade_anim.start()
        self._hold_timer.start(1450)  # 총 ~1.7초 노출 후 자동 페이드아웃

    def _start_fade_out(self):
        self._fade_anim.stop()
        try:
            self._fade_anim.finished.disconnect()
        except Exception:
            pass
        self._fade_anim.setDuration(320)
        self._fade_anim.setStartValue(self._opacity_fx.opacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.setEasingCurve(QEasingCurve.InCubic)
        self._fade_anim.finished.connect(self.hide)
        self._fade_anim.start()