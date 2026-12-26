// CUDA side: batched SIFT, inverted-list scan with top-k, and brute-force ratio matching. C interface for ctypes.
#include <cuda_runtime.h>
#include <cstdio>
#include <omp.h>
#include "select.h"
#define CK(x) do { cudaError_t e_ = (x); if (e_ != cudaSuccess) { fprintf(stderr, "CUDA %s:%d %s\n", __FILE__, __LINE__, cudaGetErrorString(e_)); return -100; } } while (0)
struct Lay { int B, no, W[MAXOCT], H[MAXOCT]; long long off[MAXOCT]; };        // padded octave sizes; image b at off + b*NG*W*H
struct Dim { int w[MAXOCT], h[MAXOCT]; int no; };                                // true sizes of one image
__device__ __forceinline__ Oct view(const float* P, const Lay& L, const Dim& d, int b, int o) {
    long long s = (long long)L.W[o] * L.H[o]; return Oct{P + L.off[o] + b * s * NG, L.W[o], d.w[o], d.h[o], s}; }

__global__ void k_up(const uint8_t* g, float* out, Lay L, const Dim* D, int H, int W) {
    int b = blockIdx.z, y = blockIdx.y, x = blockIdx.x * 128 + threadIdx.x; if (y >= D[b].h[0] || x >= D[b].w[0]) return;
    out[((long long)b * L.H[0] + y) * L.W[0] + x] = upscaled(g + (long long)b * H * W, D[b].w[0] / 2, D[b].h[0] / 2, W, y, x); }
__global__ void k_row(const float* s, float* d, long long sstep, long long dstep, int W, int o, const Dim* D, const float* k, int R) {
    __shared__ float t[128 + 64]; int b = blockIdx.z, y = blockIdx.y, x0 = blockIdx.x * 128, w = D[b].w[o]; if (y >= D[b].h[o] || x0 >= w) return;
    const float* p = s + b * sstep + (long long)y * W; int n = min(128, w - x0) + 2 * R;
    for (int i = threadIdx.x; i < n; i += 128) t[i] = p[reflect101(x0 - R + i, w)];
    __syncthreads(); int i = threadIdx.x; if (x0 + i >= w) return;
    float a = k[R] * t[i + R]; for (int j = 1; j <= R; j++) a += k[R + j] * (t[i + R - j] + t[i + R + j]);
    d[b * dstep + (long long)y * W + x0 + i] = a; }
__global__ void k_col(const float* s, float* d, long long sstep, long long dstep, int W, int o, const Dim* D, const float* k, int R) {
    __shared__ float t[(32 + 64) * 32]; int b = blockIdx.z, x0 = blockIdx.x * 32, y0 = blockIdx.y * 32, w = D[b].w[o], h = D[b].h[o]; if (y0 >= h || x0 >= w) return;
    const float* p = s + b * sstep; int n = min(32, h - y0) + 2 * R;
    for (int i = threadIdx.x; i < n * 32; i += 1024) { int x = x0 + (i & 31); if (x < w) t[i] = p[(long long)reflect101(y0 - R + (i >> 5), h) * W + x]; }
    __syncthreads(); int x = threadIdx.x & 31, y = threadIdx.x >> 5; if (x0 + x >= w || y0 + y >= h) return;
    float a = k[R] * t[(y + R) * 32 + x]; for (int j = 1; j <= R; j++) a += k[R + j] * (t[(y + R - j) * 32 + x] + t[(y + R + j) * 32 + x]);
    d[b * dstep + (long long)(y0 + y) * W + x0 + x] = a; }
__global__ void k_down(float* P, Lay L, const Dim* D, int o) {
    int b = blockIdx.z, y = blockIdx.y, x = blockIdx.x * 128 + threadIdx.x; if (o >= D[b].no || y >= D[b].h[o] || x >= D[b].w[o]) return;
    Oct a = view(P, L, D[b], b, o - 1), z = view(P, L, D[b], b, o);
    ((float*)z.g)[(long long)y * z.stride + x] = G(a, NL, (int)(y * ((double)a.h / z.h)), (int)(x * ((double)a.w / z.w))); }
