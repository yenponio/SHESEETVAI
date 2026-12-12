"""Time and validate fixed FP32 graphs before enabling them. One inference consumer."""
import gc
import hashlib
import json
import os
import statistics
import tempfile
import time
from pathlib import Path
import numpy as np
from hardware import inventory

ROOT=Path(__file__).resolve().parent
INFO={}
MODE=os.getenv("SHESEETVAI_DEVICE","auto").lower()
if MODE not in ("cpu","auto","gpu"):
    MODE="auto"
HASHES={"pose":"abd97889a18d2d0d7835556473e39be1a41ab63dac33ffa74a2f61c43ba71c7d",
        "parser":"727e6dd836d889321f304d19a6271b425b0bf9f73ff780795bd367dab967c523"}

def mask_argmax(scores):
    """Reduce contiguous class planes without transposing the full image."""
    best = scores[0].copy()
    labels = np.zeros(best.shape, dtype=np.uint8)
    for label, plane in enumerate(scores[1:], 1):
        np.copyto(labels, label, where=plane > best)
        np.maximum(best, plane, out=best)
    return labels


def timed(fn,x,count=2):
    out=fn(x)
    samples=[]
    for _ in range(count):
        t=time.perf_counter()
        out=fn(x)
        samples.append((time.perf_counter()-t)*1000)
    return out,round(statistics.median(samples),2)


def ort_runner(ort,path,provider,index):
    opts=ort.SessionOptions()
    opts.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
    opts.enable_mem_pattern=False
    opts.intra_op_num_threads=INFO['threads']
    opts.add_session_config_entry('session.intra_op.allow_spinning','0')
    opts.enable_profiling=True
    opts.profile_file_prefix=str(Path(tempfile.gettempdir())/f'shesee_{os.getpid()}_{path.stem}_{index}')
    providers=['CPUExecutionProvider']
    if provider!=providers[0]:
        providers.insert(0,(provider,{'device_id':str(index)}))
    session=ort.InferenceSession(str(path),opts,providers=providers)
    session.disable_fallback()
    if provider!=session.get_providers()[0]:
        raise RuntimeError('provider not active')
    def run(x):
        return session.run(None,{'rgb':x})[0]
    def verify():
        profile=Path(session.end_profiling())
        try:
            return sum(e.get('cat')=='Node' and e.get('args',{}).get('provider')==provider
                       for e in json.loads(profile.read_text(encoding='utf8')))
        finally:
            profile.unlink(missing_ok=True)
    return run,verify


class Engine:
    def __init__(self,name,reference,x,ort,candidates,cache):
        self.name,self.cpu,self.run=name,reference,reference
        self.shape=x.shape
        self.stats=INFO[name]={'device':'CPU','backend':'PyTorch','gpu':False,
                               'bench_ms':{},'fallback':False,'profile_nodes':0}
        path=ROOT/(name+'.onnx')
        expected,base=timed(reference,x,1 if name=='parser' else 3)
        self.stats['bench_ms']['PyTorch CPU']=base
        self.limit=max(150,base*1.3)
        self.slow=0
        best=base
        if not path.exists() or ort is None:
            candidates=[]
        elif hashlib.sha256(path.read_bytes()).hexdigest()!=HASHES[name]:
            print('Graph checksum mismatch:',name)
            candidates=[]
        previous=cache.get(name)
        if previous:
            candidates=sorted(candidates,key=lambda entry:entry[2]!=previous)
        for provider,index,device in candidates:
            try:
                run,verify=ort_runner(ort,path,provider,index)
                value=run(x)
                nodes=verify()
                if not nodes or value.shape!=expected.shape or not np.isfinite(value).all():
                    raise ValueError('unverified graph execution')
                if name=='parser':
                    agreement=float((value.argmax(1)==expected.argmax(1)).mean())
                    if agreement<.999 or np.abs(value-expected).mean()>.002:
                        raise ValueError(f'mask mismatch {agreement}')
                elif (np.abs(value-expected).mean()>.01 or
                      np.max(np.abs(value[:,4::3]-expected[:,4::3]))>.005):
                    raise ValueError('pose or confidence mismatch')
                _,ms=timed(run,x,3)
                self.stats['bench_ms'][device]=ms
                print(name,device,ms,'ms',nodes,'profiled nodes',flush=True)
                if ms<best*.98:
                    best=ms
                    self.run=run
                    self.stats.update(device=device,backend=provider,gpu=provider!='CPUExecutionProvider',
                                      profile_nodes=nodes)
                del run,verify
                if previous==device and self.stats['gpu']:
                    break
            except Exception as exc:
                print(name,device,'unavailable:',str(exc)[:240])
            gc.collect()
        self.stats['fallback']=not self.stats['gpu'] and MODE!='cpu'
        cache[name]=self.stats['device']

    def __call__(self,x):
        if x.shape!=self.shape:
            self.stats['last_device']='CPU (dynamic shape)'
            return self.cpu(x)
        self.stats['last_device']=self.stats['device']
        if self.run is self.cpu:
            return self.cpu(x)
        try:
            t=time.perf_counter()
            result=self.run(x)
            self.slow=self.slow+1 if (time.perf_counter()-t)*1000>self.limit else 0
            if self.slow>=3 or not np.isfinite(result).all():
                raise RuntimeError('slow or invalid inference')
            return result
        except Exception as exc:
            print(self.name,'falling back to CPU:',exc)
            self.run=self.cpu
            self.stats.update(device='CPU',last_device='CPU',backend='PyTorch',gpu=False,
                              fallback=True,profile_nodes=0)
            return self.cpu(x)


