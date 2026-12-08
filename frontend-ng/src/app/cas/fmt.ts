/* The prototype's formatters (fmt, num, kfmt, the dashboard's m(), dd and now) for the server's values. Money arrives as
 * a Decimal string and is only re-printed here: parsed to whole cents with BigInt, never through a float, and never
 * added up in the browser. */

/** "260000.00" -> 26000000n (cents); null when it is not a plain decimal. */
export function cents(v: string | number | null | undefined): bigint | null {
  if (v === null || v === undefined || v === "") return null;
  const m = String(v).trim().match(/^(-)?(\d*)(?:\.(\d*))?$/);
  if (!m || (!m[2] && !m[3])) return null;
  const frac = ((m[3] ?? "") + "00").slice(0, 3);
  let c = BigInt(m[2] || "0") * 100n + BigInt(frac.slice(0, 2));
  if (Number(frac[2]) >= 5) c += 1n; // half up on a third decimal
  return m[1] ? -c : c;
}

const group = (digits: string) => digits.replace(/\B(?=(\d{3})+(?!\d))/g, ",");

function plain(c: bigint, decimals: "auto" | 2): string {
  const neg = c < 0n;
  const a = neg ? -c : c;
  const whole = group((a / 100n).toString());
  const cc = (a % 100n).toString().padStart(2, "0");
  const s = decimals === 2 || cc !== "00" ? `${whole}.${cc}` : whole;
  return (neg ? "-" : "") + s;
}

/** The file's fmt(): "$163,550", "-$50,000"; cents only when there are some. "-" for no value. */
export function usd(v: string | number | null | undefined): string {
  const c = cents(v);
  if (c === null) return "-";
  const s = plain(c, "auto");
  return s.startsWith("-") ? `-$${s.slice(1)}` : `$${s}`;
}

/** The file's num(): "31,500.00", "-" for no value. */
export function num2(v: string | number | null | undefined): string {
  const c = cents(v);
  return c === null ? "-" : plain(c, 2);
}

/** a whole-cent amount divided by 10^k, rounded half up, as digits with `dp` decimals */
function scaled(c: bigint, k: number, dp: number): string {
  const a = c < 0n ? -c : c;
  const div = 10n ** BigInt(k + 2 - dp);
  const q = (a + div / 2n) / div;
  const s = q.toString().padStart(dp + 1, "0");
  return dp ? `${s.slice(0, -dp)}.${s.slice(-dp)}` : s;
}

/** The file's kfmt(): "$1.20M", "$31.50K", else as usd(). */
export function kfmt(v: string | number | null | undefined): string {
  const c = cents(v);
  if (c === null) return "-";
  const a = c < 0n ? -c : c;
  const sign = c < 0n ? "-" : "";
  if (a >= 100_000_000n) return `${sign}$${scaled(c, 6, 2)}M`;
  if (a >= 100_000n) return `${sign}$${scaled(c, 3, 2)}K`;
  return usd(v);
}

/** The dashboard's m(): "$1.8M" and "$480K" as the file; under $100K it keeps one decimal ("$1.9K", "$12.5K") and under
 *  $1,000 it shows dollars ("$300", "$0"), so a real amount never reads as "$0K" or rounds to a neighbour (8 Dec review). */
export function mfmt(v: string | number | null | undefined): string {
  const c = cents(v);
  if (c === null) return "-";
  const a = c < 0n ? -c : c;
  const sign = c < 0n ? "-" : "";
  if (a >= 100_000_000n) return `${sign}$${scaled(c, 6, 1)}M`;
  if (a >= 10_000_000n) return `${sign}$${scaled(c, 3, 0)}K`;
  if (a >= 100_000n) return `${sign}$${scaled(c, 3, 1).replace(/\.0$/, "")}K`;
  return `${sign}$${scaled(c, 0, 0)}`;
}

/** For chart geometry only (a donut's share, a bar's height): never for an amount that is shown or stored. */
export const geom = (v: string | number | null | undefined): number => {
  const c = cents(v);
  return c === null ? 0 : Number(c) / 100;
};

const pad = (n: number) => String(n).padStart(2, "0");
const dayOf = (v: string) => (/^\d{4}-\d{2}-\d{2}$/.test(v) ? new Date(`${v}T00:00:00`) : new Date(v));

/** The file's dd(): "12/11/2026". */
export function dd(v: string | null | undefined): string {
  if (!v) return "-";
  const d = dayOf(v);
  return Number.isNaN(d.getTime()) ? v : `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}`;
}

/** The file's now() format for a time: "02/12/2026 09:14". */
export function ddt(v: string | null | undefined): string {
  if (!v) return "-";
  const d = new Date(v);
  return Number.isNaN(d.getTime()) ? v : `${dd(v)} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** "2026-12-31" -> "31/12/2026" (the file's from.split('-').reverse().join('/')). */
export const ymdToDmy = (v: string) => v.split("-").reverse().join("/");

/** A day as yyyy-mm-dd in local time. */
export const isoDay = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

/** The claim's audit status in the file's words. */
export const AUDIT_LABEL: Record<string, string> = { valid: "Valid", invalid: "Invalid", failed: "Failed", processing: "Processing" };

/** The file's stChip classes. */
export const stCls = (s: string) => (s === "Valid" ? "c-v" : s === "Invalid" ? "c-i" : s === "Failed" ? "c-f" : "c-p");
