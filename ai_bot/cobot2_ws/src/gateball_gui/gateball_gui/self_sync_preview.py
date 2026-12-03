"""AI_SOLO step 9A: isolated, synthetic motion lifecycle. No robot control.
Run as python -m gateball_gui.self_sync_preview (requires ROS only for main()).
"""
import hashlib
import json
import math
import time

STATE_TOPIC = '/self_test/game/state'
PLAN_TOPIC = '/self_test/strategy_commentary'
STATUS_TOPIC = '/self_test/robot_sync_preview'
STAGES = ('ACCEPTED', 'APPROACHING', 'ALIGNED', 'IMPACT_MOCK', 'RETURNING', 'RETURNED')
# Synthetic durations only; these are not robot timing or commands.
DELAYS = (0.0, 0.3, 1.0, 1.5, 1.8, 2.6)
TEXT = dict(zip(STAGES, ('전략 접수', '접근 중', '정렬 완료', '모의 타격 신호', '복귀 중', '모의 복귀 완료')))
TEXT['ABORTED'] = '모의 동작 중단'
STATE_TTL = 2.5
EVENT_TTL = 2.0
PLAN_TTL = 12.0


def state_key(msg):
    if (msg.game_mode == 'AI_SOLO' and msg.status == 'PLAYING'
            and msg.current_player_type == 'AI_BOT' and msg.current_player_id == 'bot_m0609'
            and isinstance(msg.game_id, str) and 0 < len(msg.game_id) <= 128
            and type(msg.turn_number) is int and msg.turn_number > 0):
        return msg.game_id, msg.turn_number
    return None


def _decode(raw):
    if not isinstance(raw, str) or len(raw) > 4096:
        return None
    try:
        p = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None
    return p if isinstance(p, dict) else None


def _finite(v):
    try:
        return type(v) in (int, float) and math.isfinite(v)
    except OverflowError:
        return False


def _key(p):
    gid, turn = p.get('game_id'), p.get('turn_number')
    if not isinstance(gid, str) or not 0 < len(gid) <= 128 or type(turn) is not int or turn < 1:
        return None
    return gid, turn


def _shot_id(key, stamp):
    return hashlib.sha256(json.dumps([*key, float(stamp)], separators=(',', ':')).encode()).hexdigest()[:32]


def parse_plan(raw, wall):
    p = _decode(raw)
    if not p or p.get('kind') != 'AI_SOLO_PREVIEW' or p.get('player_id') != 'bot_m0609':
        return None
    k = _key(p)
    stamp, aim, power = (p.get(n) for n in ('timestamp', 'aim_deg', 'power_percent'))
    if k is None or not all(_finite(v) for v in (stamp, aim, power)):
        return None
    if not (-1 <= wall-stamp <= PLAN_TTL and -360 <= aim <= 360 and 0 <= power <= 100):
        return None
    if p.get('reason') not in ('direct_gate_crossing', 'prepare_gate_entry', 'goal_pole_preview'):
        return None
    return k, float(stamp), _shot_id(k, stamp)


def parse_event(raw, wall):
    p = _decode(raw)
    if not p or p.get('kind') != 'AI_SOLO_SYNC_MOCK' or p.get('mock') is not True:
        return None
    key = _key(p)
    stamp, plan_stamp, seq, phase = (p.get(n) for n in ('timestamp', 'plan_stamp', 'seq', 'phase'))
    if key is None or not all(_finite(v) for v in (stamp, plan_stamp)) or type(seq) is not int:
        return None
    if not (-1 <= wall-stamp <= EVENT_TTL and -1 <= stamp-plan_stamp <= PLAN_TTL+5):
        return None
    if p.get('shot_id') != _shot_id(key, plan_stamp):
        return None
    if phase == 'ABORTED':
        if not 1 <= seq <= len(STAGES): return None
    elif not (0 <= seq < len(STAGES) and phase == STAGES[seq]):
        return None
    return key, p['shot_id'], seq, phase


