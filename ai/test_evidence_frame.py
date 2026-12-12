"""Offline regression tests. No camera, network, gate or inference required."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from types import SimpleNamespace as NS
import cv2
import numpy as np


class InspectionTests(unittest.TestCase):
    def setUp(self):
        modules = patch.dict(sys.modules, {"ultralytics":Mock(), "fashn_human_parser":Mock()})
        modules.start()
        self.addCleanup(modules.stop)
        import camera_integration as c
        import camera_server as server
        self.c, self.server = c, server
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        c.CAPTURE_FOLDER=directory.name
        c.ENFORCE_FOOTWEAR=False
        c.FAST=False
        self.a=c.DressCodeInspection()
        self.frame=np.full((300,240,3),(20,80,140),np.uint8)
        self.data=np.zeros((1,17,3))
        for i,y in zip((5,11,13,15),(40,120,180,240)):
            self.data[0,i:i+2]=[[80,y,.95],[160,y,.95]]
        self.result=Mock()
        self.result.keypoints.data.cpu.return_value.numpy.return_value=self.data
        self.result.plot.side_effect=lambda img=None:self.frame.copy() if img is None else img
        c.pose_model.predict.return_value=[self.result]
        self.mask=np.full((300,240),3,np.uint8)
        self.mask[130:]=6
        self.mask[240:263,65:95]=15
        self.mask[240:263,145:175]=15
        labels={0:"background",3:"top",6:"pants",12:"arms",14:"legs",15:"feet",16:"torso"}
        c.parser.get_label_name.side_effect=labels.get
        c.parser.get_labels.return_value=labels
        c.parser.predict.return_value=self.mask
        self.a.stable_start_time=0

    def step(self,n=1):
        for _ in range(n):
            display,res=self.a.process_frame(self.frame)
        return res

    def test_evidence_and_five_votes(self):
        self.c.DRAW_TEXT_OVERLAY=True
        self.mask[170:190]=14
        self.step(3)
        self.mask[170:190]=6
        result=self.step(2)
        self.assertEqual(result["violations"],["Knees exposed"])
        image=cv2.imread(result["screenshot"])
        self.assertLess(np.abs(image.astype(float)-self.frame).max(),4)
        self.assertEqual(self.step(),result)
        self.assertEqual(self.c.parser.predict.call_count,5)
        self.assertEqual(self.c.parser.predict.call_args.args[0][0,0].tolist(),[140,80,20])

    def test_pass(self):
        self.assertEqual(self.step(5)["status"],"PASS")

    def test_both_results_upload_exact_evidence(self):
        result = self.step(5)
        image = Path(result["screenshot"]).read_bytes()
        for status in ("PASS", "VIOLATION"):
            def receive(url, data, files, timeout):
                self.assertEqual(data["attempt_id"], "42")
                self.assertEqual(data["status"], status)
                self.assertEqual(files["screenshot"][1].read(), image)
                return Mock(json=lambda: {"success": True, "inspection_id": 77})
            target = {}
            with patch.object(self.server.requests, "post", side_effect=receive):
                self.assertTrue(self.server.send_result_to_django(dict(result, status=status), "TEST", 42, target))
            self.assertEqual(target["django_inspection_id"], 77)
        with patch.object(self.server.requests, "post") as post:
            self.assertFalse(self.server.send_result_to_django(dict(result, screenshot=None), "TEST", 42, {}))
            post.assert_not_called()

    def test_midriff_shoulders(self):
        self.mask[:70]=12
        self.mask[90:120]=16
        self.assertEqual(self.step(5)["violations"],["Shoulders exposed","Midriff exposed"])

    def test_countdown(self):
        self.a.stable_start_time=None
        with patch.object(self.c.time,"monotonic",return_value=2) as timer:
            self.step()
            timer.return_value=2.99
            self.step()
            self.c.parser.predict.assert_not_called()
            timer.return_value=3
            self.step()
            self.assertEqual(self.a.inspection_count,1)

    def test_brief_ankle_loss(self):
        self.c.FAST=True
        self.a.stable_start_time=None
        with patch.object(self.c.time,"monotonic",return_value=1) as clock:
            self.step()
            clock.return_value=1.2
            self.data[0,15,2]=.2
            self.step()
            self.c.parser.predict.assert_not_called()
            clock.return_value=1.3
            self.data[0,15,2]=.95
            self.step()
            self.c.parser.predict.assert_not_called()
            clock.return_value=1.46
            self.step()
            self.assertEqual(self.a.inspection_count,1)
            self.data[0,15,2]=.2
            self.step()
            clock.return_value=1.9
            self.step()
            self.assertEqual(self.a.inspection_count,0)
            self.assertIsNone(self.a.track_id)

    def test_adaptive_torso_loss(self):
        self.c.FAST=True
        self.step()
        self.data[0,5,2]=.2
        self.step()
        self.assertIsNone(self.a.track_id)
        self.assertFalse(self.a.inspection_results)

    def test_lost_pose(self):
        self.step(2)
        self.data[0,15,2]=.5
        self.step()
        self.assertIsNone(self.a.stable_start_time)
        self.assertEqual(self.a.inspection_results,[])

    def test_multiple_people(self):
        self.step()
        self.result.keypoints.data.cpu.return_value.numpy.return_value=self.data.repeat(2,axis=0)
        self.step()
        self.assertEqual(self.a.inspection_count,0)

    def two_poses(self, other_first=False, overlap=False):
        side=self.data[0].copy()
        side[:,0]=side[:,0]/3+155
        poses=[self.data[0],side]
        boxes=[[65,15,174,265],[155 if overlap else 176,10,234,270]]
        if other_first:
            poses.reverse()
            boxes.reverse()
        self.result.keypoints.data.cpu.return_value.numpy.return_value=np.array(poses)
        self.result.boxes.xyxy.cpu.return_value.numpy.return_value=np.array(boxes)
        self.result.__getitem__=Mock(return_value=self.result)

    def test_bystander_preserves_votes_and_is_excluded_from_parser(self):
        self.two_poses()
        self.step(2)
        track=self.a.track_id
        self.assertIsNotNone(track)
        self.two_poses(other_first=True)
        self.assertEqual(self.step(3)["status"],"PASS")
        self.assertEqual(self.a.track_id,track)
        self.result.__getitem__.assert_called_with(1)
        pixels=self.c.parser.predict.call_args.args[0]
        self.assertTrue((pixels[100,200]==114).all())
        self.assertEqual(pixels[100,120].tolist(),[140,80,20])

    def test_practice_ignores_second_pose_even_if_boxes_overlap(self):
        self.c.FAST=True
        self.a=self.c.DressCodeInspection(repeat_preview=True)
        self.two_poses(overlap=True)
        self.step()
        self.two_poses(other_first=True,overlap=True)
        self.assertEqual(self.step(2)["status"],"PASS")
        self.result.__getitem__.assert_called_with(1)

    def test_overlap_skips_frames_and_expires(self):
        self.c.FAST=True
        with patch.object(self.c.time,"monotonic",return_value=1) as clock:
            self.step()
            self.two_poses(overlap=True)
            self.step()
            self.assertEqual(self.a.inspection_count,1)
            clock.return_value=1.5
            self.step()
            self.assertIsNone(self.a.track_id)
            self.assertEqual(self.c.parser.predict.call_count,1)

    def test_repeating_preview_reuses_camera_without_writing_evidence(self):
        from preview import PracticeRounds
        self.c.FAST=True
        inspection=self.c.DressCodeInspection(repeat_preview=True)
        rounds=PracticeRounds(inspection)
        with patch.object(self.c.time,"monotonic",return_value=10) as clock, patch.object(cv2,"imwrite") as write:
            for _ in range(3):
                self.assertFalse(rounds.process_frame(self.frame)[1]["finished"])
            self.assertEqual(rounds.last["status"],"PASS")
            track=inspection.track_id
            clock.return_value=11.2
            rounds.process_frame(self.frame)
            self.assertIsNone(rounds.last)
            self.assertNotEqual(inspection.track_id,track)
            self.assertEqual(inspection.inspection_count,1)
            write.assert_not_called()

    def test_drift(self):
        self.step()
        self.data[0,5,0]+=40
        self.step()
        self.assertEqual(self.a.inspection_count,0)

    def test_mask_size(self):
        self.c.parser.predict.return_value=self.mask[:50]
        self.step()
        self.assertEqual(self.a.inspection_count,0)

    def test_occlusion(self):
        self.mask[:80]=0
        self.assertIsNone(self.step(5)["status"])
        self.assertEqual(self.a.inspection_state,"WAITING")

    def test_footwear_policy(self):
        self.c.footwear_model.classify=Mock(return_value=("flip flops",.8))
        self.c.ENFORCE_FOOTWEAR=True
        self.assertEqual(self.step(5)["violations"],["Slippers detected"])

    def test_missing_foot(self):
        self.c.ENFORCE_FOOTWEAR=True
        self.mask[240:,120:]=0
        self.assertIsNone(self.step(5)["status"])
        self.assertEqual(self.a.inspection_count,0)

    def test_preview(self):
        self.c.footwear_model.classify=Mock(return_value=("flip flops",.8))
        self.assertEqual(self.step(5)["status"],"PASS")
        self.assertTrue(self.a.live["footwear_vote"])

    def test_yolo_boxes(self):
        def box(x,idx):
            return NS(xyxy=np.array([[x-12,30,x+12,53]]),conf=np.array(.88),cls=np.array(idx))
        model=Mock()
        boxes=[box(80,0),box(160,1)]
        model.predict.return_value=[NS(boxes=boxes,names={0:"slides",1:"sneakers"})]
        body=self.c.build_body_keypoints(self.data[0],self.c.KEYPOINTS,.5)
        detect=lambda:self.c.detect_footwear(self.frame,body,model)["violation"]
        self.assertTrue(detect())
        boxes[0]=box(80,1)
        self.assertFalse(detect())
        boxes.pop()
        self.assertIsNone(detect())

    def test_write_failure(self):
        with patch.object(cv2,"imwrite",return_value=False):
            self.assertFalse(self.step(5)["finished"])
            self.assertIsNone(self.a.final_result)

    def test_adaptive(self):
        self.c.FAST=True
        self.assertTrue(self.step(3)["finished"])
        self.assertEqual(self.c.parser.predict.call_count,3)

    def test_disagreement_finishes_on_fourth_frame_if_three_votes_agree(self):
        self.c.FAST=True
        self.mask[:70]=12
        self.step()
        self.mask[:70]=3
        self.assertFalse(self.step(2)["finished"])
        self.assertEqual(self.step()["status"],"PASS")

    def test_impossible_vote_retries_without_resetting_the_pose_timer(self):
        self.c.FAST=True
        self.mask[:70]=0
        self.assertFalse(self.step(3)["finished"])
        self.assertEqual(self.a.clothing_retries,1)
        self.assertEqual(self.a.inspection_count,3)
        self.assertEqual(self.a.inspection_state,"INSPECTING")
        self.mask[:70]=3
        self.assertEqual(self.step(3)["status"],"PASS")

    def test_mask_reduction_preserves_first_label_for_ties(self):
        from acceleration import mask_argmax
        rng=np.random.default_rng(42)
        scores=rng.integers(-3,4,(18,37,61)).astype(np.float32)
        np.testing.assert_array_equal(mask_argmax(scores),scores.argmax(axis=0))

    def test_low_confidence(self):
        self.c.FAST=True
        self.data[0,5,2]=.7
        self.assertFalse(self.step(3)["finished"])
        self.assertTrue(self.step(2)["finished"])

    def test_camera_failure(self):
        device=Mock()
        device.read.return_value=(False,None)
        live=self.server.LivePipeline(device,self.a).launch()
        live.reader.join(3)
        self.assertTrue(live.error)
        device.release.assert_called_once()

    def test_disconnect(self):
        device=Mock()
        live=self.server.LivePipeline(device,self.a)
        live.seq,live.frame=1,self.frame
        stream=self.server.generate_frames(live)
        next(stream)
        stream.close()
        self.assertFalse(live.closed)
        live.close()
        self.assertTrue(live.closed)

    def test_completion(self):
        import time
        server=self.server
        device=Mock()
        def read():
            time.sleep(.003)
            return True,self.frame
        device.read.side_effect=read
        client=server.app.test_client()
        payload=dict(student_number="demo",attempt_id=8)
        with patch.object(cv2,"VideoCapture",return_value=device),patch.object(
                server,"send_result_to_django",return_value=True) as send:
            self.assertEqual(client.post('/start-camera',json=payload).status_code,200)
            source=server.pipeline
            source.inspection.stable_start_time=0
            self.assertEqual(client.post('/start-camera',json=payload).status_code,200)
            self.assertIs(source,server.pipeline)
            source.worker.join(5)
            source.reader.join(2)
            server.uploads.submit(lambda:None).result(timeout=3)
            self.assertTrue(client.get('/inspection-result').json['finished'])
            server.completed(source,source.result)
            send.assert_called_once()
            device.release.assert_called_once()
            client.post('/reset-session')
            self.assertEqual(client.post('/start-camera',json=payload).status_code,409)
            server.uploads.shutdown()

    def test_skips_intermediate_frames(self):
        import time
        device=Mock()
        idx=0
        def read():
            nonlocal idx
            idx+=1
            time.sleep(.002)
            return True,idx
        device.read.side_effect=read
        seen=[]
        def process(frame):
            seen.append(frame)
            time.sleep(.04)
            return frame,{"finished":len(seen)==3}
        pipe=self.server.LivePipeline(device,NS(process_frame=process)).launch()
        pipe.worker.join(3)
        pipe.close()
        self.assertEqual(len(set(seen)),3)
        self.assertGreater(pipe.skipped,0)

    def test_engine_failure(self):
        from acceleration import Engine
        engine=Engine.__new__(Engine)
        engine.name="test"
        engine.shape=(2,)
        engine.cpu=lambda x:x
        engine.run=Mock(side_effect=RuntimeError("lost device"))
        engine.stats=dict(device="GPU")
        x=np.array([1,2])
        self.assertIs(engine(x),x)
        self.assertTrue(engine.stats["fallback"])

if __name__=="__main__":
    unittest.main()
