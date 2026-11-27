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
  /** light: white ink for dark backgrounds; dark: ink for light ones; auto: follows the theme */
  tone?: "light" | "dark" | "auto";
  animate?: boolean;
  live?: boolean;
  className?: string;
}) {
  const clip = `pond-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const ink = tone === "light" ? "#ffffff" : "var(--tx)";
  const water = tone === "light" ? "var(--color-brand-400)" : tone === "auto" ? "var(--ac)" : "var(--color-brand-600)";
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

/** Mark + wordmark. `tone` as for PondMark (`dark` = the "dark" tone); `mark` drops the wordmark (collapsed sidebar). */
export function Logo({
  className,
  dark,
  tone,
  animate,
  live,
  mark,
  size = 30,
}: {
  className?: string;
  dark?: boolean;
  tone?: "light" | "dark" | "auto";
  animate?: boolean;
  live?: boolean;
  mark?: boolean;
  size?: number;
}) {
  const t = tone ?? (dark ? "dark" : "light");
  return (
    <div className={join("logo-hover flex items-center gap-2.5", className)} aria-label={BRAND} role="img">
      <PondMark size={size} tone={t} animate={animate} live={live} />
      {!mark && (
        <span
          aria-hidden
          className={join(
            "logo-word font-display text-[19px] leading-none font-semibold tracking-[-0.04em] whitespace-nowrap transition-opacity duration-200",
            t === "light" ? "text-white" : "text-fg",
            animate && "anim-fade",
          )}
        >
          BluePond<span className={t === "light" ? "text-brand-300" : "text-accent"}>.ai</span>
        </span>
      )}
    </div>
  );
}
