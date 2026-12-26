export interface View { z: number; x: number; y: number }
export const HOME: View = { z: 1, x: 0, y: 0 };
export const MAX_ZOOM = 8;
/** x and y are the shift of the image as a share of its pane; the picture never leaves the pane. */
export function clamp(v: View): View {
  const z = Math.min(MAX_ZOOM, Math.max(1, v.z)), lim = (z - 1) / 2;
  return { z, x: Math.min(lim, Math.max(-lim, v.x)) || 0, y: Math.min(lim, Math.max(-lim, v.y)) || 0 };
}
/** Zoom by `factor` while the spot at (px, py), measured from the pane centre as a share of the pane, stays put. */
export function zoomAt(v: View, factor: number, px = 0, py = 0): View {
  const z = Math.min(MAX_ZOOM, Math.max(1, v.z * factor)), k = z / v.z;
  return clamp({ z, x: px - (px - v.x) * k, y: py - (py - v.y) * k });
}
/** Where a point of the image (0 to 1) appears in a pane of the given size, for an image fitted inside it. */
export function project(v: View, pane: { w: number; h: number }, img: { w: number; h: number }, px: number, py: number): [number, number] {
  const s = Math.min(pane.w / img.w, pane.h / img.h), w = img.w * s, h = img.h * s;
  return [pane.w * (0.5 + v.x) + (px - 0.5) * w * v.z, pane.h * (0.5 + v.y) + (py - 0.5) * h * v.z];
}