__global__ void k_ext(const float* P, Lay L, const Dim* D, int o, Cand* out, unsigned* cnt, unsigned cap) {
    int b = blockIdx.z / NL, i = blockIdx.z % NL + 1, y = blockIdx.y, x = blockIdx.x * 128 + threadIdx.x; if (o >= D[b].no) return;
    if (y < 5 || x < 5 || y >= D[b].h[o] - 5 || x >= D[b].w[o] - 5) return;
    Oct v = view(P, L, D[b], b, o); if (!is_extremum(v, i, y, x)) return;
    unsigned n = atomicAdd(cnt, 1u); if (n < cap) out[n] = Cand{b, o, i, y, x}; }
__global__ void k_ref(const float* P, Lay L, const Dim* D, const Cand* c, unsigned n, Kp* out, unsigned* cnt, unsigned cap) {
    unsigned t = blockIdx.x * blockDim.x + threadIdx.x; if (t >= n) return; Cand q = c[t]; Oct v = view(P, L, D[q.b], q.b, q.o); Kp k; k.b = q.b;
    if (!refine(v, q.o, q.layer, q.r, q.c, 0.004f, 12.f, 1.6f, k)) return;
    float a[36]; int m = orientations(v, q.o, q.layer, q.r, q.c, k, a); if (!m) return;
    unsigned s = atomicAdd(cnt, (unsigned)m); for (int j = 0; j < m; j++) if (s + j < cap) { k.angle = a[j]; out[s + j] = k; } }
__global__ void k_desc(const float* P, Lay L, const Dim* D, const Kp* k, unsigned n, uint8_t* out) {
    unsigned t = blockIdx.x * blockDim.x + threadIdx.x; if (t >= n) return; Kp q = k[t]; int o = q.octave & 255;
    describe(view(P, L, D[q.b], q.b, o), q.x, q.y, q.size, q.angle, o, (q.octave >> 8) & 255, out + (size_t)t * 128); }

struct Ctx { cudaStream_t s; uint8_t* img; float *P, *tmp, *ker[NG]; int R[NG]; Dim* dim; Cand* cand; Kp *kp, *sel; uint8_t* desc; unsigned* cnt; Kp *hkp, *hsel;
    size_t nimg, nP, ntmp; unsigned ccap, kcap, scap; double t[4]; };
extern "C" int gs_new(Ctx** out, long long img_bytes, long long pyr_floats, long long tmp_floats, unsigned ccap, unsigned kcap, unsigned scap) {
    Ctx* c = new Ctx(); CK(cudaStreamCreate(&c->s)); c->nimg = img_bytes; c->nP = pyr_floats; c->ntmp = tmp_floats; c->ccap = ccap; c->kcap = kcap; c->scap = scap;
    CK(cudaMalloc(&c->img, img_bytes)); CK(cudaMalloc(&c->P, pyr_floats * 4)); CK(cudaMalloc(&c->tmp, tmp_floats * 4)); CK(cudaMalloc(&c->dim, 4096 * sizeof(Dim)));
    CK(cudaMalloc(&c->cand, (size_t)ccap * sizeof(Cand))); CK(cudaMalloc(&c->kp, (size_t)kcap * sizeof(Kp))); CK(cudaMalloc(&c->sel, (size_t)scap * sizeof(Kp)));
    CK(cudaMalloc(&c->desc, (size_t)scap * 128)); CK(cudaMalloc(&c->cnt, 8)); CK(cudaMallocHost(&c->hkp, (size_t)kcap * sizeof(Kp))); CK(cudaMallocHost(&c->hsel, (size_t)scap * sizeof(Kp)));
    auto sg = sigmas(); for (int i = 0; i < NG; i++) { auto k = gauss_kernel(sg[i]); c->R[i] = k.size() / 2; CK(cudaMalloc(&c->ker[i], k.size() * 4)); CK(cudaMemcpy(c->ker[i], k.data(), k.size() * 4, cudaMemcpyHostToDevice)); }
    *out = c; return 0; }
