"""Offline product experiment only. Supply two independent parquet shards."""
import cv2
import numpy as np
from pathlib import Path
import time,sys,hashlib,json
from footwear_features import features

def dataset(path, seen):
    import polars as pl
    table=pl.read_parquet(path,columns=["articleType","image","id"])
    rows=table.filter(pl.col("articleType").is_in(["Flip Flops","Sports Shoes","Formal Shoes"]))
    for item in rows.iter_rows(named=True):
        raw=item["image"]["bytes"]
        key=hashlib.sha256(raw).digest()
        if key in seen or item["id"] in seen:
            continue
        seen.update([key,item["id"]])
        img=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
        yield img,int(item["articleType"]=="Flip Flops"),item["id"]

def main(train,test):
    seen=set()
    x,y=[],[]
    for img,target,_ in dataset(train,seen):
        for view in [img,cv2.flip(img,1)]:
            x.append(features(view))
            y.append(target)
    print("Training counts (before reflection)",np.bincount(y)//2,flush=True)
    x=np.asarray(x)
    norms=(x*x).sum(axis=1)
    kernel=np.exp(-.025*(norms[:,None]+norms[None,:]-2*(x@x.T)))
    kernel.flat[::len(x)+1]+=.1
    weights=np.linalg.solve(kernel,2*np.asarray(y,np.float32)-1)
    np.savez_compressed(Path(__file__).with_name("product_footwear.npz"),
                        x=x,norms=norms,weights=weights)
    rows=[]
    from footwear_detector import ProductModel
    model=ProductModel()
    for img,target,item in dataset(test,seen):
        start=time.perf_counter()
        name,score=model.classify(img)
        rows.append((item,target,int(name=="flip flops"),score,(time.perf_counter()-start)*1000))
    np.savetxt("product_predictions.csv",rows,delimiter=",",header="product_id,true_flip_flop,predicted_flip_flop,margin,ms",comments="",fmt="%d,%d,%d,%.6f,%.4f")
    a=np.asarray(rows)
    for margin in [0,.5]:
        b=a[a[:,3]>=margin]
        tn,fp,fn,tp=np.bincount((2*b[:,1]+b[:,2]).astype(int),minlength=4).tolist()
        def ratio(x,y): return round(x/y,5) if y else None
        print(json.dumps(dict(margin=margin, n=len(a),uncertain=len(a)-len(b),
            tn=tn,fp=fp,fn=fn,tp=tp,accuracy=ratio(tp+tn,len(b)),
            precision=ratio(tp,tp+fp),recall=ratio(tp,tp+fn),
            f1=ratio(2*tp,2*tp+fp+fn),fpr=ratio(fp,fp+tn),fnr=ratio(fn,fn+tp),
            mean_ms=float(a[:,4].mean()))))

if __name__=="__main__":
    main(*sys.argv[1:])

