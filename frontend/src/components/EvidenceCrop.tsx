import { useState, type SyntheticEvent } from "react";
import { cx } from "./ui";

const clamp = (v: number) => Math.max(0, Math.min(1, v));

/** The region of a photo to show around a box: a little room on every side, widened so it is never a sliver. */
function cropOf(box: number[], ratio: number, pad: number): number[] {
  const [x0, y0, x1, y1] = box;
  const w = Math.max(0.02, x1 - x0);
  const h = Math.max(0.02, y1 - y0);
  let cx0 = x0 - Math.max(0.03, w * pad);
  let cx1 = x1 + Math.max(0.03, w * pad);
  let cy0 = y0 - Math.max(0.03, h * pad);
  let cy1 = y1 + Math.max(0.03, h * pad);
  // keep the crop between 3:4 and 12:5 on screen (ratio: the photo's own width / height)
  const shown = ((cx1 - cx0) * ratio) / (cy1 - cy0);
  if (shown < 0.75) {
    const grow = ((cy1 - cy0) * 0.75) / ratio - (cx1 - cx0);
    cx0 -= grow / 2;
    cx1 += grow / 2;
  } else if (shown > 2.4) {
    const grow = ((cx1 - cx0) * ratio) / 2.4 - (cy1 - cy0);
    cy0 -= grow / 2;
    cy1 += grow / 2;
  }
  // slide back inside the photo before cutting at its edges
  const shift = (a: number, b: number) => (a < 0 ? [0, Math.min(1, b - a)] : b > 1 ? [Math.max(0, a - (b - 1)), 1] : [a, b]);
  [cx0, cx1] = shift(cx0, cx1);
  [cy0, cy1] = shift(cy0, cy1);
  return [clamp(cx0), clamp(cy0), clamp(cx1), clamp(cy1)];
}

/**
 * A photo cropped to the region a finding is about, with its box drawn on it and a small map of where the region sits
 * in the whole photo. `box` is normalized [x0, y0, x1, y1]; without one the whole photo is shown.
 */
export function EvidenceCrop({
  src,
  box,
  region,
  outline,
  alt,
  label,
  pad = 0.35,
  className,
}: {
  src: string;
  box?: number[] | null;
  /** the area to frame around the box (default: the box itself), e.g. a printed row while the box is its value */
  region?: number[] | null;
  /** a second box drawn dashed, e.g. the whole item around its damage (disc-v1) */
  outline?: number[] | null;
  alt: string;
  label?: string;
  pad?: number;
  className?: string;
}) {
  const [ratio, setRatio] = useState(4 / 3);
  const [ready, setReady] = useState(false);
  const onLoad = (e: SyntheticEvent<HTMLImageElement>) => {
    const im = e.currentTarget;
    if (im.naturalWidth && im.naturalHeight) setRatio(im.naturalWidth / im.naturalHeight);
    setReady(true);
  };
  if (!box || box.length < 4) {
    return (
      <div className={cx("overflow-hidden rounded-xl bg-navy-950 ring-1 ring-navy-800", className)}>
        <img src={src} alt={alt} className="anim-fade block w-full" onLoad={onLoad} />
      </div>
    );
  }
  const [cx0, cy0, cx1, cy1] = cropOf(region && region.length >= 4 ? region : box, ratio, pad);
  const cw = cx1 - cx0;
  const ch = cy1 - cy0;
  const pct = (v: number) => `${v * 100}%`;
  return (
    <figure className={cx("relative overflow-hidden rounded-xl bg-navy-950 ring-1 ring-navy-800", className)}>
      <div className="relative w-full overflow-hidden" style={{ aspectRatio: String((cw * ratio) / ch) }}>
        <img
          src={src}
          alt={alt}
          draggable={false}
          onLoad={onLoad}
          className={cx("absolute max-w-none select-none transition-opacity duration-300", ready ? "opacity-100" : "opacity-0")}
          style={{ width: pct(1 / cw), height: pct(1 / ch), left: pct(-cx0 / cw), top: pct(-cy0 / ch) }}
        />
        {ready && outline && outline.length >= 4 && (
          <div
            className="crop-item pointer-events-none absolute"
            style={{
              left: pct((outline[0] - cx0) / cw),
              top: pct((outline[1] - cy0) / ch),
              width: pct((outline[2] - outline[0]) / cw),
              height: pct((outline[3] - outline[1]) / ch),
            }}
          />
        )}
        {ready && (
          <div
            className="crop-box pointer-events-none absolute"
            style={{
              left: pct((box[0] - cx0) / cw),
              top: pct((box[1] - cy0) / ch),
              width: pct((box[2] - box[0]) / cw),
              height: pct((box[3] - box[1]) / ch),
            }}
          />
        )}
      </div>
      {/* where the crop sits in the whole photo */}
      <div
        className="absolute right-2 bottom-2 w-16 overflow-hidden rounded-md ring-1 ring-white/30 shadow-lg sm:w-20"
        style={{ aspectRatio: String(ratio) }}
        aria-hidden
      >
        <img src={src} alt="" className="absolute inset-0 size-full object-cover opacity-80" />
        <div
          className="absolute rounded-[2px] ring-2 ring-white"
          style={{ left: pct(cx0), top: pct(cy0), width: pct(cw), height: pct(ch), boxShadow: "0 0 0 999px rgb(11 19 54 / 0.45)" }}
        />
      </div>
      {label && (
        <figcaption className="absolute bottom-2 left-2 max-w-[70%] truncate rounded-full bg-navy-950/80 px-2.5 py-1 text-[11px] font-medium text-white ring-1 ring-white/10 backdrop-blur">
          {label}
        </figcaption>
      )}
    </figure>
  );
}
