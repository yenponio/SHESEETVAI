"""Run repeatable isolated screening without any network, camera or gate calls."""
import time,tempfile,json
from pathlib import Path
import numpy as np
import cv2,ultralytics
import camera_integration as c
from acceleration import INFO

def run():
    img=cv2.imread(str(Path(ultralytics.__file__).parent/'assets/bus.jpg'))
    if img is None:
        raise RuntimeError('Ultralytics bus.jpg fixture missing')
    sample=img[295:970,200:390].copy()
    normal=np.full((480,640,3),114,np.uint8)
    normal[15:465,257:383]=cv2.resize(sample,(126,450))
    report=[]
    with tempfile.TemporaryDirectory() as folder:
        old=c.CAPTURE_FOLDER
        c.CAPTURE_FOLDER=folder
        try:
            for frame in (sample,normal):
                a=c.DressCodeInspection()
                times=[]
                start=time.perf_counter()
                for i in range(6):
                    if i==1:
                        time.sleep(1.)
                    t=time.perf_counter()
                    _,result=a.process_frame(frame.copy())
                    times.append(round((time.perf_counter()-t)*1000,2))
                    if result["finished"]:
                        break
                seconds=time.perf_counter()-start
                row=dict(shape=frame.shape,passed=result['status'],elapsed_s=round(seconds,3),
                         frame_ms=times,inspection_fps=round(1000/np.mean(times[1:]),3),
                         decisions=a.inspection_results,stages=a.timings)
                print("BENCH",json.dumps(row),flush=True)
                report.append(row)
        finally:
            c.CAPTURE_FOLDER=old
    output=Path(__file__).with_name('benchmark-results.json')
    output.write_text(json.dumps(dict(runtime=INFO,tests=report),indent=2))
    print(output)

