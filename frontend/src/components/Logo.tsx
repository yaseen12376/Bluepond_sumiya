import { useId } from "react";

export const BRAND = "BluePond.ai";

const join = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

/**
 * Pond monogram: a geometric "b" whose bowl holds the pond like a level gauge.
 * Built on a 64-unit grid: stem and bowl share one 7-unit stroke; the stem's centre line meets the bowl's left edge.
 * `animate` draws the stem, then the bowl, then lets the water rise. `live` keeps the water surface drifting.
 */
export function PondMark({
  size = 32,
  tone = "light",
  animate = false,
  live = false,
  className,
}: {
  size?: number;
  tone?: "light" | "dark";
  animate?: boolean;
  live?: boolean;
  className?: string;
}) {
  const clip = `pond-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const ink = tone === "light" ? "#ffffff" : "var(--color-ink)";
  const water = tone === "light" ? "var(--color-brand-400)" : "var(--color-brand-600)";
  return (
    <svg
      viewBox="0 0 64 64"
      width={size}
      height={size}
      aria-hidden
      className={join("shrink-0 overflow-visible", animate && "pond-animate", live && "pond-live", className)}
    >
      <defs>
        <clipPath id={clip}>
          <circle cx="32" cy="40" r="11.2" />
        </clipPath>
      </defs>
      <g clipPath={`url(#${clip})`}>
        <g className="pond-water">
          <path className="pond-wave" d="M7 41q3.5-4 7 0t7 0t7 0t7 0t7 0t7 0t7 0t7 0V60H7Z" fill={water} />
        </g>
      </g>
      <path className="pond-stem" d="M17.5 9V40" stroke={ink} strokeWidth="7" strokeLinecap="round" fill="none" pathLength={1} />
      <circle
        className="pond-bowl"
        cx="32"
        cy="40"
        r="14.5"
        stroke={ink}
        strokeWidth="7"
        fill="none"
        pathLength={1}
        transform="rotate(180 32 40)"
      />
    </svg>
  );
}

/** Mark + wordmark. `dark` = dark text for light backgrounds. */
export function Logo({
  className,
  dark,
  animate,
  live,
  size = 30,
}: {
  className?: string;
  dark?: boolean;
  animate?: boolean;
  live?: boolean;
  size?: number;
}) {
  return (
    <div className={join("logo-hover flex items-center gap-2.5", className)} aria-label={BRAND} role="img">
      <PondMark size={size} tone={dark ? "dark" : "light"} animate={animate} live={live} />
      <span
        aria-hidden
        className={join(
          "font-display text-[19px] leading-none font-semibold tracking-[-0.04em]",
          dark ? "text-ink" : "text-white",
          animate && "anim-fade",
        )}
      >
        BluePond<span className={dark ? "text-brand-600" : "text-brand-300"}>.ai</span>
      </span>
    </div>
  );
}
