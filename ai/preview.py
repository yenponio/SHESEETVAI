"""Standalone webcam inspection. Never sends a student result to the backend."""
import cv2, os, time
from live_pipeline import LivePipeline, debug_overlay
from camera_integration import DressCodeInspection, ENFORCE_FOOTWEAR


class PracticeRounds:
    """Keep capture open between independent offline inspections."""
    def __init__(self, inspection):
        self.inspection = inspection
        self.until = 0.
        self.last = None

    @property
    def pose_view(self):
        return self.inspection.pose_view

    def process_frame(self, frame):
        if self.last is not None:
            if time.monotonic() < self.until:
                return frame, {"finished": False}
            self.inspection.reset()
            self.last = None
        display, result = self.inspection.process_frame(frame)
        if result["finished"]:
            self.until = time.monotonic() + 1.0
            self.last = result
        return display, {"finished": False}


def run(repeat=False):
    inspection = DressCodeInspection(repeat_preview=repeat)
    rounds = PracticeRounds(inspection) if repeat else None
    device = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    pipeline=None
    try:
        if not device.isOpened():
            raise RuntimeError("Camera unavailable. Close the kiosk stream and retry.")
        device.set(cv2.CAP_PROP_FRAME_WIDTH,640)
        device.set(cv2.CAP_PROP_FRAME_HEIGHT,480)
        pipeline=LivePipeline(device,rounds or inspection).launch()
        seq=0
        while True:
            seq, frame=pipeline.next(seq)
            if frame is None:
                raise RuntimeError(pipeline.error or "Camera stopped")
            display=pipeline.render(frame)
            result=(rounds.last if repeat else pipeline.result) or {"finished":False,"status":None,"violations":[]}
            if os.getenv("SHESEETVAI_DEBUG")=="1":
                debug_overlay(display,pipeline.metrics())
            live=inspection.get_live_status()
            vote=live.get("footwear_vote")
            foot = (live.get("footwear") or {}).get("status","UNCERTAIN")
            if result["finished"]:
                foot = {True:"VIOLATION",False:"PASS",None:"UNCERTAIN"}[vote]
            message = live["message"]
            if live.get("countdown") is not None:
                message += f" ({live['countdown']:.1f}s)"
            rows = [result["status"] or message,
                    f"Footwear {'enforced' if ENFORCE_FOOTWEAR else 'preview'}: {foot}",
                    f"Frames {inspection.inspection_count}/5   Q to exit", *result["violations"]]
            for i,row in enumerate(rows):
                for color,size in [((0,0,0),3),((255,255,255),1)]:
                    cv2.putText(display,row,(8,22+22*i),cv2.FONT_HERSHEY_SIMPLEX,.53,color,size)
            cv2.imshow("SHESEETVAI offline inspection", display)
            key=cv2.waitKey(2000 if result["finished"] and not repeat else 1)
            if (result["finished"] and not repeat) or key & 255 in (27,ord("q")):
                break
    finally:
        if pipeline:
            pipeline.close()
        else:
            device.release()
        cv2.destroyAllWindows()

