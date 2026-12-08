/** Step 5 of the client's prototype (7 Dec 2026): "Settlement" holds the Statement of Loss and Settlement & Closure.
 *  The server keeps them as two stages, each with its own review and sign-off, so they stay two pages; this strip under
 *  the overview switches between them, with what each still has open. */
import { useNavigate } from "react-router";
import { stageRoute } from "../stages";
import type { ClaimDetail } from "../types";
import { Tabs } from "./ui";

type View = "sol" | "settlement";

export function SettlementViews({ c, here }: { c: ClaimDetail; here: View }) {
  const nav = useNavigate();
  const open = (k: View) => c.stages.find((s) => s.key === k)?.open_items || undefined;
  return (
    <Tabs<View>
      value={here}
      onChange={(k) => k !== here && nav(`/claims/${c.id}/${stageRoute(k)}`)}
      tabs={[
        { key: "sol", label: "Statement of Loss", count: open("sol") },
        { key: "settlement", label: "Settlement & Closure", count: open("settlement") },
      ]}
    />
  );
}
