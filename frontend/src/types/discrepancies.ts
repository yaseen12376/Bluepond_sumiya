import type { CmpSideT, CmpStepT, FindingT } from "../types";

/** disc-v1 (1 Dec 2026): what a photo side carries besides the CmpSideT fields: the damage box the photo reading kept
 *  and, from the whole-item check, the item's box, the damaged share of it and whether the whole item is in frame. */
export interface DiscPhotoT {
  document_id: string;
  box: number[] | null;
  severity: string | null;
  item_box: number[] | null;
  share: number | null;
  whole: boolean | null;
  item: string | null;
}

/** One side of a discrepancy: who says it, the words (`quote`, clipped) or the values, and for a photo the boxes. */
export interface DiscSideT extends CmpSideT {
  quote: string | null;
  photo?: DiscPhotoT;
}

export interface DiscCompareT {
  left: DiscSideT;
  right: DiscSideT;
  why: string | null;
  steps: CmpStepT[];
}

export type DiscKind = "photo_text" | "text_text";

/** One card: a finding with its two sides. `compare` is null for a finding raised before disc-v1 (its title, detail
 *  and refs stand in). `also`: the other photo checks of the same photo, shown on this card. */
export interface DiscCardT {
  id: string;
  kind: DiscKind;
  topic: string;
  answer: string;
  compare: DiscCompareT | null;
  finding: FindingT;
  open: boolean;
  stage: string;
  stage_label: string;
  stage_route: string;
  can_act: boolean;
  cant_show: string | null;
  photo: string | null;
  also: DiscCardT[];
}

export interface DiscElsewhereT {
  label: string;
  count: number;
  stage: string;
  stage_label: string;
  stage_route: string;
}

export interface DiscViewT {
  claim_id: string;
  locked: boolean;
  open: DiscCardT[];
  decided: DiscCardT[];
  // cards, and the decisions they carry (a merged card carries 2+)
  counts: { photo_text: number; text_text: number; open: number; decided: number; open_findings: number; decided_findings: number };
  elsewhere: DiscElsewhereT[];
}
