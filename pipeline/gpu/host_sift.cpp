// CPU build of the port, to check it against OpenCV without a GPU.
#include "select.h"
static void blur(const float* s, float* d, int w, int h, const std::vector<float>& k) { int R = k.size() / 2; std::vector<float> t((size_t)w * h);
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { float a = k[R] * s[y * w + x]; for (int i = 1; i <= R; i++) a += k[R + i] * (s[y * w + reflect101(x - i, w)] + s[y * w + reflect101(x + i, w)]); t[y * w + x] = a; }
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { float a = k[R] * t[y * w + x]; for (int i = 1; i <= R; i++) a += k[R + i] * (t[reflect101(y - i, h) * w + x] + t[reflect101(y + i, h) * w + x]); d[y * w + x] = a; } }
extern "C" int host_extract(const uint8_t* g, int w, int h, int n, int balance, int block, float limit, float* kp, uint8_t* desc, int cap) {
    int W = 2 * w, H = 2 * h, no = noctaves(W, H); auto sg = sigmas(); std::vector<std::vector<float>> P(no); std::vector<Oct> V(no); std::vector<float> b((size_t)W * H);
    for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) b[(size_t)y * W + x] = upscaled(g, w, h, w, y, x);
    std::vector<Kp> all;
    for (int o = 0, cw = W, ch = H; o < no; o++) { size_t L = (size_t)cw * ch; P[o].resize(L * NG);
        if (o == 0) blur(b.data(), P[0].data(), cw, ch, gauss_kernel(sg[0]));
        else { const float* s = P[o - 1].data() + (size_t)V[o - 1].lsz * NL; for (int y = 0; y < ch; y++) for (int x = 0; x < cw; x++)
            P[o][(size_t)y * cw + x] = s[(size_t)(int)(y * ((double)V[o - 1].h / ch)) * V[o - 1].w + (int)(x * ((double)V[o - 1].w / cw))]; }
        for (int i = 1; i < NG; i++) blur(P[o].data() + L * (i - 1), P[o].data() + L * i, cw, ch, gauss_kernel(sg[i]));
        V[o] = Oct{P[o].data(), cw, cw, ch, (long long)L};
        for (int i = 1; i <= NL; i++) for (int r = 5; r < ch - 5; r++) for (int c = 5; c < cw - 5; c++) if (is_extremum(V[o], i, r, c)) {
            int l = i, rr = r, cc = c; Kp k; k.b = 0; if (!refine(V[o], o, l, rr, cc, 0.004f, 12.f, 1.6f, k)) continue;
            float a[36]; int m = orientations(V[o], o, l, rr, cc, k, a); for (int j = 0; j < m; j++) { k.angle = a[j]; all.push_back(k); } }
        cw /= 2; ch /= 2; if (cw < 1 || ch < 1) { no = o + 1; break; } }
    auto s = choose(all.data(), all.size(), g, w, h, w, n, balance, block, limit); int m = std::min((int)s.size(), cap);
    for (int i = 0; i < m; i++) { auto& q = s[i]; int o = q.octave & 255, l = (q.octave >> 8) & 255; kp[i * 4] = q.x; kp[i * 4 + 1] = q.y; kp[i * 4 + 2] = q.size; kp[i * 4 + 3] = (float)(q.angle * (3.14159265358979323846 / 180));
        describe(V[o], q.x, q.y, q.size, q.angle, o, l, desc + i * 128); }
    return m;
}
