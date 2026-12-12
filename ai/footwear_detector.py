"""Optional local YOLO detection weights. Ankle positions only associate boxes."""
import os
from pathlib import Path

BANNED = {"slipper", "slippers", "flip flop", "flip flops", "slide", "slides"}
ALLOWED = {"closed shoe", "closed shoes", "sneaker", "sneakers"}


def label(name):
    return " ".join(name.lower().replace("-", " ").replace("_", " ").split())


def load_detector():
    path = os.getenv("SHESEETVAI_FOOTWEAR_MODEL")
    if not path:
        return ProductModel()
    from ultralytics import YOLO
    model = YOLO(str(Path(path).resolve(strict=True)))
    names = {label(n) for n in model.names.values()}
    if model.task != "detect" or not (names & BANNED and names & ALLOWED):
        raise ValueError("Footwear weights must detect both restricted and allowed footwear")
    return model


def detect_footwear(frame, body, model, mask=None, parser=None):
    unknown = dict(status="UNCERTAIN", visible=False, category=None, confidence=None,
                   violation=None)
    if model is None:
        return unknown
    h, w = frame.shape[:2]
    ankles = [body[s + " Ankle"] for s in ("Left", "Right")]
    scale = min(a["y"] - body[s + " Knee"]["y"]
                for a, s in zip(ankles, ("Left", "Right")))
    if scale <= 0 or any(not a["visible"] or a["y"] + .3*scale >= h for a in ankles):
        return unknown
    if isinstance(model, ProductModel):
        if mask is None or parser is None:
            return unknown
        return model.inspect(frame, mask, parser, ankles, scale, unknown)
    y0 = max(0, int(min(a["y"] for a in ankles) - scale*.5))
    result = model.predict(frame[y0:], verbose=False, conf=.5)[0]
    matches = [[], []]
    for box in result.boxes:
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        y1, y2 = y1+y0, y2+y0
        score = float(box.conf.item())
        name = label(result.names[int(box.cls.item())])
        if not (0 < x1 < x2 < w-1 and y0 < y1 < y2 < h-1 and .5 <= score <= 1):
            continue
        near = [i for i,a in enumerate(ankles)
                if x1-.15*scale <= a["x"] <= x2+.15*scale
                and a["y"]-.15*scale <= (y1+y2)/2 <= a["y"]+.6*scale]
        if len(near) > 1:
            return unknown
        if near:
            matches[near[0]].append((name, score))
    if any(len(m) != 1 for m in matches):
        return unknown
    names, scores = zip(*(m[0] for m in matches))
    if any(n not in BANNED | ALLOWED for n in names):
        return unknown
    violation = any(n in BANNED for n in names)
    return dict(status="VIOLATION" if violation else "PASS", visible=True,
                category=list(names), confidence=min(scores), violation=violation)


class ProductModel:
    """Experimental two-class classifier. Margin is not a probability."""
    def __init__(self):
        import numpy as np
        with np.load(Path(__file__).with_name("product_footwear.npz")) as data:
            self.x,self.norms,self.weights = (data[k] for k in ("x","norms","weights"))

    def classify(self, image):
        import numpy as np
        from footwear_features import features
        row = features(image)
        dist = self.norms + row@row - 2*np.einsum("ij,j->i",self.x,row)
        margin = float(np.exp(-.025*dist) @ self.weights)
        return ("flip flops" if margin > 0 else "closed shoes"), abs(margin)

    def inspect(self, frame, mask, parser, ankles, scale, unknown):
        import cv2
        import numpy as np
        feet = [i for i,name in parser.get_labels().items() if name == "feet"]
        if not feet or mask.shape != frame.shape[:2]:
            return unknown
        h,w = mask.shape
        start = max(0,int(min(a["y"] for a in ankles) - scale*.45))
        _,components,stats,_ = cv2.connectedComponentsWithStats(
            (mask[start:] == feet[0]).astype(np.uint8))
        found = [[],[]]
        for idx,(x,y,bw,bh,area) in enumerate(stats[1:],1):
            if min(bw,bh)<8 or area<64 or x<=0 or y<=0 or x+bw>=w or start+y+bh>=h:
                continue
            near = [i for i,a in enumerate(ankles)
                    if x-.2*scale <= a["x"] <= x+bw+.2*scale
                    and a["y"]-.2*scale <= start+y+bh/2 <= a["y"]+.6*scale]
            if len(near)>1:
                return unknown
            if not near:
                continue
            patch=frame[start+y:start+y+bh,x:x+bw].copy()
            patch[components[y:y+bh,x:x+bw]!=idx]=255
            # Center the segmented region on a white portrait canvas.
            width=max(int(bw*1.15),int(bh*.9))
            height=int(width*4/3)
            canvas=np.full((height,width,3),255,np.uint8)
            dy,dx=(height-bh)//2,(width-bw)//2
            canvas[dy:dy+bh,dx:dx+bw]=patch
            found[near[0]].append(self.classify(canvas))
        if any(len(group)!=1 for group in found):
            return unknown
        names, margins = zip(*(g[0] for g in found))
        score=min(margins)
        if score<.5 or len(set(names))!=1:
            return dict(unknown,visible=True,confidence=score,score_type="absolute margin")
        violation=names[0] in BANNED
        return dict(status="VIOLATION" if violation else "PASS", visible=True,
                    category=list(names),confidence=score,score_type="absolute margin",
                    violation=violation)
