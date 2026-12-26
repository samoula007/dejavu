import type { Tone } from "./types.ts";

/**
 * The search tool fills the area an aligned image does not cover with flat mid-grey.
 * Find that fill by growing inwards from the edges, so grey inside the picture is never touched.
 * Returns 1 for fill, 0 for picture.
 */
export function fillMask(rgb: Uint8Array, w: number, h: number, tolerance = 14, trim = 3): Uint8Array {
  const n = w * h, mask = new Uint8Array(n), stack = new Int32Array(n);
  let top = 0;
  const grey = (i: number) => {
    const j = i * 3;
    return Math.abs(rgb[j]! - 128) <= tolerance && Math.abs(rgb[j + 1]! - 128) <= tolerance && Math.abs(rgb[j + 2]! - 128) <= tolerance;
  };
  const push = (i: number) => { if (!mask[i] && grey(i)) { mask[i] = 1; stack[top++] = i; } };
  for (let x = 0; x < w; x++) { push(x); push((h - 1) * w + x); }
  for (let y = 0; y < h; y++) { push(y * w); push(y * w + w - 1); }
  while (top > 0) {
    const i = stack[--top]!, x = i % w;
    if (x > 0) push(i - 1);
    if (x < w - 1) push(i + 1);
    if (i >= w) push(i - w);
    if (i < n - w) push(i + w);
  }
  let filled = 0;
  for (let i = 0; i < n; i++) filled += mask[i]!;
  // A handful of grey edge pixels is picture, not fill.
  if (filled < n * 0.004) return new Uint8Array(n);
  // Grey areas at the picture's own edge let the fill leak in. A warped picture is always convex, so
  // take the outline of everything that was not filled, pull it in slightly, and fill only outside it.
  const hull = outline(mask, w, h);
  if (hull.length < 3) return new Uint8Array(n);
  const out = new Uint8Array(n);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    for (let k = 0; k < hull.length; k++) {
      const [ax, ay] = hull[k]!, [bx, by] = hull[(k + 1) % hull.length]!, len = Math.hypot(bx - ax, by - ay);
      // Sides that lie on the frame itself have no seam to trim.
      const onFrame = (ax === bx && (ax === 0 || ax === w - 1)) || (ay === by && (ay === 0 || ay === h - 1));
      if (((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / len < (onFrame ? 0 : trim)) { out[y * w + x] = 1; break; }
    }
  }
  return out;
}

/** Convex outline of the unfilled pixels, ignoring isolated specks. */
function outline(mask: Uint8Array, w: number, h: number): [number, number][] {
  const pts: [number, number][] = [];
  for (let y = 0; y < h; y++) {
    let a = -1, b = -1, run = 0;
    for (let x = 0; x < w; x++) { run = mask[y * w + x] ? 0 : run + 1; if (run === 6) { if (a < 0) a = x - 5; } if (run >= 6) b = x; }
    if (a >= 0) pts.push([a, y], [b, y]);
  }
  pts.sort((p, q) => p[0] - q[0] || p[1] - q[1]);
  const half = (list: [number, number][]) => {
    const o: [number, number][] = [];
    for (const p of list) {
      while (o.length > 1) { const [q, r] = [o.at(-2)!, o.at(-1)!]; if ((r[0] - q[0]) * (p[1] - q[1]) - (r[1] - q[1]) * (p[0] - q[0]) <= 0) o.pop(); else break; }
      o.push(p);
    }
    o.pop();
    return o;
  };
  return pts.length < 3 ? [] : [...half(pts), ...half(pts.toReversed())];
}

export function measure(fixed: Uint8Array, moving: Uint8Array, mask: Uint8Array, w: number, h: number): { tone: Tone; cover: [number, number, number, number] } {
  let n = 0, sf = 0, sm = 0, sff = 0, smm = 0, sfm = 0, x0 = w, y0 = h, x1 = 0, y1 = 0;
  const lum = (p: Uint8Array, i: number) => (0.2126 * p[i * 3]! + 0.7152 * p[i * 3 + 1]! + 0.0722 * p[i * 3 + 2]!) / 255;
  for (let i = 0; i < w * h; i++) {
    if (mask[i]) continue;
    const a = lum(fixed, i), b = lum(moving, i), x = i % w, y = (i - x) / w;
    n++; sf += a; sm += b; sff += a * a; smm += b * b; sfm += a * b;
    if (x < x0) x0 = x;
    if (x > x1) x1 = x;
    if (y < y0) y0 = y;
    if (y > y1) y1 = y;
  }
  if (!n) return { tone: { fixedMean: 0.5, fixedSd: 0.2, movingMean: 0.5, movingSd: 0.2, correlation: 0 }, cover: [0, 0, 1, 1] };
  const mf = sf / n, mm = sm / n, sdf = Math.sqrt(Math.max(0, sff / n - mf * mf)), sdm = Math.sqrt(Math.max(0, smm / n - mm * mm));
  const r = (v: number) => Math.round(v * 1e4) / 1e4;
  return {
    tone: { fixedMean: r(mf), fixedSd: r(sdf), movingMean: r(mm), movingSd: r(sdm), correlation: sdf && sdm ? r((sfm / n - mf * mm) / (sdf * sdm)) : 0 },
    cover: [r(x0 / w), r(y0 / h), r((x1 + 1) / w), r((y1 + 1) / h)],
  };
}
