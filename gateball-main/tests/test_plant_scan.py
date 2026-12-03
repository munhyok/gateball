"""Headless tests: numpy + cv2 only. Qt, model and renderer dependencies are mocked
where stated. These tests do NOT establish live-camera/YOLO/VTK/robot accuracy.
"""
from pathlib import Path
from dataclasses import replace
import ast
import copy
import importlib.util
import json
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "gameqt" / "pys"))
import cv2
import numpy as np
from plant_scan_core import (
    MAP_PX, ScanConfig, aggregate_detections, annotate_top_view, calibration_signature,
    clip_polygon, load_config, map_to_mm, mm_to_map, normalize_detection,
    polygon_mask, resolve_model_path, save_scan, validate_corners,
)
from swing_check_seg import make_homography, warp_points, SegDetector, build_masks, check_shot


def rect(name="tree", cx=225., cy=225., size=20., conf=.9):
    r = size / 2
    return {"name": name, "conf": conf,
            "poly": np.array([[cx-r,cy-r],[cx+r,cy-r],[cx+r,cy+r],[cx-r,cy+r]], np.float32)}


class GeometryTests(unittest.TestCase):
    def test_map_center(self):
        np.testing.assert_allclose(map_to_mm([[225,225]]), [[0,0]])

    def test_y_axis(self):
        np.testing.assert_allclose(map_to_mm([[0,0],[450,450]]), [[-225,225],[225,-225]])

    def test_round_trip(self):
        points = np.array([[-150,150],[33,-47],[225,-225]], float)
        np.testing.assert_allclose(map_to_mm(mm_to_map(points)), points)

    def test_shared_homography_matches_existing_480px_game(self):
        corners = np.float32([[80,50],[565,70],[590,440],[45,425]])
        probes = np.float32([[200,200],[340,230],[450,330]])
        p450 = warp_points(make_homography(corners), probes)
        h480 = cv2.getPerspectiveTransform(corners, np.float32([[0,0],[480,0],[480,480],[0,480]]))
        p480 = warp_points(h480, probes)
        game_mm = np.column_stack((p480[:,0]*450/480-225,225-p480[:,1]*450/480))
        np.testing.assert_allclose(map_to_mm(p450), game_mm, atol=3e-5)

    def test_calibration_valid(self):
        corners = [[20,20],[620,20],[620,460],[20,460]]
        self.assertEqual(validate_corners(corners, (480,640,3)).shape, (4,2))

    def test_invalid_calibrations_rejected(self):
        cases = [[], [[0,0]]*4, [[0,0],[100,100],[100,0],[0,100]],
                 [[0,0],[0,100],[100,100],[100,0]],
                 [[0,0],[800,0],[800,480],[0,480]],
                 [[0,0],[np.nan,0],[100,100],[0,100]]]
        for pts in cases:
            with self.subTest(pts=pts), self.assertRaises(ValueError):
                validate_corners(pts, (480,640,3))

    def test_signature_detects_swap_shape_and_camera_change(self):
        c = [[0,0],[100,0],[100,100],[0,100]]
        a = calibration_signature(c, (480,640,3), False, "video0")
        for shape, swap, tag in [((480,640,3),True,"video0"), ((720,1280,3),False,"video0"),
                                  ((480,640,3),False,"video2")]:
            self.assertNotEqual(a, calibration_signature(c, shape, swap, tag))

    def test_outside_polygon_dropped(self):
        p = clip_polygon([[-30,-30],[-10,-30],[-10,-10],[-30,-10]])
        self.assertEqual(len(p),0)
        self.assertEqual(cv2.countNonZero(polygon_mask(p)),0)

    def test_partly_outside_polygon_clipped(self):
        p = clip_polygon([[-10,10],[10,10],[10,30],[-10,30]])
        self.assertAlmostEqual(cv2.contourArea(p),200.)
        self.assertTrue(np.all(p[:,0]>=0))

    def test_far_large_polygon_clipped(self):
        p = clip_polygon([[-1e5,-1e5],[1e5,-1e5],[1e5,1e5],[-1e5,1e5]])
        self.assertAlmostEqual(cv2.contourArea(p),450**2)
        self.assertEqual(cv2.countNonZero(polygon_mask(p)),450**2)

    def test_nonfinite_polygon_dropped(self):
        self.assertEqual(len(clip_polygon([[np.nan,0],[1,1],[0,1]])),0)

    def test_normalized_positions_and_display_height(self):
        obj = normalize_detection(rect(cx=325,cy=125), ScanConfig())
        np.testing.assert_allclose(obj['centroid_mm'],[100,100])
        self.assertEqual(obj['display_height_mm'],55.)
        self.assertEqual(obj['height_source'],'configured_visual_proxy')

    def test_small_wrong_class_low_confidence_filtered(self):
        for raw in [rect(size=1),rect(name='gate'),rect(conf=.49),rect(conf=float('nan'))]:
            self.assertIsNone(normalize_detection(raw,ScanConfig()))

    def test_original_swing_mask_compatibility(self):
        cfg=ScanConfig(scan_frames=1,min_observations=1)
        obj=aggregate_detections([[rect(cx=210,cy=225)]],cfg)['objects'][0]
        mask=build_masks([{'name':obj['name'],'poly':np.array(obj['polygon_map_px'])}])
        self.assertFalse(check_shot((0,0),0,mask)['ok'])
        self.assertTrue(check_shot((120,120),0,mask)['ok'])


