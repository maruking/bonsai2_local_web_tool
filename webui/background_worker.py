"""Local BiRefNet/U2Netp ONNX CPU workers; no implicit model downloads."""
import json, os, sys, time
from pathlib import Path
import numpy as np
import onnxruntime as ort
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from benchmark_bonsai2 import Monitor
def main():
    model,source,out,mask,backend=sys.argv[1:]
    if backend not in ('u2netp-onnx','birefnet-onnx'):raise ValueError('Unsupported background backend')
    start=time.perf_counter();opts=ort.SessionOptions();opts.intra_op_num_threads=8;opts.inter_op_num_threads=1
    with Monitor(os.getpid()) as mon:
        session=ort.InferenceSession(model,sess_options=opts,providers=['CPUExecutionProvider'])
        load=time.perf_counter()-start;original=Image.open(source).convert('RGBA')
        rgb=Image.new('RGBA',original.size,'white');rgb.alpha_composite(original)
        size=320 if backend=='u2netp-onnx' else 1024
        arr=np.asarray(rgb.convert('RGB').resize((size,size),Image.Resampling.LANCZOS),dtype=np.float32)
        arr/=max(float(arr.max()),1e-6)
        arr=(arr-np.array([.485,.456,.406],dtype=np.float32))/np.array([.229,.224,.225],dtype=np.float32)
        tensor=arr.transpose(2,0,1)[None];inp=session.get_inputs()[0]
        if inp.type=='tensor(float16)':tensor=tensor.astype(np.float16)
        began=time.perf_counter();pred=session.run(None,{inp.name:tensor})[0][0,0]
        if backend=='birefnet-onnx':pred=1/(1+np.exp(-np.clip(pred,-80,80)))
        low,high=pred.min(),pred.max()
        pred=(pred-low)/(high-low) if high>low else np.zeros_like(pred)
        alpha=Image.fromarray((pred*255).astype('uint8')).resize(original.size,Image.Resampling.LANCZOS)
        alpha=Image.fromarray((np.asarray(alpha,dtype=np.float32)*np.asarray(original.getchannel('A'))/255).astype('uint8'))
        alpha.save(mask);original.putalpha(alpha);original.save(out)
        inference=time.perf_counter()-began
    print(json.dumps(dict(provider=session.get_providers(),worker_pid=os.getpid(),worker_exited=True,load_seconds=load,inference_seconds=inference,samples=mon.samples)))
if __name__=='__main__':main()
