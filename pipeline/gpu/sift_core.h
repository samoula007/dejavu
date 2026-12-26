// Port of OpenCV 5.0 SIFT (Apache-2.0, modules/features/src/sift.*). Same steps, same float arithmetic; compiles for CPU and CUDA.
#pragma once
#include <cmath>
#include <cstdint>
#include <cfloat>
#include <cstring>
#ifdef __CUDACC__
#define HD __host__ __device__ inline
#else
#define HD inline
#endif
static const int NL = 3, NG = NL + 3, MAXOCT = 10;
struct Cand { int b, o, layer, r, c; };
struct Kp { float x, y, size, angle, resp; int octave; int b; };          // x,y,size in the doubled image, as OpenCV before its final scaling
struct Oct { const float* g; int stride, w, h; long long lsz; };           // Gaussian layers 0..5 of one image at one octave
HD int rnd(float v) { return (int)rintf(v); }
HD float G(const Oct& v, int i, int r, int c) { return v.g[i * v.lsz + (long long)r * v.stride + c]; }
HD float D(const Oct& v, int i, int r, int c) { return G(v, i + 1, r, c) - G(v, i, r, c); }
HD int reflect101(int p, int n) { if (n == 1) return 0; while (p < 0 || p >= n) p = p < 0 ? -p : 2 * n - 2 - p; return p; }
// 2x bilinear upscale with half-pixel centres (cv::resize INTER_LINEAR; SIFT_create's default, enable_precise_upscale=false)
HD float upscaled(const uint8_t* g, int w, int h, int stride, int y, int x) {
    int xa = (x - 1) >> 1, ya = (y - 1) >> 1, xb = xa + 1, yb = ya + 1; float fx = (x & 1) ? 0.25f : 0.75f, fy = (y & 1) ? 0.25f : 0.75f;
    if (xa < 0) xa = 0; if (ya < 0) ya = 0; if (xb > w - 1) xb = w - 1; if (yb > h - 1) yb = h - 1;
    float t = g[(long long)ya * stride + xa] * (1 - fx) + g[(long long)ya * stride + xb] * fx, u = g[(long long)yb * stride + xa] * (1 - fx) + g[(long long)yb * stride + xb] * fx;
    return t * (1 - fy) + u * fy;
}
HD int noctaves(int w2, int h2) { return (int)rint(log((double)(w2 < h2 ? w2 : h2)) / log(2.) - 2) + 1; }

