import type { Ref } from "../../types";
import type { DiscCompareT } from "../../types/discrepancies";

/** rooms-v1 (2 Dec 2026): GET /api/claims/{id}/rooms, the Estimate > Rooms tab. The estimate and the adjuster report are
 *  read apart, paired room by room, and compared by rules. Money is a string (Decimal); an amount is at stake, never a
 *  saving, until a reviewer types what to deduct. */
export type RoomVerdict = "additional_scope" | "count_differs" | "overlap" | "paint_vs_damage" | "consistent" | "cannot_tell";
export type RoomState = "open" | "pair" | "elsewhere" | "decided" | "checked" | "not_described";

export interface RoomNameT {
  label: string;
  key: string;
  id: string;
  parts: string[];
  unit: string | null;
  level: string | null;
}

/** One check's verdict on one item. `key`: the room flag it raised; `by`: the existing rule that raises it instead. */
export interface RoomCheckT {
  code: string;
  verdict: RoomVerdict;
  why: string | null;
  key: string | null;
  by: string | null;
  finding_id: string | null;
  status: string | null;
}

export interface RoomCellT {
  item: string;
  name: string;
  verdict: RoomVerdict;
  verdict_label: string;
  why: string | null;
  checks: RoomCheckT[];
  lines: number[];
  statements: number[];
}

export interface RoomExceptionT {
  exception: string;
  applies: boolean;
  why: string;
}

/** A room flag as the rules worked it out, with its finding (`finding_id` and `status` are null until the rules have run
 *  with ROOMS on). `supersedes`: the carpet prompts (EST.L10) on the same lines, which step back while it stands. */
export interface RoomFlagT {
  key: string;
  code: string;
  item: string | null;
  severity: string;
  title: string;
  detail: string;
  amount: string | null;
  refs: Ref[];
  data: {
    compare?: DiscCompareT;
    verdict_label?: string;
    not_savings?: boolean;
    exceptions_checked?: RoomExceptionT[];
    /** the plain "what to check" advice on its own (checks.py `check`; null on flags raised before it existed) */
    check?: string | null;
    topic?: string;
    [k: string]: unknown;
  };
  finding_id: string | null;
  status: string | null;
  open: boolean;
  disposition: { by?: string; at?: string; reason?: string; amount?: string | null; treatment?: string | null } | null;
  supersedes: { finding_id: string; status: string | null }[];
  /** the "what to check" advice shown: the local AI's line once it passed its checks (services/rooms/brief.py), else
   *  the template (`data.check`) */
  check_line?: { text: string | null; source: "ai" | "template"; output_id?: string; template?: string | null; model?: string | null };
}

export interface RoomPairT {
  estimate: string;
  report: string;
  how?: string;
  coverage?: string;
  why?: string;
  report_name: string | null;
}

export interface RoomCardT {
  id: string;
  name: RoomNameT;
  labels: string[];
  sizes: Record<string, string | null>;
  subrooms: boolean;
  matched: RoomPairT[];
  suggested: RoomPairT[];
  coverage: string[];
  lines: number[];
  statements: number[];
  cells: RoomCellT[];
  flags: RoomFlagT[];
  notes: string[];
  not_described: string[];
  counts: Partial<Record<RoomVerdict, number>>;
  at_stake: string;
  state: RoomState;
  state_label: string;
  /** what each photo of this room seems to show (ROOM_PHOTO=shadow): notes, never a flag */
  photos?: RoomPhotoNoteT[];
}

/** One photo's read (services/rooms/photo_room.notes): its source, the room the documents give it and what it seems
 *  to show, in plain words. `conflict`: the photo looks like another kind of room, so no check uses it. */
export interface RoomPhotoNoteT {
  document_id: string;
  output_id: string;
  side: "estimate" | "report";
  source: { document_id: string; parent_id: string | null; parent_type: string; page: number | null; bbox: number[] | null; caption: string | null };
  room: { key: string | null; id: string | null; label: string | null; how: string; doc_type: string | null; seen: string | null; conflict: boolean };
  view: string | null;
  view_label: string;
  text: string;
  conflict: boolean;
  copy_of: string | null;
  quality: { blur?: boolean; dark?: boolean; cropped?: boolean };
}

export interface RoomLineT {
  i: number;
  key: string;
  output_id: string;
  code: string | null;
  row: number | null;
  description: string | null;
  qty: string | null;
  unit: string | null;
  acv: string;
  refs: Ref[];
  excluded: boolean;
  items: string[];
}

export interface RoomNoteT {
  item: string;
  grade: string | null;
  why: string | null;
  wet: boolean;
  quote: string | null;
}

export interface RoomStatementT {
  i: number;
  kind: string;
  text: string;
  room: string | null;
  room_id: string | null;
  document_id: string | null;
  page: number | null;
  bbox: number[] | null;
  notes: RoomNoteT[];
}

export interface RoomsViewT {
  enabled: boolean;
  version: string;
  rooms_version: string;
  rooms: RoomCardT[];
  report_only: { id: string; name: RoomNameT; statements: number[]; suggested: RoomPairT[] }[];
  lines: RoomLineT[];
  statements: RoomStatementT[];
  no_room_lines: number[];
  documents: { estimate?: string | null; reports?: { id: string; label: string }[] };
  stats: {
    rooms?: number;
    matched?: number;
    open_flags?: number;
    decided_flags?: number;
    at_stake?: string;
    cannot_tell?: number;
    has_report?: boolean;
  };
  water: { category?: number | null };
  /** `paired`: photo check A is on (ROOM_PHOTO=on with a second model), so a photo can raise ROOM.photo */
  photos: { state: string; paired?: boolean; estimate?: number; report?: number; read?: number; unplaced?: RoomPhotoNoteT[] };
}