class AggregationTests(unittest.TestCase):
    def test_three_observations_become_one_object(self):
        r=aggregate_detections([[rect(cx=x)] for x in [225,226,224]],ScanConfig())
        self.assertEqual(r['counts'],{'tree':1,'rock':0})
        self.assertEqual(r['objects'][0]['observed_frames'],3)

    def test_single_observation_is_reported_as_unstable(self):
        r=aggregate_detections([[rect()],[],[]],ScanConfig())
        self.assertEqual(r['counts']['tree'],0)
        self.assertEqual(len(r['unstable_objects']),1)

    def test_nearby_same_class_objects_stay_separate(self):
        det=[rect(cx=220,size=30),rect(cx=240,size=30)]
        r=aggregate_detections([det,det,det],ScanConfig())
        self.assertEqual(r['counts']['tree'],2)
        self.assertEqual({o['observed_frames'] for o in r['objects']},{3})

    def test_overlapping_different_classes_do_not_merge(self):
        det=[rect(),rect(name='rock')]
        r=aggregate_detections([det]*3,ScanConfig())
        self.assertEqual(r['counts'],{'tree':1,'rock':1})

    def test_same_frame_duplicates_cannot_make_temporal_confirmation(self):
        r=aggregate_detections([[rect(),rect()],[],[]],ScanConfig())
        self.assertEqual(len(r['objects']),0)
        self.assertEqual(len(r['unstable_objects']),2)

    def test_empty_successful_scan_is_distinct_from_error(self):
        r=aggregate_detections([[],[],[]],ScanConfig())
        self.assertEqual(r['objects'],[])
        self.assertEqual(r['captured_frames'],3)

    def test_highest_confidence_polygon_kept(self):
        r=aggregate_detections([[rect(conf=.6,cx=225)], [rect(conf=.95,cx=226)], [rect(conf=.8,cx=224)]],ScanConfig())
        self.assertEqual(r['objects'][0]['confidence'],.95)
        self.assertAlmostEqual(r['objects'][0]['centroid_mm'][0],1.)

    def test_invalid_frame_count_is_error(self):
        with self.assertRaises(ValueError):
            aggregate_detections([[]],ScanConfig())

    def test_preview_does_not_mutate_source(self):
        r=aggregate_detections([[rect()]]*3,ScanConfig())
        image=np.zeros((450,450,3),np.uint8)
        preview=annotate_top_view(image,r['objects'])
        self.assertEqual(image.sum(),0)
        self.assertGreater(preview.sum(),0)