// imgs: B images padded to H x W. Results are compact: counts[b] keypoints per image, in order. Returns the total, -1/-2/-3 when a buffer is too small, -100 on a CUDA error.
extern "C" int gs_extract(Ctx* c, const uint8_t* imgs, const int* w, const int* h, int B, int H, int W, int n, int bal, int block, float lim, int* counts, float* okp, uint8_t* odesc, int cap, int threads) {
    Lay L; L.B = B; L.no = 0; long long tot = 0; std::vector<Dim> D(B); double t0 = omp_get_wtime();
    for (int b = 0; b < B; b++) { Dim& d = D[b]; int cw = 2 * w[b], ch = 2 * h[b]; d.no = std::min(noctaves(cw, ch), MAXOCT); for (int o = 0; o < MAXOCT; o++) { d.w[o] = cw; d.h[o] = ch; cw /= 2; ch /= 2; if (o < d.no && (d.w[o] < 1 || d.h[o] < 1)) d.no = o; } L.no = std::max(L.no, d.no); }
    for (int o = 0, cw = 2 * W, ch = 2 * H; o < L.no; o++, cw = std::max(1, cw / 2), ch = std::max(1, ch / 2)) { L.W[o] = cw; L.H[o] = ch; L.off[o] = tot; tot += (long long)cw * ch * NG * B; }
    if ((size_t)tot > c->nP || (size_t)B * H * W > c->nimg || (size_t)B * L.W[0] * L.H[0] > c->ntmp || B > 4096) return -1;
    CK(cudaMemcpyAsync(c->img, imgs, (size_t)B * H * W, cudaMemcpyHostToDevice, c->s)); CK(cudaMemcpyAsync(c->dim, D.data(), B * sizeof(Dim), cudaMemcpyHostToDevice, c->s)); CK(cudaMemsetAsync(c->cnt, 0, 8, c->s));
    for (int o = 0; o < L.no; o++) { int cw = L.W[o], ch = L.H[o]; long long one = (long long)cw * ch, st = one * NG; float* P = c->P + L.off[o]; dim3 gr((cw + 127) / 128, ch, B), gc((cw + 31) / 32, (ch + 31) / 32, B);
        for (int i = 0; i < NG; i++) { const float* src = i ? P + one * (i - 1) : c->tmp; long long ss = i ? st : one;
            if (i == 0 && o > 0) { k_down<<<gr, 128, 0, c->s>>>(c->P, L, c->dim, o); continue; }
            if (i == 0) { k_up<<<gr, 128, 0, c->s>>>(c->img, c->tmp, L, c->dim, H, W);     // upscale, then blur through layer 1 as scratch
                k_row<<<gr, 128, 0, c->s>>>(c->tmp, P + one, one, st, cw, o, c->dim, c->ker[0], c->R[0]); k_col<<<gc, 1024, 0, c->s>>>(P + one, P, st, st, cw, o, c->dim, c->ker[0], c->R[0]); continue; }
            k_row<<<gr, 128, 0, c->s>>>(src, c->tmp, ss, one, cw, o, c->dim, c->ker[i], c->R[i]); k_col<<<gc, 1024, 0, c->s>>>(c->tmp, P + one * i, one, st, cw, o, c->dim, c->ker[i], c->R[i]); }
        k_ext<<<dim3((cw + 127) / 128, ch, B * NL), 128, 0, c->s>>>(c->P, L, c->dim, o, c->cand, c->cnt, c->ccap); }
    unsigned nc[2]; CK(cudaMemcpyAsync(nc, c->cnt, 8, cudaMemcpyDeviceToHost, c->s)); CK(cudaStreamSynchronize(c->s)); if (nc[0] > c->ccap) return -2;
    double t1 = omp_get_wtime(); c->t[0] += t1 - t0;
    if (nc[0]) k_ref<<<(nc[0] + 127) / 128, 128, 0, c->s>>>(c->P, L, c->dim, c->cand, nc[0], c->kp, c->cnt + 1, c->kcap);
    CK(cudaMemcpyAsync(nc, c->cnt, 8, cudaMemcpyDeviceToHost, c->s)); CK(cudaStreamSynchronize(c->s)); if (nc[1] > c->kcap) return -2;
    CK(cudaMemcpyAsync(c->hkp, c->kp, (size_t)nc[1] * sizeof(Kp), cudaMemcpyDeviceToHost, c->s)); CK(cudaStreamSynchronize(c->s)); double t2 = omp_get_wtime(); c->t[1] += t2 - t1;
    std::vector<int> beg(B + 1, 0); for (unsigned i = 0; i < nc[1]; i++) beg[c->hkp[i].b + 1]++; for (int b = 0; b < B; b++) beg[b + 1] += beg[b];
    std::vector<Kp> by(nc[1]); { auto p = beg; for (unsigned i = 0; i < nc[1]; i++) by[p[c->hkp[i].b]++] = c->hkp[i]; }
    std::vector<std::vector<Kp>> S(B);
    #pragma omp parallel for schedule(dynamic, 4) num_threads(threads)
    for (int b = 0; b < B; b++) S[b] = choose(by.data() + beg[b], beg[b + 1] - beg[b], imgs + (size_t)b * H * W, w[b], h[b], W, n, bal, block, lim);
    int T = 0; for (int b = 0; b < B; b++) { counts[b] = S[b].size(); if (T + counts[b] > cap || (unsigned)(T + counts[b]) > c->scap) return -3;
        for (auto& q : S[b]) { q.b = b; c->hsel[T] = q; okp[T * 4] = q.x; okp[T * 4 + 1] = q.y; okp[T * 4 + 2] = q.size; okp[T * 4 + 3] = (float)(q.angle * (3.14159265358979323846 / 180)); T++; } }
    double t3 = omp_get_wtime(); c->t[2] += t3 - t2; if (!T) return 0;
    CK(cudaMemcpyAsync(c->sel, c->hsel, (size_t)T * sizeof(Kp), cudaMemcpyHostToDevice, c->s)); k_desc<<<(T + 63) / 64, 64, 0, c->s>>>(c->P, L, c->dim, c->sel, T, c->desc);
    CK(cudaMemcpyAsync(odesc, c->desc, (size_t)T * 128, cudaMemcpyDeviceToHost, c->s)); CK(cudaStreamSynchronize(c->s)); CK(cudaGetLastError()); c->t[3] += omp_get_wtime() - t3; return T; }
