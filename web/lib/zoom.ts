export interface View { z: number; x: number; y: number }
/** Where a point of the image (0 to 1) appears in a pane of the given size, for an image fitted inside it. */
export function project(v: View, pane: { w: number; h: number }, img: { w: number; h: number }, px: number, py: number): [number, number] {
  const s = Math.min(pane.w / img.w, pane.h / img.h), w = img.w * s, h = img.h * s;
  return [pane.w * (0.5 + v.x) + (px - 0.5) * w * v.z, pane.h * (0.5 + v.y) + (py - 0.5) * h * v.z];
}
