"""Existing Agent with PC-only event admission. No second TTS process."""
import os,json
import rclpy
from rclpy.executors import MultiThreadedExecutor
from gateball_agent.main import GateballAgentNode
class PCAgent(GateballAgentNode):
    def handle_game_event(self,msg):
        try:p=json.loads(msg.data)
        except (ValueError,TypeError):return
        if not isinstance(p,dict) or p.get('pc_simulation') is not True or not str(p.get('game_id','')).startswith('pc_') or p.get('speak') is not True:return
        with self._barge_lock:
            if self._barge_active() or self._speak_queue.qsize()>=4:return
            super().handle_game_event(msg)
if __name__=='__main__':
    if os.environ.get('MONGO_DB_NAME')!='gateball_pc_test' or os.environ.get('ROS_DOMAIN_ID')!='60':raise SystemExit('PC only')
    rclpy.init();node=PCAgent();executor=MultiThreadedExecutor(num_threads=3);executor.add_node(node)
    try:executor.spin()
    except KeyboardInterrupt:pass
    finally:
        node.shutdown();executor.shutdown();node.destroy_node()
        if rclpy.ok():rclpy.shutdown()