class ConfigAndPersistenceTests(unittest.TestCase):
    def test_defaults_validate(self):
        self.assertIsInstance(ScanConfig().validate(),ScanConfig)

    def test_invalid_config_values_rejected(self):
        for field,value in [('confidence',0),('confidence',float('nan')),('scan_frames',0),
                            ('scan_frames',3.0),('min_observations',4),('match_iou',0),
                            ('min_area_mm2',0),('imgsz',641),('tree_display_height_mm',-1),
                            ('capture_timeout_s',.1),('show_labels','false')]:
            with self.subTest(field=field,value=value),self.assertRaises(ValueError):
                replace(ScanConfig(),**{field:value}).validate()

    def test_relative_model_path(self):
        p=resolve_model_path('/tmp/test_gameqt',ScanConfig())
        self.assertEqual(p,Path('/tmp/test_gameqt/models/best_seg.pt'))

    def test_unknown_configuration_key_is_error(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'jsons';p.mkdir()
            (p/'plant_scan_config.json').write_text('{"confidnce":0.4}')
            with self.assertRaises(ValueError):load_config(d)

    def test_saved_json_roundtrip_and_empty_replacement(self):
        with tempfile.TemporaryDirectory() as d:
            cfg=ScanConfig()
            p=Path(d)/'locked_plants.json'
            r=aggregate_detections([[rect()]]*3,cfg)
            save_scan(p,r,{'source':'test'},cfg)
            payload=json.loads(p.read_text())
            self.assertEqual(payload['objects'][0]['name'],'tree')
            self.assertFalse(payload['all_objects_detected_guarantee'])
            save_scan(p,aggregate_detections([[],[],[]],cfg),{'source':'test'},cfg)
            self.assertEqual(json.loads(p.read_text())['objects'],[])
            self.assertEqual(len(list(Path(d).glob('*.tmp'))),0)

    def test_failed_atomic_save_preserves_previous_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'locked_plants.json';p.write_text('previous')
            r=aggregate_detections([[],[],[]],ScanConfig())
            with self.assertRaises(ValueError):
                save_scan(p,r,{'bad':float('nan')},ScanConfig())
            self.assertEqual(p.read_text(),'previous')
            self.assertEqual(len(list(Path(d).glob('*.tmp'))),0)


class FakeTensor:
    def __init__(self,a):self.a=np.array(a)
    def cpu(self):return self
    def numpy(self):return self.a


class AdapterTests(unittest.TestCase):
    def fake_yolo(self,task='segment',names=None,empty=False):
        names={0:'rock',1:'tree',2:'ball'} if names is None else names
        class Model:
            def __init__(self,*args,**kwargs):
                self.task=task;self.names=names;self.kwargs={}
            def __call__(self,frame,**kwargs):
                self.kwargs=kwargs
                if empty:return [types.SimpleNamespace(masks=None)]
                return [types.SimpleNamespace(
                    masks=types.SimpleNamespace(xy=[rect()['poly']]*3),
                    boxes=types.SimpleNamespace(cls=FakeTensor([0,1,2]),conf=FakeTensor([.9,.8,.9])))]
        return types.SimpleNamespace(YOLO=Model)

    def test_real_adapter_filters_classes_and_uses_homography(self):
        with tempfile.NamedTemporaryFile(suffix='.pt') as f,patch.dict(sys.modules,{'ultralytics':self.fake_yolo()}):
            det=SegDetector(f.name,confidence=.6,device='cpu',imgsz=640)
            H=np.array([[1,0,10],[0,1,-20],[0,0,1]],np.float32)
            result=det.detect(np.zeros((480,640,3),np.uint8),H)
            self.assertEqual([r['name'] for r in result],['rock','tree'])
            np.testing.assert_allclose(result[0]['poly'],rect()['poly']+[10,-20])
            self.assertEqual(det.model.kwargs['conf'],.6)
            self.assertEqual(det.model.kwargs['device'],'cpu')

    def test_missing_model_raises_exception_not_system_exit(self):
        with patch.dict(sys.modules,{'ultralytics':self.fake_yolo()}):
            with self.assertRaises(FileNotFoundError):SegDetector('/this/path/does/not/exist.pt')

    def test_nonsegmentation_model_rejected(self):
        with tempfile.NamedTemporaryFile() as f,patch.dict(sys.modules,{'ultralytics':self.fake_yolo(task='detect')}):
            with self.assertRaises(ValueError):SegDetector(f.name)

    def test_model_without_expected_classes_rejected(self):
        with tempfile.NamedTemporaryFile() as f,patch.dict(sys.modules,{'ultralytics':self.fake_yolo(names={0:'ball'})}):
            with self.assertRaises(ValueError):SegDetector(f.name)

    def test_no_masks_means_empty_detections(self):
        with tempfile.NamedTemporaryFile() as f,patch.dict(sys.modules,{'ultralytics':self.fake_yolo(empty=True)}):
            self.assertEqual(SegDetector(f.name).detect(np.zeros((10,10,3),np.uint8),np.eye(3)),[])


def load_mixin_with_qt_stubs():
    class Timer:
        def __init__(self,*a):self.stopped=False;self.timeout=types.SimpleNamespace(connect=lambda f:None)
        def stop(self):self.stopped=True
        @staticmethod
        def singleShot(ms,f):pass
    class Widget:pass
    core=types.ModuleType('PyQt5.QtCore');core.QTimer=Timer;core.Qt=types.SimpleNamespace()
    widgets=types.ModuleType('PyQt5.QtWidgets')
    for n in ('QCheckBox','QDialog','QDialogButtonBox','QHeaderView','QLabel','QMessageBox','QTableWidget','QTableWidgetItem','QVBoxLayout'):
        setattr(widgets,n,Widget)
    worker=types.ModuleType('plant_scan_worker');worker.PlantScanWorker=object
    with patch.dict(sys.modules,{'PyQt5':types.ModuleType('PyQt5'),'PyQt5.QtCore':core,
                                 'PyQt5.QtWidgets':widgets,'plant_scan_worker':worker}):
        spec=importlib.util.spec_from_file_location('plant_mixin_test',ROOT/'gameqt/pys/plant_scan_mixin.py')
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod.PlantScanMixin,Timer


Mixin,Timer=load_mixin_with_qt_stubs()


class Harness(Mixin):
    def __init__(self):
        self._init_plant_scan()
        self._is_closing=False
        self.setup_page=object();self.play_page=object()
        self.stack=types.SimpleNamespace(currentWidget=lambda:self.setup_page,setCurrentWidget=lambda x:None)
        self.setup_wizard_step='plants'
        self.messages=[]
        self._plant_status=lambda msg,ready=False:self.messages.append(msg)
        self._enter_wizard_step=lambda step:setattr(self,'entered',step)
        self.setEnabled=lambda flag:setattr(self,'enabled',flag)
        self._play_scene_built=True


class LifecycleTests(unittest.TestCase):
    def test_game_entry_requires_scan(self):
        h=Harness()
        self.assertFalse(h._require_plant_scan_before_play())
        self.assertEqual(h.entered,'plants')
        self.assertEqual(h._plant_after_review,'start_game')

    def test_approved_matching_calibration_allows_entry(self):
        h=Harness();h.plants_confirmed=True;h._plant_scan_signature={'ok':1}
        h._plant_camera_context=lambda:(None,{'ok':1})
        self.assertTrue(h._require_plant_scan_before_play())

    def test_changed_calibration_rejected(self):
        h=Harness();h.plants_confirmed=True;h._plant_scan_signature={'ok':1}
        h._plant_camera_context=lambda:(None,{'ok':2})
        self.assertFalse(h._plant_start_allowed())

    def test_disconnected_camera_rejected(self):
        h=Harness();h.plants_confirmed=True
        h._plant_camera_context=lambda:(_ for _ in ()).throw(RuntimeError('offline'))
        self.assertFalse(h._plant_start_allowed())

    def test_stale_callback_discarded(self):
        h=Harness();h._plant_scan_serial=5
        h._plant_scan_finished(4,{'should':'not touch'})
        self.assertIsNone(h._plant_scan_result)
        h._plant_scan_error(4,'old error')
        self.assertEqual(h.messages,[])

    def test_cancel_clears_approved_and_pending_objects(self):
        h=Harness();h.plants_confirmed=True;h.locked_plants=[1];h.detected_plants=[1]
        h._cancel_plant_scan()
        self.assertFalse(h.plants_confirmed)
        self.assertEqual(h.locked_plants,[])
        self.assertEqual(h.detected_plants,[])
        self.assertTrue(h._plant_capture_timer.stopped)

    def test_frozen_frame_not_counted_twice(self):
        h=Harness();frame=np.zeros((480,640,3),np.uint8)
        h._plant_capture_started=time.monotonic();h._plant_scan_signature={'s':1}
        h._plant_camera_context=lambda:(frame,{'s':1})
        h._collect_plant_frame();h._collect_plant_frame()
        self.assertEqual(len(h._plant_frames),1)

    def test_camera_change_during_capture_is_error(self):
        h=Harness();h._plant_capture_started=time.monotonic();h._plant_scan_signature={'s':1}
        h._plant_camera_context=lambda:(np.zeros((10,10,3),np.uint8),{'s':2})
        h._collect_plant_frame()
        self.assertEqual(h._plant_scan_state,'error')

    def test_close_does_not_destroy_running_worker(self):
        h=Harness();calls=[]
        worker=types.SimpleNamespace(isRunning=lambda:True,requestInterruption=lambda:calls.append('cancel'))
        h._plant_worker=worker
        self.assertFalse(h._shutdown_plant_scan())
        self.assertIs(h._plant_worker,worker)
        self.assertEqual(calls,['cancel'])
        self.assertFalse(h.enabled)

    def test_close_without_worker_succeeds(self):
        self.assertTrue(Harness()._shutdown_plant_scan())

    def test_preview_keeps_canvas_shape(self):
        h=Harness();h._plant_preview_bgr=np.zeros((450,450,3),np.uint8)
        self.assertEqual(h._render_plant_scan_camera(None,640,480).shape,(480,640,3))

    def test_live_camera_requires_recent_timestamp(self):
        h=Harness();h.swap_webcams=False
        frame=np.zeros((480,640,3),np.uint8)
        h.cam=types.SimpleNamespace(last_frame_monotonic=time.monotonic()-30)
        h.pts=[[0,0],[600,0],[600,400],[0,400]]
        h.get_logical_cam_streams=lambda:(frame,True,'video0',None,False,'offline')
        with self.assertRaises(RuntimeError):h._plant_camera_context()
        h.cam.last_frame_monotonic=time.monotonic()
        self.assertEqual(h._plant_camera_context()[0].shape,frame.shape)


class SourceHookTests(unittest.TestCase):
    def read(self,p):return (ROOT/p).read_text()
    def test_all_game_modules_parse(self):
        for p in (ROOT/'gameqt/pys').glob('*.py'):
            ast.parse(p.read_text(),filename=str(p))

    def test_no_camera_open_in_new_pipeline(self):
        for name in ['plant_scan_core.py','plant_scan_worker.py','plant_scan_mixin.py','plant_rendering.py']:
            self.assertNotIn('cv2.VideoCapture(',self.read('gameqt/pys/'+name))

    def test_both_gate_paths_route_to_plant_scan(self):
        text=self.read('gameqt/pys/setup_wizard_mixin.py')
        tree=ast.parse(text)
        fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_go_to_cam2_or_ball_step')
        self.assertIn('_enter_wizard_step("plants")',ast.get_source_segment(text,fn))
        self.assertIn('"게이트를 확정했어요! 나무·암초를 인식합니다.", "plants"',text)

    def test_quick_load_does_not_bypass_plant_review(self):
        text=self.read('gameqt/pys/setup_wizard_mixin.py');tree=ast.parse(text)
        fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_quick_load_saved_and_start')
        src=ast.get_source_segment(text,fn)
        self.assertIn('_enter_wizard_step("plants")',src)
        self.assertNotIn('self.enter_game_play_page()',src)

    def test_render_hooks_exist(self):
        self.assertIn('_add_plants_to_plotter(self.setup_plotter, preview=True)',self.read('gameqt/pys/setup_page_mixin.py'))
        self.assertIn('_add_plants_to_plotter(self.play_plotter, preview=False)',self.read('gameqt/pys/play_scene_mixin.py'))
        self.assertIn('_draw_plant_minimap(canvas, mm_to_px)',self.read('gameqt/pys/play_loop_mixin.py'))

    def test_ros_game_start_respects_pending_review(self):
        src=self.read('cobot2_ws/src/gateball_gui/gateball_gui/main_app.py')
        self.assertIn('if not super().enter_game_play_page():',src)
        idx_guard=src.index('if not super().enter_game_play_page():')
        idx_gesture=src.index('self._start_gesture_session()',idx_guard)
        guard_block=src[idx_guard:idx_gesture]
        self.assertIn('return',guard_block)
        self.assertIn('_on_terrain_scan_pose_requested()',guard_block)


class SafetyAndDetourTests(unittest.TestCase):
    def test_polygon_los_and_detour(self):
        sys.path.insert(0, str(ROOT / 'cobot2_ws/src/gateball_core'))
        from gateball_core.physics.trajectory_math import (
            check_arena_plants_clearance,
            check_line_of_sight,
            check_swing_plants_safe,
            find_detour_target,
            load_plant_obstacles,
        )
        obs = [{
            'id': 'tree_1', 'name': 'tree', 'name_ko': '나무',
            'x': 0.0, 'y': 0.0, 'radius_mm': 18.0,
            'polygon_mm': [[-15.0, -15.0], [15.0, -15.0], [15.0, 15.0], [-15.0, 15.0]],
        }]
        self.assertFalse(check_line_of_sight({'x': -80.0, 'y': 0.0}, {'x': 80.0, 'y': 0.0}, obs))
        self.assertTrue(check_line_of_sight({'x': -80.0, 'y': 60.0}, {'x': 80.0, 'y': 60.0}, obs))
        detour = find_detour_target({'x': -80.0, 'y': 0.0}, {'x': 80.0, 'y': 0.0}, obs)
        self.assertIsNotNone(detour)
        self.assertTrue(check_line_of_sight({'x': -80.0, 'y': 0.0}, detour, obs))

        ok_clr, _ = check_arena_plants_clearance(20.0, 0.0, obs)
        self.assertFalse(ok_clr)
        ok_far, _ = check_arena_plants_clearance(80.0, 0.0, obs)
        self.assertTrue(ok_far)

        ok_swing_bad, _ = check_swing_plants_safe((-25.0, 0.0), 0.0, 30.0, 30.0, obs)
        self.assertFalse(ok_swing_bad)
        ok_swing_good, _ = check_swing_plants_safe((-80.0, 80.0), 0.0, 30.0, 30.0, obs)
        self.assertTrue(ok_swing_good)

        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as fp:
            json.dump({'objects': [{'id': 'rock_1', 'name': 'rock', 'name_ko': '암초',
                                    'centroid_mm': [40.0, -30.0],
                                    'polygon_mm': [[30.0, -40.0], [50.0, -40.0], [50.0, -20.0], [30.0, -20.0]]}]}, fp)
            tmp_path = fp.name
        try:
            loaded = load_plant_obstacles(tmp_path)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]['id'], 'rock_1')
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def test_game_hazard_check_includes_plants(self):
        from turn_rules_mixin import TurnRulesMixin
        class DummyGame(TurnRulesMixin):
            size_mm = 450.0
            next_target_stage = 1
            locked_gates_pose_mm = {}
            locked_pole_xy_mm = (0.0, 0.0)
            goal_pole_detected = False
            locked_plants = [{
                'id': 'tree_1', 'name': 'tree', 'name_ko': '나무',
                'centroid_mm': [50.0, 50.0],
                'polygon_mm': [[40.0, 40.0], [60.0, 40.0], [60.0, 60.0], [40.0, 60.0]],
            }]
        g = DummyGame()
        safe, reason = g._is_point_safe_for_robot(70.0, 50.0)
        self.assertFalse(safe)
        self.assertIn('나무(tree_1)', reason)
        haz = g._check_ball_hazard_and_recommend((70.0, 50.0))
        self.assertTrue(haz['is_hazard'])
        drop_safe, _ = g._is_point_safe_for_robot(*haz['drop_xy'])
        self.assertTrue(drop_safe)
        self.assertIsNotNone(g._is_aim_blocked_by_plants((0.0, 50.0), 0.0))
        self.assertIsNone(g._is_aim_blocked_by_plants((0.0, 50.0), 180.0))


if __name__=='__main__':unittest.main(verbosity=2)
