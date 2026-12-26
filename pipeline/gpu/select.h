// CPU side of features.extract(): OpenCV's duplicate removal and retainBest, then mfcir's fallback, texture test and balanced choice.
#pragma once
#include <algorithm>
#include <vector>
#include "sift_core.h"
static bool kp_less(const Kp& a, const Kp& b) {
    if (a.x != b.x) return a.x < b.x; if (a.y != b.y) return a.y < b.y; if (a.size != b.size) return a.size > b.size;
    if (a.angle != b.angle) return a.angle < b.angle; if (a.resp != b.resp) return a.resp > b.resp; return a.octave > b.octave;
}
static std::vector<Kp> retain(const Kp* k, int n, float contrast, int m) {
    std::vector<Kp> v; v.reserve(n);
    for (int i = 0; i < n; i++) if (!(k[i].resp * NL < contrast)) v.push_back(k[i]);
    if (v.size() >= 2) { std::sort(v.begin(), v.end(), kp_less); size_t i = 0;
        for (size_t j = 1; j < v.size(); j++) if (v[i].x != v[j].x || v[i].y != v[j].y || v[i].size != v[j].size || v[i].angle != v[j].angle) v[++i] = v[j];
        v.resize(i + 1); }
    if ((int)v.size() > m) { std::nth_element(v.begin(), v.begin() + m - 1, v.end(), [](const Kp& a, const Kp& b) { return a.resp > b.resp; });
        float t = v[m - 1].resp; auto e = std::partition(v.begin() + m, v.end(), [t](const Kp& a) { return a.resp >= t; }); v.resize(e - v.begin()); }
    return v;
}
static std::vector<uint8_t> natural_map(const uint8_t* g, int w, int h, int stride, int b, float limit, int& bw, int& bh) {
    bh = std::max(1, h / b); bw = std::max(1, w / b); std::vector<uint8_t> ok(bw * bh, 1);
    if (h < b || w < b) return ok;
    for (int r = 0; r < bh; r++) for (int c = 0; c < bw; c++) { int hist[256] = {0}, n = b * b; double s = 0, s2 = 0;
        for (int y = 0; y < b; y++) { const uint8_t* p = g + (size_t)(r * b + y) * stride + c * b; for (int x = 0; x < b; x++) { hist[p[x]]++; s += p[x]; s2 += (double)p[x] * p[x]; } }
        double sd = std::sqrt(std::max(0., s2 / n - (s / n) * (s / n))); int a = -1, z = -1, cum = 0;
        for (int i = 0; i < 256; i++) { cum += hist[i]; if (a < 0 && cum >= (n + 1) / 2) a = i; if (z < 0 && cum >= n / 2 + 1) { z = i; break; } }
        double med = 0.5 * (a + z), t = 0.25 * sd + 0.5; int near = 0; for (int i = 0; i < 256; i++) if (std::fabs(i - med) < t) near += hist[i];
        ok[r * bw + c] = (double)near / n < limit; }
    return ok;
}
// Final keypoints of one image, coordinates in image pixels. Same rules and order as features.extract(g, n, balance, block, limit).
static std::vector<Kp> choose(const Kp* k, int cnt, const uint8_t* g, int w, int h, int stride, int n, int balance, int block, float limit) {
    int m = balance ? n * 4 : n; std::vector<Kp> v = retain(k, cnt, 0.015f, m);
    if ((int)v.size() < std::min(150, n)) v = retain(k, cnt, 0.004f, m);
    int bw, bh; auto nat = natural_map(g, w, h, stride, block, limit, bw, bh); std::vector<Kp> p; p.reserve(v.size());
    for (auto& q : v) { q.x *= 0.5f; q.y *= 0.5f; q.size *= 0.5f;
        if (q.x > 3 && q.y > 3 && q.x < w - 4 && q.y < h - 4 && nat[std::min((int)(q.y / block), bh - 1) * bw + std::min((int)(q.x / block), bw - 1)]) p.push_back(q); }
    if (!balance || (int)p.size() <= n) return p;
    std::vector<float> s; for (auto& q : p) s.push_back(q.size); std::sort(s.begin(), s.end());
    auto qt = [&](double f) { double t = f * (s.size() - 1); size_t i = (size_t)t; double a = s[i], z = s[std::min(i + 1, s.size() - 1)]; return a + (z - a) * (t - i); };
    double q1 = qt(1. / 3), q2 = qt(2. / 3); int N = p.size(); std::vector<int> ord(N), rank(N), seen(balance * balance * 3, 0);
    for (int i = 0; i < N; i++) ord[i] = i;
    std::stable_sort(ord.begin(), ord.end(), [&](int a, int b) { return p[a].resp > p[b].resp; });
    for (int i : ord) { int band = (p[i].size >= q1) + (p[i].size >= q2);
        int cy = std::min((int)std::floor(p[i].y * balance / h), balance - 1), cx = std::min((int)std::floor(p[i].x * balance / w), balance - 1);
        rank[i] = seen[(cy * balance + cx) * 3 + band]++; }
    for (int i = 0; i < N; i++) ord[i] = i;
    std::stable_sort(ord.begin(), ord.end(), [&](int a, int b) { return rank[a] != rank[b] ? rank[a] < rank[b] : p[a].resp > p[b].resp; });
    std::vector<Kp> r; for (int i = 0; i < n; i++) r.push_back(p[ord[i]]);
    return r;
}
static std::vector<float> gauss_kernel(double s) {
    int n = (int)rint(s * 4 * 2 + 1) | 1; std::vector<double> k(n); double t = 0; for (int i = 0; i < n; i++) { double x = i - (n - 1) * 0.5; t += k[i] = std::exp(-0.5 * x * x / (s * s)); }
    std::vector<float> f(n); for (int i = 0; i < n; i++) f[i] = (float)(k[i] / t); return f;
}
static std::vector<double> sigmas() { std::vector<double> s(NG); s[0] = sqrtf(std::max(1.6f * 1.6f - 0.5f * 0.5f * 4, 0.01f)); double k = std::pow(2., 1. / NL);
    for (int i = 1; i < NG; i++) { double a = std::pow(k, i - 1) * 1.6, b = a * k; s[i] = std::sqrt(b * b - a * a); } return s; }