extern "C" int gs_free(Ctx* c) { CK(cudaStreamSynchronize(c->s)); void* d[] = {c->img, c->P, c->tmp, c->dim, c->cand, c->kp, c->sel, c->desc, c->cnt}; for (void* x : d) CK(cudaFree(x)); for (int i = 0; i < NG; i++) CK(cudaFree(c->ker[i]));
    CK(cudaFreeHost(c->hkp)); CK(cudaFreeHost(c->hsel)); CK(cudaStreamDestroy(c->s)); delete c; return 0; }
extern "C" void gs_times(Ctx* c, double* t) { for (int i = 0; i < 4; i++) { t[i] = c->t[i]; c->t[i] = 0; } }

// ---- inverted-list scan: one warp per query, lane l keeps the l-th entry of the running top-k (k <= 32)
__device__ __forceinline__ unsigned l2w(unsigned a, unsigned b) { unsigned s = 0; for (int i = 0; i < 32; i += 8) { int d = (int)((a >> i) & 255) - (int)((b >> i) & 255); s += d * d; } return s; }
__device__ __forceinline__ unsigned wmax(unsigned v) { for (int s = 16; s; s >>= 1) v = max(v, __shfl_xor_sync(~0u, v, s)); return v; }
__global__ void k_scan(const unsigned* db, const long long* off, const int* cnt, const uint8_t* Q, const int* cell, const int* order, int nq, int K, unsigned* dist, int* id) {
    __shared__ unsigned qs[8][32]; int g = threadIdx.x >> 5, l = threadIdx.x & 31; long long w = (long long)blockIdx.x * 8 + g; if (w >= nq) return;
    int q = order[w]; int n = cnt[cell[q]]; if (!n) return; long long b0 = off[cell[q]];      // off is a multiple of 32
    qs[g][l] = ((const unsigned*)(Q + (size_t)q * 128))[l]; __syncwarp(); const unsigned* qq = qs[g];
    unsigned d = l < K ? dist[(size_t)q * K + l] : 0, worst; int e = l < K ? id[(size_t)q * K + l] : -1; worst = wmax(d);
    for (int b = 0; b < n; b += 32) { unsigned c = 0; const unsigned* p = db + (b0 + b) * 32 + l;
        #pragma unroll
        for (int i = 0; i < 32; i++) c += l2w(p[i * 32], qq[i]);
        if (b + l >= n) c = ~0u;
        unsigned m = __ballot_sync(~0u, c < worst);
        while (m) { int s = __ffs(m) - 1; m &= m - 1; unsigned nd = __shfl_sync(~0u, c, s); if (nd >= worst) continue;
            int hl = __ffs(__ballot_sync(~0u, l < K && d == worst)) - 1; if (l == hl) { d = nd; e = (int)(b0 + b + s); } worst = wmax(l < K ? d : 0u); } }
    if (l < K) { dist[(size_t)q * K + l] = d; id[(size_t)q * K + l] = e; } }