class MockMotion:
    """No I/O. Caller supplies clock; at most one phase per tick."""
    def __init__(self):
        self.key = None
        self.received = -1e9
        self.active = None
        self.seen = set()  # process lifetime, no real commands

    def set_state(self, key, mono):
        self.key, self.received = key, mono

    def fresh(self, mono):
        return self.key is not None and 0 <= mono-self.received <= STATE_TTL

    def start(self, raw, wall, mono):
        plan = parse_plan(raw, wall)
        if not plan or self.active or not self.fresh(mono) or plan[0] != self.key or plan[0] in self.seen:
            return None
        key, stamp, sid = plan
        self.seen.add(key)
        self.active = (key, stamp, sid, mono, 0)
        return self._event(wall, 'ACCEPTED', 0)

    def _event(self, wall, phase, seq):
        key, stamp, sid, _, _ = self.active
        return dict(kind='AI_SOLO_SYNC_MOCK', mock=True, game_id=key[0], turn_number=key[1],
                    shot_id=sid, plan_stamp=stamp, timestamp=wall, seq=seq, phase=phase)

    def tick(self, wall, mono):
        if self.active is None:
            return None
        key, stamp, sid, start, seq = self.active
        if not self.fresh(mono) or key != self.key or not 0 <= mono-start <= 5.0:
            event = self._event(wall, 'ABORTED', seq+1)
            self.active = None
            return event
        nxt = seq+1
        if mono-start < DELAYS[nxt]:
            return None
        event = self._event(wall, STAGES[nxt], nxt)
        self.active = None if nxt == len(STAGES)-1 else (key, stamp, sid, start, nxt)
        return event


class PreviewReceiver:
    """GUI-side order/identity check. Never advances actual game state."""
    def __init__(self):
        self.key = None
        self.active = None
        self.done = set()
        self.last = 0.0

    def update_context(self, key):
        if key != self.key:
            if self.active is not None:
                self.done.add(self.key)
            self.key, self.active = key, None

    def receive(self, raw, key, wall, mono):
        self.update_context(key)
        event = parse_event(raw, wall)
        if key is None or not event or event[0] != key or key in self.done:
            return None
        _, sid, seq, phase = event
        if self.active is None:
            if seq != 0 or phase != 'ACCEPTED':
                return None
        elif sid != self.active[0] or seq != self.active[1]+1:
            return None
        if phase in ('ABORTED', 'RETURNED'):
            self.active = None
            self.done.add(key)
        else:
            self.active = (sid, seq)
        self.last = mono
        return phase

    def tick(self, key, mono):
        self.update_context(key)
        if self.active is not None and not 0 <= mono-self.last <= STATE_TTL:
            self.active = None
            self.done.add(key)
            return 'ABORTED'
        return None


def main():
    import rclpy
    from rclpy.node import Node
    from gateball_msgs.msg import GameState
    from std_msgs.msg import String

    class MockNode(Node):
        def __init__(self):
            super().__init__('gateball_self_sync_mock')
            self.machine = MockMotion()
            self.out = self.create_publisher(String, STATUS_TOPIC, 10)
            self.state = self.create_subscription(GameState, STATE_TOPIC, self.on_state, 10)
            self.plan = self.create_subscription(String, PLAN_TOPIC, self.on_plan, 10)
            if (self.out.topic_name, self.state.topic_name, self.plan.topic_name) != (STATUS_TOPIC, STATE_TOPIC, PLAN_TOPIC):
                raise RuntimeError('Mock sync requires exact isolated topics')
            self.timer = self.create_timer(0.1, self.on_tick)
            self.get_logger().info('MOCK ONLY: no motion command, no scoring; start a new test game after all nodes are ready')

        def emit(self, event):
            if event is not None:
                m = String(); m.data = json.dumps(event, allow_nan=False)
                self.out.publish(m)
                self.get_logger().info(f"MOCK {event['game_id']} turn={event['turn_number']} {event['phase']}")

        def on_state(self, msg):
            self.machine.set_state(state_key(msg), time.monotonic())
            self.on_tick()

        def on_plan(self, msg):
            self.emit(self.machine.start(msg.data, time.time(), time.monotonic()))

        def on_tick(self):
            self.emit(self.machine.tick(time.time(), time.monotonic()))

    rclpy.init()
    node = None
    try:
        node = MockNode()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
