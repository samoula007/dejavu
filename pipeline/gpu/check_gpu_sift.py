"""GPU SIFT vs OpenCV on real and altered panels: keypoints, descriptors, and speed. usage: check_gpu_sift.py REF_DIR N"""
import common, sys, time, random, json
from concurrent.futures import ThreadPoolExecutor
import numpy as np, cv2
from mfcir import config, db, imgio, panels, features
from glib import Sift
cv2.setNumThreads(1); cfg = config.load(data_dir=sys.argv[1]); con = db.connect(cfg); P = [r[0] for r in con.execute("SELECT path FROM figures ORDER BY figure_id")]; random.Random(3).shuffle(P); im = dict(index=[], work=[])
def one(p):
    try: g = imgio.gray(imgio.read(p))
    except Exception: return []
    return [np.ascontiguousarray(imgio.crop(g, b)) for b in panels.split(g, 96)[:3]]
with ThreadPoolExecutor(8) as ex: C = [c for L in ex.map(one, P[:int(sys.argv[2])]) for c in L]
s = Sift(48e6, 400000, 8)
for name, side, up, a in (("index", 512, 256, (160, 4, 24, .45)), ("work", 800, 300, (1500, 0, 32, .45))):
    I = [np.ascontiguousarray(imgio.fit(c, side, up)[0]) for c in C]; s.many(I[:32], *a); s.times(); t = time.time(); R = s.many(I, *a); dt = time.time() - t
    with ThreadPoolExecutor(8) as ex: O = list(ex.map(lambda g: features.extract(g, a[0], balance=a[1], block=a[2], limit=a[3]), I))
    n = m = hit = 0; dd = []; worst = []
    for g, (k, d), (k2, d2) in zip(I, O, R):
        n += len(k); m += len(k2); h = 0
        if len(k) and len(k2):
            D = np.abs(k[:, None, :2] - k2[None, :, :2]).max(-1) + np.abs(k[:, None, 2] - k2[None, :, 2]) + np.abs(np.angle(np.exp(1j * (k[:, None, 3] - k2[None, :, 3])))); j = D.argmin(1); ok = D[np.arange(len(k)), j] < .05; h = int(ok.sum()); dd.append(np.abs(d[ok].astype(int) - d2[j[ok]]).max(1, initial=0))
        hit += h; worst.append((h / max(1, len(k)), len(k), len(k2), g.shape))
    dd = np.concatenate(dd); worst.sort(key=lambda z: z[0]); print(name, f"images {len(I)}  opencv kp {n}  gpu kp {m}  matched {100*hit/n:.3f}%  descriptors identical {100*(dd==0).mean():.2f}%  within 2: {100*(dd<=2).mean():.2f}%  worst {dd.max()}  {len(I)/dt:.0f} img/s", s.times()); print("  least similar images:", worst[:4])