extern "C" int g_scan(const unsigned* db, const long long* off, const int* cnt, const uint8_t* Q, const int* cell, const int* order, int nq, int K, unsigned* dist, int* id) {
    k_scan<<<(nq + 7) / 8, 256>>>(db, off, cnt, Q, cell, order, nq, K, dist, id); CK(cudaGetLastError()); return 0; }

// ---- ratio matching of many panel pairs: for each descriptor of B (reordered for the variant) the two best in A, on unit vectors
struct Pair { long long a, b; int na, nb, var, out; };       // offsets into the descriptor array; out = first row of this pair's answers
__global__ void k_match(const unsigned* XA, const float* ia, const uint8_t* X, const float* inv, const Pair* pr, const int* row2pair, const uint8_t* perm, int n, float r2, int* ans) {
    __shared__ unsigned qs[8][32]; int g = threadIdx.x >> 5, l = threadIdx.x & 31; long long w = (long long)blockIdx.x * 8 + g; if (w >= n) return;
    Pair p = pr[row2pair[w]]; int q = (int)(w - p.out); const uint8_t* qb = X + (p.b + q) * 128; const uint8_t* pm = perm + p.var * 128;
    qs[g][l] = qb[pm[l * 4]] | qb[pm[l * 4 + 1]] << 8 | qb[pm[l * 4 + 2]] << 16 | (unsigned)qb[pm[l * 4 + 3]] << 24; __syncwarp(); const unsigned* qq = qs[g];
    float iq = inv[p.b + q], s1 = -2, s2 = -2; int i1 = -1;
    for (int j = l; j < p.na; j += 32) { const unsigned* t = XA + (p.a + j - l) * 32 + l; unsigned s = 0;     // p.a is a multiple of 32
        #pragma unroll
        for (int i = 0; i < 32; i++) { unsigned a = t[i * 32], b = qq[i]; s += (a & 255) * (b & 255) + ((a >> 8) & 255) * ((b >> 8) & 255) + ((a >> 16) & 255) * ((b >> 16) & 255) + (a >> 24) * (b >> 24); }
        float v = (float)s * iq * ia[p.a + j]; if (v > s1) { s2 = s1; s1 = v; i1 = j; } else if (v > s2) s2 = v; }
    for (int s = 16; s; s >>= 1) { float o1 = __shfl_xor_sync(~0u, s1, s), o2 = __shfl_xor_sync(~0u, s2, s); int oi = __shfl_xor_sync(~0u, i1, s);
        if (o1 > s1 || (o1 == s1 && oi >= 0 && (i1 < 0 || oi < i1))) { s2 = fmaxf(s1, o2); s1 = o1; i1 = oi; } else s2 = fmaxf(s2, o1); }
    if (l == 0) ans[w] = (i1 >= 0 && (2 - 2 * s1) < r2 * (2 - 2 * fmaxf(s2, -1.f))) ? i1 : -1; }
extern "C" int g_match(const unsigned* XA, const float* ia, const uint8_t* X, const float* inv, const Pair* pr, const int* row2pair, const uint8_t* perm, int n, float r2, int* ans) {
    k_match<<<(n + 7) / 8, 256>>>(XA, ia, X, inv, pr, row2pair, perm, n, r2, ans); CK(cudaGetLastError()); return 0; }
