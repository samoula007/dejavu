"""Python face of gpulib.so."""
import ctypes as C, numpy as np, os
from pathlib import Path
L = C.CDLL(str(Path(__file__).resolve().parent / "libgpu.so")); V = C.c_void_p
L.gs_new.argtypes = [V, C.c_longlong, C.c_longlong, C.c_longlong, C.c_uint, C.c_uint, C.c_uint]
L.gs_extract.argtypes = [V, V, V, V, C.c_int, C.c_int, C.c_int, C.c_int, C.c_int, C.c_int, C.c_float, V, V, V, C.c_int, C.c_int]; L.gs_times.argtypes = [V, V]; L.gs_free.argtypes = [V]
L.g_scan.argtypes = [V, V, V, V, V, V, C.c_int, C.c_int, V, V]; L.g_match.argtypes = [V, V, V, V, V, V, V, C.c_int, C.c_float, V]
p = lambda a: a.ctypes.data_as(V)


class Sift:
    """Batched features.extract(). pixels = padded original pixels a batch may hold."""
    def __init__(self, pixels, sel, threads=4):
        self.h, self.pixels, self.sel, self.threads = V(), int(pixels), int(sel), threads
        up = 4 * self.pixels
        r = L.gs_new(C.byref(self.h), self.pixels, int(up * 6 * 1.36), up + 4096, int(up * 0.05) + 100000, int(up * 0.02) + 200000, self.sel)
        if r: raise MemoryError(f"gs_new {r}")
        self.kp, self.desc = np.zeros((self.sel, 4), np.float32), np.zeros((self.sel, 128), np.uint8)

    def __call__(self, imgs, n, balance, block, limit):
        """imgs: list of gray images. Returns [(kp, desc)] in the same order; splits the batch when a buffer is too small."""
        B = len(imgs); w, h = np.array([i.shape[1] for i in imgs], np.int32), np.array([i.shape[0] for i in imgs], np.int32); H, W = int(h.max()), int(w.max()); r = -1
        if B * H * W <= self.pixels:
            buf = np.zeros((B, H, W), np.uint8); cnt = np.zeros(B, np.int32)
            for b, i in enumerate(imgs): buf[b, :i.shape[0], :i.shape[1]] = i
            r = L.gs_extract(self.h, p(buf), p(w), p(h), B, H, W, n, balance, block, limit, p(cnt), p(self.kp), p(self.desc), self.sel, self.threads)
            if r >= 0:
                e = np.cumsum(cnt); return [(self.kp[a:z].copy(), self.desc[a:z].copy()) for a, z in zip(e - cnt, e)]
        if r == -100 or B == 1: raise RuntimeError(f"gs_extract {r} for {B} images of {W}x{H}")
        return self(imgs[:B // 2], n, balance, block, limit) + self(imgs[B // 2:], n, balance, block, limit)

    def many(self, imgs, *a):
        """Any number of images: grouped by size so that little is wasted on padding."""
        o = sorted(range(len(imgs)), key=lambda i: (imgs[i].shape[0], imgs[i].shape[1])); out = [None] * len(imgs); g, H, W = [], 0, 0
        def go():
            for i, r in zip(g, self([imgs[i] for i in g], *a)): out[i] = r
        for i in o:
            h, w = imgs[i].shape; H2, W2 = max(H, h), max(W, w)
            if g and ((len(g) + 1) * H2 * W2 > self.pixels or len(g) >= 1024): go(); g, H2, W2 = [], h, w
            g.append(i); H, W = H2, W2
        if g: go()
        return out

    def free(self):
        if self.h: L.gs_free(self.h); self.h = V()

    def times(self):
        t = np.zeros(4); L.gs_times(self.h, p(t)); return dict(zip(("pyramid", "refine", "select_cpu", "describe"), t.round(2).tolist()))