HD float atan2deg(float y, float x) {
    const float s = (float)(180 / 3.1415926535897932384626433832795);
    const float p1 = 0.9997878412794807f * s, p3 = -0.3258083974640975f * s, p5 = 0.1555786518463281f * s, p7 = -0.04432655554792128f * s;
    float ax = fabsf(x), ay = fabsf(y), a, c, c2;
    if (ax >= ay) { c = ay / (ax + (float)DBL_EPSILON); c2 = c * c; a = (((p7 * c2 + p5) * c2 + p3) * c2 + p1) * c; }
    else { c = ax / (ay + (float)DBL_EPSILON); c2 = c * c; a = 90.f - (((p7 * c2 + p5) * c2 + p3) * c2 + p1) * c; }
    if (x < 0) a = 180.f - a;
    if (y < 0) a = 360.f - a;
    return a;
}
HD bool is_extremum(const Oct& v, int i, int r, int c) {
    float val = D(v, i, r, c);
    if (val > 0) {
        for (int l = 0; l < 3; l++) { int k = l == 0 ? i : l == 1 ? i - 1 : i + 1;
            for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) if (D(v, k, r + y, c + x) > val) return false; }
        return true;
    } else if (val < 0) {
        for (int l = 0; l < 3; l++) { int k = l == 0 ? i : l == 1 ? i - 1 : i + 1;
            for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) if (D(v, k, r + y, c + x) < val) return false; }
        return true;
    }
    return false;
}
HD bool refine(const Oct& v, int o, int& layer, int& r, int& c, float contrast, float edge, float sigma, Kp& k) {
    const float is = 1.f / 255, ds = is * 0.5f, ss = is, cs = is * 0.25f;
    float xi = 0, xr = 0, xc = 0; int i = 0;
    for (; i < 5; i++) {
        float d0 = (D(v, layer, r, c + 1) - D(v, layer, r, c - 1)) * ds, d1 = (D(v, layer, r + 1, c) - D(v, layer, r - 1, c)) * ds,
              d2 = (D(v, layer + 1, r, c) - D(v, layer - 1, r, c)) * ds;
        float v2 = D(v, layer, r, c) * 2;
        float dxx = (D(v, layer, r, c + 1) + D(v, layer, r, c - 1) - v2) * ss, dyy = (D(v, layer, r + 1, c) + D(v, layer, r - 1, c) - v2) * ss;
        float dss = (D(v, layer + 1, r, c) + D(v, layer - 1, r, c) - v2) * ss;
        float dxy = (D(v, layer, r + 1, c + 1) - D(v, layer, r + 1, c - 1) - D(v, layer, r - 1, c + 1) + D(v, layer, r - 1, c - 1)) * cs;
        float dxs = (D(v, layer + 1, r, c + 1) - D(v, layer + 1, r, c - 1) - D(v, layer - 1, r, c + 1) + D(v, layer - 1, r, c - 1)) * cs;
        float dys = (D(v, layer + 1, r + 1, c) - D(v, layer + 1, r - 1, c) - D(v, layer - 1, r + 1, c) + D(v, layer - 1, r - 1, c)) * cs;
        // Cramer's rule, as cv::Matx33f::solve
        double det = (double)dxx * (dyy * dss - dys * dys) - (double)dxy * (dxy * dss - dys * dxs) + (double)dxs * (dxy * dys - dyy * dxs);
        float X0 = 0, X1 = 0, X2 = 0, d = (float)det;
        if (d != 0) { d = 1 / d;
            X0 = d * (d0 * (dyy * dss - dys * dys) - dxy * (d1 * dss - dys * d2) + dxs * (d1 * dys - dyy * d2));
            X1 = d * (dxx * (d1 * dss - dys * d2) - d0 * (dxy * dss - dys * dxs) + dxs * (dxy * d2 - d1 * dxs));
            X2 = d * (dxx * (dyy * d2 - d1 * dys) - dxy * (dxy * d2 - d1 * dxs) + d0 * (dxy * dys - dyy * dxs)); }
        xi = -X2; xr = -X1; xc = -X0;
        if (fabsf(xi) < 0.5f && fabsf(xr) < 0.5f && fabsf(xc) < 0.5f) break;
        const float big = (float)(2147483647 / 3);
        if (!(fabsf(xi) <= big && fabsf(xr) <= big && fabsf(xc) <= big)) return false;
        c += rnd(xc); r += rnd(xr); layer += rnd(xi);
        if (layer < 1 || layer > NL || c < 5 || c >= v.w - 5 || r < 5 || r >= v.h - 5) return false;
    }
    if (i >= 5) return false;
    float d0 = (D(v, layer, r, c + 1) - D(v, layer, r, c - 1)) * ds, d1 = (D(v, layer, r + 1, c) - D(v, layer, r - 1, c)) * ds,
          d2 = (D(v, layer + 1, r, c) - D(v, layer - 1, r, c)) * ds;
    float t = d0 * xc + d1 * xr + d2 * xi, contr = D(v, layer, r, c) * is + t * 0.5f;
    if (fabsf(contr) * NL < contrast) return false;
    float v2 = D(v, layer, r, c) * 2.f;
    float dxx = (D(v, layer, r, c + 1) + D(v, layer, r, c - 1) - v2) * ss, dyy = (D(v, layer, r + 1, c) + D(v, layer, r - 1, c) - v2) * ss;
    float dxy = (D(v, layer, r + 1, c + 1) - D(v, layer, r + 1, c - 1) - D(v, layer, r - 1, c + 1) + D(v, layer, r - 1, c - 1)) * cs;
    float tr = dxx + dyy, det = dxx * dyy - dxy * dxy;
    if (det <= 0 || tr * tr * edge >= (edge + 1) * (edge + 1) * det) return false;
    k.x = (c + xc) * (1 << o); k.y = (r + xr) * (1 << o);
    k.octave = o + (layer << 8) + ((int)rint((xi + 0.5) * 255) << 16);
    k.size = sigma * powf(2.f, (layer + xi) / NL) * (1 << o) * 2;
    k.resp = fabsf(contr);
    return true;
}
HD float ori_hist(const Oct& v, int layer, int px, int py, int radius, float sigma, float* hist) {
    const int n = 36; float es = -1.f / (2.f * sigma * sigma), tb[40]; float* t = tb + 2;
    for (int i = 0; i < 40; i++) tb[i] = 0;
    for (int i = -radius; i <= radius; i++) { int y = py + i; if (y <= 0 || y >= v.h - 1) continue;
        for (int j = -radius; j <= radius; j++) { int x = px + j; if (x <= 0 || x >= v.w - 1) continue;
            float dx = G(v, layer, y, x + 1) - G(v, layer, y, x - 1), dy = G(v, layer, y - 1, x) - G(v, layer, y + 1, x);
            float w = expf((i * i + j * j) * es), ori = atan2deg(dy, dx), mag = sqrtf(dx * dx + dy * dy);
            int bin = rnd((n / 360.f) * ori); if (bin >= n) bin -= n; if (bin < 0) bin += n;
            t[bin] += w * mag; } }
    t[-1] = t[n - 1]; t[-2] = t[n - 2]; t[n] = t[0]; t[n + 1] = t[1];
    float m = 0;
    for (int i = 0; i < n; i++) { hist[i] = (t[i - 2] + t[i + 2]) * (1.f / 16.f) + (t[i - 1] + t[i + 1]) * (4.f / 16.f) + t[i] * (6.f / 16.f);
        if (i == 0 || hist[i] > m) m = hist[i]; }
    return m;
}
// Orientation peaks of a refined keypoint; returns how many (at most 36 angles written)
HD int orientations(const Oct& v, int o, int layer, int r, int c, const Kp& k, float* ang) {
    float hist[36], scl = k.size * 0.5f / (1 << o);
    float omax = ori_hist(v, layer, c, r, rnd(4.5f * scl), 1.5f * scl, hist), thr = omax * 0.8f; int m = 0;
    for (int j = 0; j < 36; j++) { int l = j > 0 ? j - 1 : 35, q = j < 35 ? j + 1 : 0;
        if (hist[j] > hist[l] && hist[j] > hist[q] && hist[j] >= thr) {
            float bin = j + 0.5f * (hist[l] - hist[q]) / (hist[l] - 2 * hist[j] + hist[q]);
            bin = bin < 0 ? 36 + bin : bin >= 36 ? bin - 36 : bin;
            float a = 360.f - (float)((360.f / 36) * bin); if (fabsf(a - 360.f) < FLT_EPSILON) a = 0.f;
            ang[m++] = a; } }
    return m;
}
// RootSIFT descriptor (uint8, value*512) of a keypoint; x,y,size already in image coordinates (halved)
HD void describe(const Oct& v, float x, float y, float size, float kangle, int o, int layer, uint8_t* out) {
    const int d = 4, n = 8; float scale = o >= 1 ? 1.f / (1 << (o - 1)) : 2.f;
    float px = x * scale, py = y * scale, scl = size * scale * 0.5f, ori = 360.f - kangle; if (fabsf(ori - 360.f) < FLT_EPSILON) ori = 0.f;
    int cx = rnd(px), cy = rnd(py); float ct = cosf(ori * (float)(3.1415926535897932384626433832795 / 180)), st = sinf(ori * (float)(3.1415926535897932384626433832795 / 180));
    float bpr = n / 360.f, es = -1.f / (d * d * 0.5f), hw = 3.f * scl; int rad = rnd(hw * 1.4142135623730951f * (d + 1) * 0.5f);
    int diag = (int)sqrt((double)v.w * v.w + (double)v.h * v.h); if (rad > diag) rad = diag; ct /= hw; st /= hw;
    float hist[6 * 6 * 10]; for (int i = 0; i < 360; i++) hist[i] = 0;
    for (int i = -rad; i <= rad; i++) { int r = cy + i; if (r <= 0 || r >= v.h - 1) continue;
        for (int j = -rad; j <= rad; j++) {
            float cr = j * ct - i * st, rr = j * st + i * ct, rb = rr + d / 2 - 0.5f, cb = cr + d / 2 - 0.5f; int c = cx + j;
            if (!(rb > -1 && rb < d && cb > -1 && cb < d && c > 0 && c < v.w - 1)) continue;
            float dx = G(v, layer, r, c + 1) - G(v, layer, r, c - 1), dy = G(v, layer, r - 1, c) - G(v, layer, r + 1, c);
            float mag = sqrtf(dx * dx + dy * dy) * expf((cr * cr + rr * rr) * es), ob = (atan2deg(dy, dx) - ori) * bpr;
            int r0 = (int)floorf(rb), c0 = (int)floorf(cb), o0 = (int)floorf(ob); rb -= r0; cb -= c0; ob -= o0;
            if (o0 < 0) o0 += n; if (o0 >= n) o0 -= n;
            float r1 = mag * rb, rz = mag - r1, a11 = r1 * cb, a10 = r1 - a11, a01 = rz * cb, a00 = rz - a01;
            float b111 = a11 * ob, b101 = a10 * ob, b011 = a01 * ob, b001 = a00 * ob; float* h = hist + ((r0 + 1) * 6 + c0 + 1) * 10 + o0;
            h[0] += a00 - b001; h[1] += b001; h[10] += a01 - b011; h[11] += b011; h[60] += a10 - b101; h[61] += b101; h[70] += a11 - b111; h[71] += b111;
        } }
    float raw[128], n2 = 0;
    for (int i = 0; i < 4; i++) for (int j = 0; j < 4; j++) { float* h = hist + ((i + 1) * 6 + j + 1) * 10; h[0] += h[8]; h[1] += h[9];
        for (int k = 0; k < 8; k++) { raw[(i * 4 + j) * 8 + k] = h[k]; n2 += h[k] * h[k]; } }
    float thr = sqrtf(n2) * 0.2f; n2 = 0;
    for (int k = 0; k < 128; k++) { if (raw[k] > thr) raw[k] = thr; n2 += raw[k] * raw[k]; }
    float nr = sqrtf(n2); nr = 512.f / (nr > FLT_EPSILON ? nr : FLT_EPSILON); float sum = 0;
    for (int k = 0; k < 128; k++) { float q = rintf(raw[k] * nr); raw[k] = q > 255 ? 255 : q; sum += raw[k]; }
    if (sum < 1e-6f) sum = 1e-6f;
    for (int k = 0; k < 128; k++) { float q = rintf(sqrtf(raw[k] / sum) * 512.f); out[k] = (uint8_t)(q > 255 ? 255 : q); }
}
