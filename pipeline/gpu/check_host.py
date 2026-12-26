"""Port vs OpenCV on real panels, both feature settings."""
import sys, json, ctypes, random
from pathlib import Path
import numpy as np, cv2
H = Path(__file__).resolve().parent; sys.path.insert(0, str(H.parent/"mfcir_pilot"))
from mfcir import config, imgio, panels, features
cv2.setNumThreads(1); L = ctypes.CDLL(str(H/"libhostsift.dylib"))
def port(g, n, bal, block, lim):
    g = np.ascontiguousarray(g); kp = np.zeros((n+64,4),np.float32); d = np.zeros((n+64,128),np.uint8)
    m = L.host_extract(g.ctypes.data_as(ctypes.c_void_p), g.shape[1], g.shape[0], n, bal, block, ctypes.c_float(lim), kp.ctypes.data_as(ctypes.c_void_p), d.ctypes.data_as(ctypes.c_void_p), n+64); return kp[:m], d[:m]
P = [p for r in json.loads((H.parent/"bench/fetch.json").read_text())["res"] for p in r[1] or []]; random.Random(1).shuffle(P); out = {}
for p in P[:int(sys.argv[1])]:
    g0 = imgio.gray(imgio.read(p))
    for b in panels.split(g0, 96)[:2]:
        c = np.ascontiguousarray(imgio.crop(g0, b))
        for name, side, up, a in (("index",512,256,(160,4,24,.45)),("work",800,300,(1500,0,32,.45))):
            s,_ = imgio.fit(c, side, up); s = np.ascontiguousarray(s); k,d = features.extract(s,a[0],balance=a[1],block=a[2],limit=a[3]); k2,d2 = port(s,*a)
            o = out.setdefault(name, dict(img=0,cv=0,port=0,hit=0,same_order=0,dd=[]))
            o["img"]+=1; o["cv"]+=len(k); o["port"]+=len(k2)
            if len(k) and len(k2):
                D = np.abs(k[:,None,:2]-k2[None,:,:2]).max(-1) + np.abs(k[:,None,2]-k2[None,:,2]) + np.abs(np.angle(np.exp(1j*(k[:,None,3]-k2[None,:,3])))); j = D.argmin(1); ok = D[np.arange(len(k)),j]<.05
                o["hit"]+=int(ok.sum()); o["dd"].append(np.abs(d[ok].astype(int)-d2[j[ok]]).max(1)); o["same_order"]+=int(len(k)==len(k2) and (j==np.arange(len(k))).all())
for n,o in out.items():
    dd=np.concatenate(o["dd"]); print(n,{k:v for k,v in o.items() if k!="dd"},"matched %.3f%%"%(100*o["hit"]/o["cv"]),"desc max diff: 0 in %.2f%%, <=2 in %.2f%%, worst %d"%(100*(dd==0).mean(),100*(dd<=2).mean(),dd.max()))
