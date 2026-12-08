import type { PhotoT } from "../../types";
import { Notice } from "../../components/ui";
import { useModules } from "../queries";

/* unreadable-v1 (7 Dec 2026, photo-context v3 step 4). A photo that is a binarized black-and-white scan (every pixel
 * pure black or white, as court filings print them) or a blank image says so, instead of sitting under "no damage"
 * with no reason. Intake stores the measurement in meta.quality.unreadable either way (backend
 * app/vision/imagecheck.readability); the screens show it only while PHOTO_UNREADABLE is on (Admin > Modules > Photos). */

type Readability = { unreadable?: string | null };

/** "black-and-white scan", "blank", or null. */
export function unreadableOf(p: Pick<PhotoT, "meta">): string | null {
  return (p.meta?.quality as Readability | undefined)?.unreadable || null;
}

/** PHOTO_UNREADABLE is on. */
export function useUnreadableOn(): boolean {
  return useModules().data?.parts?.PHOTO_UNREADABLE === "on";
}

/** The photo's reason, when the switch is on and the photo is unreadable. */
export function useUnreadable(p: Pick<PhotoT, "meta"> | null | undefined): string | null {
  const on = useUnreadableOn();
  return on && p ? unreadableOf(p) : null;
}

export const unreadableTitle = (why: string) => `Too degraded to read (${why})`;

const WHY: Record<string, string> = {
  "black-and-white scan":
    "Only pure black and white survived the scan, so stains, colour and how bad any damage is cannot be judged. Nothing found here does not mean nothing is damaged. Ask for the original photo.",
  blank: "The image is one flat tone with nothing to read. Ask for the original photo.",
};

/** The note on the photo's panel. */
export function UnreadableNote({ why, className }: { why: string; className?: string }) {
  return (
    <Notice tone="warn" className={className}>
      <span className="block font-medium">{unreadableTitle(why)}</span>
      <span className="mt-0.5 block text-[12.5px] leading-snug text-fg-2">{WHY[why] ?? "Ask for the original photo."}</span>
    </Notice>
  );
}
