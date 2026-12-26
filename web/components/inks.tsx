import { toneFilters } from "@/lib/tone";
import type { ImportedMatch } from "@/lib/types";
import { imgUrl } from "@/lib/words";

export type Registered = Pick<ImportedMatch, "earlier" | "later" | "moving" | "tone">;
/** Blue and orange add up to white, which is what lets two equal images cancel to pure grey. Keep that true if they change. */
export const BLUE = [0, 0.4, 0.82] as const, ORANGE = [1, 0.6, 0.18] as const;

/** Placed once per page; the images below refer to these filters. */
export function InkFilters() {
  const m = ([r, g, b]: readonly [number, number, number]) => `${r} 0 0 0 0 0 ${g} 0 0 0 0 0 ${b} 0 0 0 0 0 1 0`;
  return <svg width="0" height="0" aria-hidden="true" style={{ position: "absolute" }}><filter id="tint-blue" colorInterpolationFilters="sRGB"><feColorMatrix values={m(BLUE)} /></filter><filter id="tint-orange" colorInterpolationFilters="sRGB"><feColorMatrix values={m(ORANGE)} /></filter></svg>;
}

/**
 * Two registered images in two colours, grey wherever they agree.
 * Both are turned into tinted negatives and added up, and the sum is inverted, which behaves like two inks on white paper.
 */
export function Inks({ m }: { m: Registered }) {
  const f = toneFilters(m.tone);
  return (
    <div style={{ position: "absolute", inset: 0, isolation: "isolate", background: "#000", filter: "invert(1)" }}>
      {(["fixed", "moving"] as const).map((role) => {
        const side = (role === "moving") === (m.moving === "later") ? "later" : "earlier", img = m[side].aligned;
        const tint = side === "earlier" ? "orange" : "blue"; // a negative printed in orange comes out blue
        return (
          // eslint-disable-next-line @next/next/no-img-element
          <img key={role} src={imgUrl(img.key)} alt="" width={img.w} height={img.h} draggable={false} fetchPriority="high"
            style={{ position: "absolute", inset: 0, width: "100%", height: "100%", mixBlendMode: role === "moving" ? "plus-lighter" : undefined, filter: `${f[role]} invert(1) url(#tint-${tint})` }} />
        );
      })}
    </div>
  );
}
