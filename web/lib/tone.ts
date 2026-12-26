import type { Tone } from "./types";
/**
 * CSS filters that bring both images to the same average brightness and contrast.
 * Published copies are often lighter or darker; without this, tone alone would look like a difference.
 */
export function toneFilters(t: Tone): { fixed: string; moving: string } {
  // Aim for the look of the fixed image, but never so dark or flat that the inks cannot be told apart.
  const aim = Math.min(0.82, Math.max(0.45, t.fixedMean)), spread = Math.min(0.26, Math.max(0.17, t.fixedSd));
  const one = (mean: number, sd: number, flip: boolean) => {
    const m = flip ? 1 - mean : mean, gain = Math.min(3, Math.max(0.6, spread / Math.max(sd, 0.01)));
    // Wanted: y = gain * x + shift. CSS only offers contrast(c), which pivots on mid-grey, and brightness(b).
    // Applying contrast first can only lift the result, applying it last can only lower it, so the sign of the shift decides.
    const shift = aim - gain * m, flipped = `grayscale(1)${flip ? " invert(1)" : ""}`;
    if (shift >= 0) { const b = 2 * shift + gain; return `${flipped} contrast(${(gain / b).toFixed(3)}) brightness(${b.toFixed(3)})`; }
    const c = 1 - 2 * shift;
    return `${flipped} brightness(${(gain / c).toFixed(3)}) contrast(${c.toFixed(3)})`;
  };
  return { fixed: one(t.fixedMean, t.fixedSd, false), moving: one(t.movingMean, t.movingSd, t.correlation < -0.2) };
}
