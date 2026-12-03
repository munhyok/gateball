import unittest
from sim_journal import Journal,panel_geometry
from sim_engine import DEFAULT_BALL,DEFAULT_GATES,DEFAULT_POLE,plan_shot

class Tests(unittest.TestCase):
    def setUp(self):
        self.j=Journal(); self.s=plan_shot(DEFAULT_BALL,DEFAULT_GATES,1,DEFAULT_POLE)
    def plan(self): self.j.planned(1,DEFAULT_BALL,DEFAULT_GATES,DEFAULT_POLE,self.s)
    def test_plan_from_real_values(self):
        self.plan(); self.assertEqual(self.j.latest['angle'],self.s['angle']); self.assertIn(f'{self.s["power"]:.1f}%',self.j.chat[-1]); self.assertIn('geometry_check=PASS',self.j.debug[-1])
    def test_answer(self):
        self.plan(); self.j.answer('왜 이렇게 쳤어?'); self.assertIn(f'{self.s["angle"]:.2f}°',self.j.chat[-1])
    def test_no_plan(self):
        self.j.answer('각도?'); self.assertIn('아직',self.j.chat[-1])
    def test_unknown(self):
        self.j.answer('오늘 날씨'); self.assertIn('GPT는 연결하지',self.j.chat[-1])
    def test_actual_result(self):
        self.plan(); self.j.settled(1,DEFAULT_BALL,self.s['end'],0,1,2,1); self.assertEqual(self.j.score,1); self.assertEqual(self.j.last_result['error'],0); self.assertIn('1점 획득',self.j.chat[-1]); self.j.answer('직전 결과'); self.assertIn('1/5',self.j.chat[-1])
    def test_nonzero_error(self):
        self.plan(); x,y=self.s['end']; self.j.settled(1,DEFAULT_BALL,(x+2,y),0,0,1,1); self.assertAlmostEqual(self.j.last_result['error'],2); self.j.answer('오차'); self.assertIn('2.000 mm',self.j.chat[-1])
    def test_zero_score(self):
        self.plan(); self.j.settled(1,DEFAULT_BALL,self.s['end'],0,0,1,1); self.assertIn('득점 없음',self.j.chat[-1])
    def test_block_duplicate(self):
        self.j.blocked('유효한 경로 없음'); n=len(self.j.debug); self.j.blocked('유효한 경로 없음'); self.assertEqual(len(self.j.debug),n); self.j.answer('상태'); self.assertIn('유효한 경로 없음',self.j.chat[-1])
    def test_finish_and_reset(self):
        self.plan(); self.j.finish(6); self.assertIn('6타',self.j.chat[-1]); self.j.reset(); self.assertIsNone(self.j.latest); self.assertEqual(self.j.score,0); self.assertEqual(len(self.j.debug),1)
    def test_phase_log(self):
        self.j.transition('SWINGING',1,1); self.assertEqual(self.j.strokes,1); self.assertIn('SWINGING',self.j.debug[-1])
    def test_history_bounded(self):
        for i in range(500): self.j.answer('상태'); self.j.transition('SWINGING',i,i)
        self.assertEqual(len(self.j.chat),200); self.assertEqual(len(self.j.debug),300)
    def test_geometry(self):
        for w,h in [(960,600),(1280,720),(1600,900),(1920,1080)]:
            chat,dbg=panel_geometry(w,h,35,42,h-230,w-14)
            self.assertIsNotNone(chat); self.assertIsNotNone(dbg)
            self.assertLessEqual(dbg[0]+dbg[2],chat[0]); self.assertLessEqual(chat[1]+chat[3],h-230); self.assertGreaterEqual(chat[1],52)
    def test_small_geometry(self):
        self.assertEqual(panel_geometry(200,100,20,40,70,185),(None,None))

    def test_custom_size(self):
        c,d=panel_geometry(1280,720,35,42,490,1266,(480,530))
        self.assertEqual(d,(12,54,480,530)); self.assertLess(d[0]+d[2],c[0])
    def test_resize_limits(self):
        c,d=panel_geometry(960,600,35,42,370,946,(9000,9000))
        self.assertLessEqual(d[0]+d[2]+48,c[0]); self.assertLessEqual(d[1]+d[3],562)
        _,d=panel_geometry(960,600,35,42,370,946,(-100,-100))
        self.assertEqual(d[2:],(220,132))
    def test_minimized(self):
        args=(1280,720,35,42,490,1266)
        c,d=panel_geometry(*args,(480,530)); c2,d2=panel_geometry(*args,(480,530),True)
        self.assertEqual(c,c2); self.assertEqual(d2,(12,54,480,42))
        self.assertEqual(panel_geometry(*args,(480,530)),(c,d))
    def test_resolution_clamps_and_restores(self):
        args=(1920,1080,35,42,850,1906); size=(850,850)
        _,full=panel_geometry(*args,size)
        _,small=panel_geometry(960,600,35,42,370,946,size)
        self.assertLess(small[2],full[2]); self.assertLess(small[3],full[3]); self.assertEqual(panel_geometry(*args,size)[1],full)
    def test_hidden_and_minimized_history(self):
        self.plan(); self.j.transition('SWINGING',1,1)
        panel_geometry(1280,720,35,42,490,1266,(330,425),True)
        self.j.transition('BALL_ROLLING',1,1)
        self.assertIn('SWINGING',self.j.debug[-2]); self.assertIn('BALL_ROLLING',self.j.debug[-1])
    def test_chat_unchanged(self):
        args=(1280,720,35,42,490,1266)
        self.assertEqual(panel_geometry(*args)[0],panel_geometry(*args,(600,600),True)[0])

if __name__=='__main__': unittest.main(verbosity=2)
