import ast,unittest,math,sys,types
from pathlib import Path
import runner
from pc_records import decision
HERE=Path(__file__).resolve().parent
PLAN=dict(angle=77.91,power=46.3,distance=184.,start=(-120.,-120.),end=(-81.44,60.03),stage=1,reason='direct_gate_crossing')
class Tests(unittest.TestCase):
    def test_record(self):
        d=decision('pc_test',1,PLAN);self.assertEqual(d['calculated_action']['aim_deg'],77.91);self.assertEqual(d['data_kind'],'PC_SIMULATION');self.assertTrue(d['calculated_action']['geometry_preview']['preview_only']);self.assertIsNone(d['calculated_action']['is_reach_valid'])
    def test_real_id_rejected(self):
        with self.assertRaises(ValueError):decision('real',1,PLAN)
    def test_invalid(self):
        for kw in ({'angle':math.nan},{'power':101},{'stage':5},{'end':(226,0)},{'reason':'bad'}):
            with self.assertRaises(ValueError):decision('pc_test',1,dict(PLAN,**kw))
    def test_only_pc_nodes(self):
        self.assertEqual([k for k,_ in runner.commands(Path('/tmp'),'gui','agent')],['db','agent','gui']);self.assertNotIn('motion_control_node',str(runner.commands(Path('/tmp'),'gui','agent')))
    def test_topics(self):
        self.assertTrue(all(v.startswith('/self_test/') for v in runner.GUI_MAP.values()));self.assertIn('/self_test/agent/ask',runner.AGENT_MAP.values());self.assertNotIn('ai_strategy_node',runner.NODES)
    def test_db_separate(self):
        s=(HERE/'runner.py').read_text();self.assertIn("MONGO_DB_NAME='gateball_pc_test'",s);self.assertIn("GATEBALL_SELF_SYNC_MOCK='0'",s)
    def test_no_command_publish(self):
        t=ast.parse((HERE/'pc_gui.py').read_text());attrs={n.attr for n in ast.walk(t) if isinstance(n,ast.Attribute)};self.assertFalse(attrs&{'send_shot_command','publish_gesture_swing','publish_align_request','publish_recover_home'});self.assertIn('publish_field_scan',attrs)
    def test_single_voice_path(self):
        t=ast.parse((HERE/'pc_gui.py').read_text());c=next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name=='SilentLocalSpeech');self.assertIsInstance(next(n for n in c.body if isinstance(n,ast.FunctionDef) and n.name=='add').body[0],ast.Pass)
    def test_voice_admission(self):
        s=(HERE/'pc_agent.py').read_text();self.assertIn('_barge_active()',s);self.assertIn('pc_simulation',s)
    def test_compile(self):
        for p in HERE.glob('*.py'):compile(p.read_text(),str(p),'exec')
if __name__=='__main__':unittest.main(verbosity=2)
