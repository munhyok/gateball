class GoatGrazingRig:
    """몸통·머리·4개 다리(.ply) 계층 변환으로 풀 뜯는 모션을 수행하는 다관절 염소 리그"""

    def __init__(self, base_dir: str, pos_xy=(0.0, 0.0), z_mm: float = 0.0, yaw_deg: float = 0.0, scale: float = 2.2, phase: float = 0.0):
        self.base_dir = base_dir
        self.pos_xy = (float(pos_xy[0]), float(pos_xy[1]))
        self.z_mm = float(z_mm)
        self.yaw_deg = float(yaw_deg)
        self.scale = float(scale)
        self.phase = float(phase)
        self.actors = {}
        self.meshes = {}
        for part in ("body", "head", "leg_fl", "leg_fr", "leg_rl", "leg_rr"):
            src_name = "goat_leg.ply" if part.startswith("leg_") else f"goat_{part}.ply"
            p_path = os.path.join(self.base_dir, src_name)
            if os.path.exists(p_path):
                m = pv.read(p_path)
                if abs(self.scale - 1.0) > 1e-4:
                    m.scale([self.scale, self.scale, self.scale], inplace=True)
                self.meshes[part] = m

    def add_to_plotter(self, plotter: QtInteractor, prefix: str):
        self.actors = {}
        for part, mesh in self.meshes.items():
            s_col = "RGBA" if "RGBA" in mesh.point_data else "RGB"
            self.actors[part] = plotter.add_mesh(
                mesh, scalars=s_col, rgb=True, smooth_shading=False, specular=0.15, name=f"{prefix}_{part}", render=False
            )
        self.apply_pose()

    def step(self, dt: float = 0.04):
        self.phase += dt * 2.4
        self.apply_pose()

    def apply_pose(self):
        if not self.actors:
            return
        sc = self.scale
        gx, gy = self.pos_xy
        # 다리 길이(12.0 * sc) + 몸통 중심 높이(8.0 * sc) 기준으로 발굽이 지면에 닿도록 설정
        body_z = self.z_mm + (12.0 + 8.0) * sc
        graze_bob = 1.6 * np.sin(self.phase)
        head_pitch = -22.0 + 20.0 * np.sin(self.phase)  # 고개를 숙여 풀을 뜯고 살짝 드는 동작

        m_root = Papa64CharacterRig._mat4(gx, gy, body_z + graze_bob * 0.35 * sc, 0.0, 0.0, self.yaw_deg)
        m_head = m_root @ Papa64CharacterRig._mat4(0.0, 12.5 * sc, 3.0 * sc, head_pitch, 0.0, 4.0 * np.sin(self.phase * 0.5))

        leg_swing = 6.0 * np.sin(self.phase)
        leg_offsets = {
            "leg_fl": (-5.8 * sc, 8.2 * sc, -6.5 * sc, (leg_swing, 0.0, 0.0)),
            "leg_fr": (5.8 * sc, 8.2 * sc, -6.5 * sc, (-leg_swing, 0.0, 0.0)),
            "leg_rl": (-5.8 * sc, -8.2 * sc, -6.5 * sc, (-leg_swing * 0.7, 0.0, 0.0)),
            "leg_rr": (5.8 * sc, -8.2 * sc, -6.5 * sc, (leg_swing * 0.7, 0.0, 0.0)),
        }

        if "body" in self.actors:
            self.actors["body"].user_matrix = m_root
        if "head" in self.actors:
            self.actors["head"].user_matrix = m_head
        for part, (lx, ly, lz, rot) in leg_offsets.items():
            if part in self.actors:
                self.actors[part].user_matrix = m_root @ Papa64CharacterRig._mat4(lx, ly, lz, *rot)