"""A single capture slot and one inference worker per screening, shared by all viewers."""
import threading
import time
import cv2
from acceleration import INFO

model_lock=threading.Lock()


class LivePipeline:
    def __init__(self,device,inspection,complete=None):
        self.device=device
        self.inspection=inspection
        self.complete=complete
        self.cv=threading.Condition()
        self.closed=False
        self.error=None
        self.frame=None
        self.seq=self.used=self.processed=self.skipped=0
        self.total_ms=self.capture_ms=0.
        self.result=None
        self.final=None
        self.end=None
        self.start=time.perf_counter()
        self.reader=threading.Thread(target=self.capture,daemon=True)
        self.worker=threading.Thread(target=self.infer,daemon=True)

    def launch(self):
        self.reader.start()
        self.worker.start()
        return self

    def capture(self):
        try:
            while not self.closed and self.result is None:
                t=time.perf_counter()
                ok,frame=self.device.read()
                if not ok:
                    raise RuntimeError("Camera read failed")
                with self.cv:
                    if self.closed or self.result is not None:
                        break
                    self.capture_ms+=(time.perf_counter()-t)*1000
                    self.seq+=1
                    self.frame=frame
                    self.cv.notify_all()
        except Exception as exc:
            if not self.closed and self.result is None:
                self.fail(exc)
        finally:
            self.device.release()

    def fail(self,exc):
        print("Screening stopped:",exc)
        with self.cv:
            self.error=str(exc)
            self.inspection.set_live(message='Camera or inference failed',hint='Restart screening') if hasattr(self.inspection,'set_live') else None
            self.closed=True
            self.cv.notify_all()

    def infer(self):
        try:
            while True:
                with self.cv:
                    self.cv.wait_for(lambda:self.closed or self.seq>self.used)
                    if self.closed:
                        return
                with model_lock:
                    with self.cv:
                        if self.closed:
                            return
                        self.skipped+=self.seq-self.used-1
                        self.used=self.seq
                        frame=self.frame
                    t=time.perf_counter()
                    display,result=self.inspection.process_frame(frame)
                    self.total_ms+=(time.perf_counter()-t)*1000
                    self.processed+=1
                if result['finished']:
                    with self.cv:
                        if self.closed:
                            return
                        self.end=time.perf_counter()
                        self.final=display
                        self.result=result
                        self.skipped+=self.seq-self.used
                        self.cv.notify_all()
                    if self.complete:
                        self.complete(self,result)
                    return
        except Exception as exc:
            self.fail(exc)

    def next(self,previous):
        with self.cv:
            self.cv.wait_for(lambda:self.closed or self.seq>previous or self.result is not None)
            if self.closed:
                return self.seq,None
            return self.seq,self.final if self.final is not None else self.frame

    def render(self,frame):
        pose=getattr(self.inspection,"pose_view",None)
        if pose and frame is not self.final and time.monotonic()-pose[0]<.12:
            return pose[1].plot(img=frame.copy())
        return frame.copy()

    def metrics(self):
        elapsed=max(.001,(self.end or time.perf_counter())-self.start)
        return dict(**INFO,camera_fps=round(self.seq/elapsed,2),
                    ai_fps=round(self.processed/elapsed,2),processed=self.processed,
                    skipped=self.skipped,captured=self.seq,
                    read_ms=round(self.capture_ms/max(1,self.seq),2),
                    inference_ms=round(self.total_ms/max(1,self.processed),2),
                    detection_s=round(elapsed,3),finished=self.result is not None,error=self.error,
                    clothing_retries=getattr(self.inspection, 'clothing_retries', 0),
                    stages_ms=getattr(self.inspection,'timings',{}).copy())

    def close(self):
        with self.cv:
            self.closed=True
            self.cv.notify_all()
        if self.reader.is_alive() and self.reader!=threading.current_thread():
            self.reader.join(timeout=2)


def debug_overlay(image,metrics):
    pose=metrics.get("pose",{})
    parser=metrics.get("parser",{})
    lines=[metrics.get("cpu","CPU")," / ".join(metrics.get("gpu",{}).values()) or "No DXGI adapters",
           f"Pose {pose.get('last_device',pose.get('device'))}  {metrics.get('pose_input')}",
           f"Parser {parser.get('device')} {metrics.get('parser_input')} {parser.get('backend')}",
           f"Camera {metrics['camera_fps']} fps | AI {metrics['ai_fps']} fps | skipped {metrics['skipped']}",
           f"AI {metrics['inference_ms']} ms | {metrics['detection_s']} s | retries {metrics['clothing_retries']} | CPU fallback {bool(parser.get('fallback') or pose.get('fallback'))}"]
    for i,line in enumerate(lines):
        origin=(8,image.shape[0]-105+i*19)
        for color,size in [((0,0,0),3),((255,255,255),1)]:
            cv2.putText(image,line,origin,cv2.FONT_HERSHEY_SIMPLEX,.42,color,size)

