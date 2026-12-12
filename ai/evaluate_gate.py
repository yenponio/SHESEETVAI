"""Evaluate labeled, unannotated clips offline. Never connects to the gate."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch
from types import SimpleNamespace

KEYS = ("shoulders", "midriff", "knees", "footwear")


def metrics(pairs):
    def ratio(a,b):
        return a/b if b else None
    known=[(truth,pred) for truth,pred in pairs if truth in ("0","1")]
    decisions=[(int(t),int(p)) for t,p in known if p is not None]
    tn,fp,fn,tp=(decisions.count(k) for k in [(0,0),(0,1),(1,0),(1,1)])
    return dict(labeled=len(known),uncertain=len(known)-len(decisions),
                coverage=ratio(len(decisions),len(known)),
                tp=tp,tn=tn,fp=fp,fn=fn,accuracy=ratio(tp+tn,len(decisions)),
                precision=ratio(tp,tp+fp),recall=ratio(tp,tp+fn),
                f1=ratio(2*tp,2*tp+fp+fn),fpr=ratio(fp,fp+tn),fnr=ratio(fn,fn+tp))


def evaluate(path):
    from run_ai import configure
    configure()
    import cv2
    import camera_integration as c
    items=[]
    with path.open(encoding="utf-8-sig",newline="") as source:
        cases=list(csv.DictReader(source))
    for case in cases:
        clip=cv2.VideoCapture(str(path.parent/case["clip"]))
        try:
            fps=clip.get(cv2.CAP_PROP_FPS)
            if not clip.isOpened() or not fps>0:
                raise ValueError("Unreadable clip or missing FPS: "+case["clip"])
            a=c.DressCodeInspection()
            n=0
            start=time.perf_counter()
            with tempfile.TemporaryDirectory() as folder, patch.object(c,"CAPTURE_FOLDER",folder), patch.object(
                    c,"time",SimpleNamespace(time=time.time,monotonic=lambda:n/fps)):
                while not a.finished:
                    ok,frame=clip.read()
                    if not ok:
                        break
                    a.process_frame(frame)
                    n+=1
            elapsed=time.perf_counter()-start
            result=dict(clip=case["clip"],frames=n,elapsed_s=elapsed,
                        mean_ms=1000*elapsed/n if n else None,finished=a.finished)
            for name in KEYS:
                vote=c.majority(a.inspection_results,name) if a.finished else None
                result[name]=vote if name=="footwear" or vote is None else not vote
            items.append(result)
        finally:
            clip.release()
    report={k:metrics([(case[k],item[k]) for case,item in zip(cases,items)]) for k in KEYS}
    return dict(metrics=report,inspections=items)


if __name__=="__main__":
    manifest=Path(sys.argv[1])
    report=evaluate(manifest)
    target=manifest.with_suffix(".results.json")
    target.write_text(json.dumps(report,indent=2))
    print(target)

