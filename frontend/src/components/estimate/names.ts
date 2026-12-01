/* How the screens name an estimate line (lines-v1, 30 Nov 2026): what it is ("Remove drywall"), with its line number
 * beside it, never a bare "Row 223". A row titled by its row number was usually not a line at all (a recap row the
 * reader took for one); those are no longer lines, and a real line always has a description or a number. */

type Named = { code: string | null; description: string | null; room?: string | null; row: number };

const LEAD_NO = /^\s*(\d{1,4})\.\s+(\S.*)$/;

/** What the line is: its description without the line number it may open with ("12. Remove drywall"), else its code
 * ("Line 6" for a bare number), else its room, else its row. */
export function itemName(l: Named): string {
  const d = (l.description ?? "").replace(/\s+/g, " ").trim();
  const m = LEAD_NO.exec(d);
  if (m) return m[2];
  if (d) return d;
  if (l.code) return /^\d+$/.test(l.code) ? `Line ${l.code}` : l.code;
  return l.room ? `A line in ${l.room}` : `Row ${l.row}`;
}

/** The number a line is known by: its code, else the number its description opens with, else its row. */
export function lineNo(l: Named): string {
  return l.code ?? LEAD_NO.exec(l.description ?? "")?.[1] ?? String(l.row);
}

/** A title for the Lens and the source buttons: "Line 12 · Remove drywall", "D4 · Drywall", or the name alone. */
export function lineTitle(l: Named): string {
  const n = l.code ?? LEAD_NO.exec(l.description ?? "")?.[1] ?? null;
  const name = itemName(l);
  if (!n) return name;
  const no = /^\d+$/.test(n) ? `Line ${n}` : n;
  return name === no ? no : `${no} · ${name}`;
}