def enable(pose, parser):
    import torch,cv2,ultralytics
    INFO.update(inventory())
    threads=max(1,min(6,INFO['cores'] or 1))
    torch.set_num_threads(threads)
    cv2.setNumThreads(min(threads,2))
    INFO.update(mode=MODE,threads=threads,pose_input='640x480',parser_input='384x576')
    candidates=[]
    try:
        import onnxruntime as ort
        providers=ort.get_available_providers()
        INFO.update(providers=providers,ort=ort.__version__)
        if MODE!='cpu':
            if 'CUDAExecutionProvider' in providers:
                if hasattr(ort,'preload_dlls'):
                    ort.preload_dlls()
                count=torch.cuda.device_count() or sum('NVIDIA' in v.upper() for v in INFO['gpu'].values())
                for i in range(max(1,count)):
                    candidates.append(('CUDAExecutionProvider',i,f'CUDA {i}'))
            if 'DmlExecutionProvider' in providers:
                for i,device in INFO['gpu'].items():
                    candidates.append(('DmlExecutionProvider',i,f'DirectML {i} {device}'))
        candidates.append(('CPUExecutionProvider',0,'ONNX CPU'))
    except Exception as e:
        print('Optional ONNX Runtime unavailable:',e)
        ort=None
    fingerprint=hashlib.sha256(json.dumps([INFO,HASHES,torch.__version__,ultralytics.__version__],
                                            sort_keys=True).encode()).hexdigest()
    file=ROOT/'.runtime'/'selection.json'
    cache={'key':fingerprint}
    try:
        old=json.loads(file.read_text())
        if old.get('key')==fingerprint and os.getenv('SHESEETVAI_REBENCH')!='1':
            cache=old
    except (OSError,ValueError):
        pass
    sample=cv2.imread(str(Path(ultralytics.__file__).parent/'assets'/'bus.jpg'))
    if sample is None:
        sample=np.random.default_rng(13).integers(0,256,(480,640,3),dtype=np.uint8)
    sample=cv2.resize(sample,(640,480))
    pose.predict(sample,device='cpu',verbose=False,imgsz=640)
    predictor=pose.predictor
    original=predictor.inference
    @torch.inference_mode()
    def pose_cpu(x):
        raw=original(torch.from_numpy(x))
        return (raw[0] if isinstance(raw,(tuple,list)) else raw).numpy()
    try:
        runner=Engine('pose',pose_cpu,predictor.preprocess([sample]).numpy(),ort,candidates,cache)
        def infer(im,*args,**kwargs):
            INFO['pose_input']=f'{im.shape[-1]}x{im.shape[-2]}'
            return torch.from_numpy(runner(im.numpy()))
        predictor.inference=infer
        pose.predict(sample,verbose=False)
    except Exception as e:
        predictor.inference=original
        INFO['pose']=dict(device='CPU',backend='PyTorch',gpu=False,fallback=True)
        print('Original pose path retained:',e)
    @torch.inference_mode()
    def parse_cpu(x):
        return parser.model(pixel_values=torch.from_numpy(x)).logits.numpy()
    def prep(rgb):
        return np.ascontiguousarray(parser._preprocess_single(rgb).numpy()[None])
    engine=Engine('parser',parse_cpu,prep(sample[:,:,::-1]),ort,candidates,cache)
    native=parser.predict
    @torch.inference_mode()
    def predict(image,return_logits=False):
        if not isinstance(image,np.ndarray) or image.dtype!=np.uint8 or image.ndim!=3:
            return native(image,return_logits=return_logits)
        logits=torch.from_numpy(engine(prep(image)))
        scores=torch.nn.functional.interpolate(logits,size=image.shape[:2],mode='bilinear',align_corners=False)
        if return_logits:
            return scores
        return mask_argmax(scores[0].numpy())
    parser.predict=predict
    try:
        file.parent.mkdir(exist_ok=True)
        file.write_text(json.dumps(cache))
    except OSError:
        pass

