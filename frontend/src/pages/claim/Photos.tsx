import { useMemo, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { Camera, Check, FileText, X } from "lucide-react";
import { useAcceptPhotos, useDescriptions, usePhotos } from "../../hooks";
import type { PhotoT } from "../../types";
import type { PhotoReason, ScopePrompt } from "../../types/adjuster";
import { usePhotosRelevant, useScopePrompts } from "../../queries/adjuster";
import { ProofChip } from "../../components/Evidence";
import { titleCase } from "../../format";
import { countedBoxes, PhotoViewer, sevColor, shownGroup, worstSeverity, type ShownGroup } from "../../components/PhotoViewer";
import { useCanStage } from "../../components/StageControls";
import { Skeleton, vars } from "../../components/motion";
import { breakable, btnClass, Button, cx, Disclosure, Empty, ErrorBox, Modal, Spinner, Tabs } from "../../components/ui";
import { DescriptionsView } from "./Descriptions";
import { useClaim } from "./ClaimLayout";

/* Photos (v2): one line that answers "what do the photos show", then the photos grouped the way a reviewer works
 * through them: damage (by area, worst first), the ones that need a look, and context (no damage, folded). The
 * Descriptions view (what each document says about each area) lives here too. */

type View = "photos" | "descriptions";

const SEV_RANK: Record<string, number> = { severe: 3, moderate: 2, minor: 1 };
const rank = (p: PhotoT) => (SEV_RANK[worstSeverity(p) ?? ""] ?? 0) * 100 + countedBoxes(p).length;
const areaOf = (p: PhotoT) => (p.area || p.analysis?.area || "").trim().toLowerCase();

interface Grouped {
  areas: [string, PhotoT[]][];
  look: PhotoT[];
  context: PhotoT[];
  reading: PhotoT[];
  failed: PhotoT[];
  /** Page order: the viewer's arrows step through the photos as the groups show them. */
  order: PhotoT[];
}

function group(list: PhotoT[]): Grouped {
  const by: Record<ShownGroup, PhotoT[]> = { damage: [], look: [], context: [], reading: [], failed: [] };
  for (const p of list) by[shownGroup(p)].push(p);
  const at = new Map<string, PhotoT[]>();
  for (const p of by.damage) {
    const k = areaOf(p);
    at.set(k, [...(at.get(k) ?? []), p]);
  }
  const areas = [...at.entries()].map(([k, ps]) => [k, [...ps].sort((a, b) => rank(b) - rank(a))] as [string, PhotoT[]]);
  areas.sort((a, b) => rank(b[1][0]) - rank(a[1][0]) || b[1].length - a[1].length || (a[0] || "~").localeCompare(b[0] || "~"));
  return {
    areas,
    look: by.look,
    context: by.context,
    reading: by.reading,
    failed: by.failed,
    order: [...areas.flatMap(([, ps]) => ps), ...by.look, ...by.context, ...by.reading, ...by.failed],
  };
}

/** "a, b and c" */
function joined(parts: ReactNode[]): ReactNode {
  return parts.map((x, i) => (
    <span key={i}>
      {i > 0 && (i === parts.length - 1 ? " and " : ", ")}
      {x}
    </span>
  ));
}

const N = ({ n }: { n: number }) => <span className="num font-semibold text-fg">{n}</span>;

/** [count, verb for one, verb for several] per group, in page order. */
function counts(g: Grouped): [number, string, string][] {
  return [
    [g.areas.reduce((n, [, ps]) => n + ps.length, 0), "shows damage", "show damage"],
    [g.look.length, "needs a look", "need a look"],
    [g.context.length, "shows no damage", "show no damage"],
    [g.reading.length, "is still being read", "are still being read"],
    [g.failed.length, "could not be read", "could not be read"],
  ];
}

function Lead({ g, total }: { g: Grouped; total: number }) {
  const parts = counts(g).filter(([n]) => n > 0);
  const cls = "text-[15px] leading-snug text-fg-2";
  if (parts.length === 1) {
    const [, one, many] = parts[0];
    return <p className={cls}>{total === 1 ? `The photo ${one}.` : <>All <N n={total} /> photos {many}.</>}</p>;
  }
  return (
    <p className={cls}>
      <N n={total} /> photos: {joined(parts.map(([n, one, many]) => <><N n={n} /> {n === 1 ? one : many}</>))}.
    </p>
  );
}

function Thumb({ p, on, onPick }: { p: PhotoT; on: boolean; onPick: () => void }) {
  const sev = worstSeverity(p);
  const ok = p.review_status === "accepted" || p.review_status === "corrected";
  const busy = !p.analysis && (p.status === "processing" || p.status === "uploaded");
  const label = p.analysis?.subject || p.filename;
  return (
    <button
      type="button"
      onClick={onPick}
      aria-current={on || undefined}
      aria-label={`${label}${sev ? `, ${sev} damage` : ""}${ok ? ", reviewed" : ""}`}
      title={p.analysis?.subject ? `${p.analysis.subject} · ${p.filename}` : p.filename}
      className={cx(
        "press relative h-16 w-[88px] shrink-0 overflow-hidden rounded-[8px] bg-surface-3 transition-[box-shadow,opacity] duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
        on ? "shadow-[0_0_0_2px_var(--sf),0_0_0_4px_var(--ac)]" : "shadow-[inset_0_0_0_1px_rgb(16_24_40/0.08)] hover:shadow-[0_0_0_2px_var(--sf),0_0_0_3.5px_var(--bd2)]",
      )}
    >
      <img src={p.thumb} alt="" loading="lazy" className="size-full object-cover" />
      {sev && <span aria-hidden className="absolute top-1.5 left-1.5 size-2 rounded-full shadow-[0_0_0_1.5px_rgb(255_255_255/0.9)]" style={{ background: sevColor(sev) }} />}
      {p.source && (
        <span aria-hidden className="absolute bottom-1 left-1 rounded-[4px] bg-[rgb(14_17_23/0.72)] px-1 text-[10px] leading-[15px] font-medium text-[#f3f5f8]">
          p.{p.source.page}
        </span>
      )}
      {ok && (
        <span aria-hidden className="absolute right-1 bottom-1 grid size-4 place-items-center rounded-full bg-[#0d7a4e] text-[#fff] shadow-[0_0_0_1.5px_rgb(255_255_255/0.9)]">
          <Check className="size-2.5" strokeWidth={3} />
        </span>
      )}
      {busy && (
        <span className="absolute inset-0 grid place-items-center bg-[rgb(14_17_23/0.5)]">
          <Spinner className="text-[#f3f5f8]" />
        </span>
      )}
    </button>
  );
}

function Group({ title, count, hint, right, children, i }: { title: string; count: number; hint?: ReactNode; right?: ReactNode; children: ReactNode; i: number }) {
  return (
    <section className="reveal px-4 py-3.5 sm:px-5" style={vars({ "--i": i })}>
      <header className="mb-2.5 flex min-h-8 flex-wrap items-center gap-x-2 gap-y-1">
        <h3 className="text-[13.5px] font-semibold text-fg">{title}</h3>
        <span className="num text-[12.5px] text-fg-3">{count}</span>
        {hint && <span className="text-[12.5px] text-fg-3">· {hint}</span>}
        {right && <span className="ml-auto">{right}</span>}
      </header>
      {children}
    </section>
  );
}

function Groups({ g, selected, onPick, canReview, claimId }: { g: Grouped; selected: string | null; onPick: (id: string) => void; canReview: boolean; claimId: string }) {
  const [ctxOpen, setCtxOpen] = useState<boolean | null>(null);
  const [confirm, setConfirm] = useState(false);
  const bulk = useAcceptPhotos(claimId);
  const damage = g.areas.flatMap(([, ps]) => ps);
  const pending = damage.filter((p) => p.output_id && (p.review_status ?? "unreviewed") === "unreviewed");
  const thumbs = (ps: PhotoT[]) => (
    <div className="flex flex-wrap gap-2">
      {ps.map((p) => (
        <Thumb key={p.document_id} p={p} on={p.document_id === selected} onPick={() => onPick(p.document_id)} />
      ))}
    </div>
  );
  let i = 0;
  return (
    <div className="card divide-y divide-line">
      {damage.length > 0 && (
        <Group
          i={i++}
          title="Damage"
          count={damage.length}
          hint={pending.length ? `${pending.length} not reviewed yet` : "all reviewed"}
          right={
            canReview &&
            pending.length > 1 && (
              <Button size="sm" variant="secondary" onClick={() => setConfirm(true)}>
                <Check className="size-3.5" /> Looks right for all {pending.length}
              </Button>
            )
          }
        >
          <div className="flex flex-wrap gap-x-6 gap-y-3">
            {g.areas.map(([area, ps]) => (
              <div key={area || "none"} className="min-w-0">
                <div className="mb-1.5 text-[12.5px] text-fg-2">
                  {area ? titleCase(area) : "Area not named"} <span className="num text-fg-3">{ps.length}</span>
                </div>
                {thumbs(ps)}
              </div>
            ))}
          </div>
        </Group>
      )}
      {g.look.length > 0 && (
        <Group i={i++} title="Needs a look" count={g.look.length} hint="the checks did not agree, so a person decides">
          {thumbs(g.look)}
        </Group>
      )}
      {g.reading.length > 0 && (
        <Group i={i++} title="Being read" count={g.reading.length} hint="on the local model, one at a time">
          {thumbs(g.reading)}
        </Group>
      )}
      {g.failed.length > 0 && (
        <Group i={i++} title="Could not be read" count={g.failed.length} hint="reprocess them from the Documents tab">
          {thumbs(g.failed)}
        </Group>
      )}
      {g.context.length > 0 && (
        <div className="reveal px-3 py-1.5 sm:px-4" style={vars({ "--i": i++ })}>
          <Disclosure
            plain
            title="Context"
            summary={`${g.context.length} photo${g.context.length === 1 ? "" : "s"} with no damage visible`}
            open={ctxOpen ?? g.context.some((p) => p.document_id === selected)}
            onOpenChange={setCtxOpen}
          >
            <div className="px-1 pb-1.5">{thumbs(g.context)}</div>
          </Disclosure>
        </div>
      )}
      <Modal
        open={confirm}
        onClose={() => setConfirm(false)}
        title={`Mark ${pending.length} damage photos as looking right?`}
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirm(false)}>
              Cancel
            </Button>
            <Button
              loading={bulk.isPending}
              onClick={() => bulk.mutate(pending.map((p) => p.output_id as string), { onSettled: () => setConfirm(false) })}
            >
              <Check className="size-4" /> Looks right for all {pending.length}
            </Button>
          </>
        }
      >
        <p className="text-sm text-fg-2">
          Each photo is recorded as reviewed, under your name, in the audit trail. Areas the close-up check could not confirm then count
          too. You can undo any photo on its own.
        </p>
      </Modal>
    </div>
  );
}

const SEV_DOT: Record<string, string> = { blocker: "#d64533", high: "#d64533", medium: "#e8862a", low: "#d4a017", info: "#8891a1" };

/** PRD v2.1 §10.1: the default view lists only the photos tied to a finding, each with why. */
function WhyList({ tied, reasons, onPick, selected }: { tied: PhotoT[]; reasons: Map<string, PhotoReason[]>; onPick: (id: string) => void; selected: string | null }) {
  return (
    <ul className="card divide-y divide-line">
      {tied.map((p, i) => {
        const rs = reasons.get(p.document_id) ?? [];
        return (
          <li key={p.document_id} className="reveal flex items-start gap-3 px-4 py-2.5" style={vars({ "--i": Math.min(i, 10) })}>
            <Thumb p={p} on={p.document_id === selected} onPick={() => onPick(p.document_id)} />
            {/* Finding titles quote file names ("Near-duplicate photo: mammoth_cave_hotel_water_damage.jpg"), which have no
                spaces: they wrap at their "_" and "." (breakable), and anywhere as a last resort, never past a phone's edge. */}
            <div className="min-w-0 flex-1 space-y-1 [overflow-wrap:anywhere]">
              {rs.length === 0 && <div className="text-[13px] text-fg-2">Needs a look: {p.verdict ?? "the checks did not agree, so a person decides."}</div>}
              {rs.slice(0, 3).map((r) => (
                <div key={r.finding_id} className="flex items-start gap-2 text-[13px] text-fg">
                  <span aria-hidden className="mt-1.5 size-2 shrink-0 rounded-full" style={{ background: SEV_DOT[r.severity] ?? "#8891a1" }} />
                  <span className="min-w-0 text-pretty">{breakable(r.title)}</span>
                </div>
              ))}
              {rs.length > 3 && <div className="text-xs text-fg-3">+{rs.length - 3} more findings cite this photo</div>}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/** Where the images and the estimate scope differ. Visible conditions only; "not evidenced in the supplied images" is an evidence gap, never "no damage". */
function ScopePrompts({ prompts }: { prompts: ScopePrompt[] }) {
  if (!prompts.length) return null;
  return (
    <section className="card">
      <header className="border-b border-line px-5 py-3">
        <h3 className="text-[13.5px] font-semibold text-fg">Review prompts from the images</h3>
        <p className="text-xs text-fg-3">Where what the supplied images show and the estimate scope differ. They describe visible conditions only.</p>
      </header>
      <ul className="divide-y divide-line">
        {prompts.map((p) => (
          <li key={p.code + p.key} className="flex items-start gap-3 px-5 py-3">
            <span aria-hidden className="mt-1.5 size-2 shrink-0 rounded-full" style={{ background: SEV_DOT[p.severity] ?? "#8891a1" }} />
            <div className="min-w-0 flex-1">
              <div className="text-[13.5px] font-medium text-pretty text-fg">{p.title}</div>
              <p className="mt-0.5 text-[13px] text-pretty text-fg-2">{p.detail}</p>
            </div>
            <ProofChip refs={p.refs} title={p.title} detail={p.detail} />
          </li>
        ))}
      </ul>
    </section>
  );
}

function PhotosView({ switcher }: { switcher: ReactNode }) {
  const c = useClaim();
  const photos = usePhotos(c.id);
  const relevant = usePhotosRelevant(c.id);
  const scope = useScopePrompts(c.id);
  const [params, setParams] = useSearchParams();
  const canReview = useCanStage("adjuster") && !c.locked;
  const every = photos.data ?? [];
  // ?from=<document id>: only the photos printed in that file (the "photos found in this file" chip on Documents)
  const from = params.get("from");
  const fromFile = from ? every.find((p) => p.source?.parent_id === from)?.source : undefined;
  const inFile = fromFile ? every.filter((p) => p.source?.parent_id === from) : every;
  // PRD v2.1 §10.1: by default only the photos tied to a finding (or that need a look); the rest sit behind "All photos".
  const reasons = useMemo(() => new Map((relevant.data?.items ?? []).map((x) => [x.document_id, x.findings])), [relevant.data]);
  const tied = inFile.filter((p) => reasons.has(p.document_id) || p.group === "look");
  const selected = params.get("photo");
  const wantsAll = params.get("all") === "1" || !!fromFile || (!!selected && !tied.some((p) => p.document_id === selected));
  const showAllPhotos = wantsAll;
  const list = showAllPhotos ? inFile : tied;
  const g = group(list);
  const setAll = (on: boolean) =>
    setParams(
      (p) => {
        const x = new URLSearchParams(p);
        if (on) x.set("all", "1");
        else {
          x.delete("all");
          x.delete("photo");
        }
        return x;
      },
      { replace: true },
    );
  const pick = (id: string) =>
    setParams(
      (p) => {
        const x = new URLSearchParams(p);
        x.set("photo", id);
        return x;
      },
      { replace: true },
    );
  const showAll = () =>
    setParams(
      (p) => {
        const x = new URLSearchParams(p);
        x.delete("from");
        x.delete("photo");
        return x;
      },
      { replace: true },
    );

  if (photos.isPending)
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between gap-4">
          <Skeleton className="h-6 w-[26rem] max-w-full" />
          {switcher}
        </div>
        <div className="viewer-grid">
          <Skeleton className="v-stage h-[540px] rounded-[14px]" />
          <Skeleton className="v-panel h-[420px] rounded-xl" />
        </div>
      </div>
    );
  if (photos.error)
    return (
      <div className="space-y-4">
        <div className="flex justify-end">{switcher}</div>
        <ErrorBox error={photos.error} />
      </div>
    );
  if (!inFile.length)
    return (
      <div className="space-y-4">
        <div className="flex justify-end">{switcher}</div>
        <div className="card">
        <Empty
          icon={<Camera className="size-6" />}
          title="No photos on this claim"
          action={
            <Link to={`/claims/${c.id}/documents`} className={btnClass("secondary")}>
              Add photos in Documents
            </Link>
          }
        >
          Upload JPEG, PNG or HEIC photos, or a report with photos in it. Each photo is read for visible damage, with capture-time and duplicate
          checks.
        </Empty>
        </div>
      </div>
    );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        {showAllPhotos ? (
          <Lead g={g} total={list.length} />
        ) : (
          <p className="text-[15px] leading-snug text-fg-2">
            <N n={tied.length} /> of <N n={inFile.length} /> {inFile.length === 1 ? "photo is" : "photos are"} tied to a finding. The rest are under All photos.
          </p>
        )}
        {!fromFile && (
          <span className="inline-flex rounded-lg bg-surface-3 p-0.5 text-[12.5px]" role="group" aria-label="Which photos to show">
            {(
              [
                [false, `Tied to findings (${tied.length})`],
                [true, `All photos (${inFile.length})`],
              ] as const
            ).map(([all, label]) => (
              <button
                key={label}
                type="button"
                aria-pressed={showAllPhotos === all}
                onClick={() => setAll(all)}
                className={cx("press rounded-md px-2.5 py-1 font-medium transition-colors", showAllPhotos === all ? "bg-surface text-fg shadow-[var(--shadow-btn2)]" : "text-fg-3 hover:text-fg")}
              >
                {label}
              </button>
            ))}
          </span>
        )}
        {fromFile && (
          <span className="anim-fade inline-flex items-center gap-1.5 rounded-lg bg-surface py-0.5 pr-0.5 pl-2.5 text-[12.5px] text-fg shadow-[var(--shadow-btn2)]">
            <FileText className="size-3.5 text-fg-3" aria-hidden /> Printed in {fromFile.parent_filename ?? "one file"}
            <span className="text-fg-3">· of {every.length} on the claim</span>
            <button
              type="button"
              aria-label="Show every photo of this claim"
              title="Show every photo"
              onClick={showAll}
              className="press grid size-6 place-items-center rounded-md text-fg-3 hover:bg-surface-3 hover:text-fg"
            >
              <X className="size-3.5" />
            </button>
          </span>
        )}
        <div className="ml-auto">{switcher}</div>
      </div>
      {!showAllPhotos && <ScopePrompts prompts={scope.data ?? []} />}
      {!showAllPhotos && !tied.length ? (
        <div className="card">
          <Empty
            icon={<Camera className="size-6" />}
            title="No photo is tied to a finding"
            action={
              <Button variant="secondary" onClick={() => setAll(true)}>
                Show all {inFile.length} photos
              </Button>
            }
          >
            Photos appear here when a finding cites them or a check needs a person to look. Every photo stays available under All photos and in the Lens.
          </Empty>
        </div>
      ) : (
        <>
          {!showAllPhotos && <WhyList tied={g.order} reasons={reasons} onPick={pick} selected={selected ?? g.order[0]?.document_id ?? null} />}
          <PhotoViewer
            claimId={c.id}
            photos={g.order}
            canReview={canReview}
            selected={selected}
            onSelect={pick}
            below={showAllPhotos ? <Groups g={g} selected={selected ?? g.order[0]?.document_id ?? null} onPick={pick} canReview={canReview} claimId={c.id} /> : undefined}
          />
        </>
      )}
    </div>
  );
}

export default function Photos() {
  const c = useClaim();
  const [params, setParams] = useSearchParams();
  const desc = useDescriptions(c.id);
  const view: View = params.get("view") === "descriptions" ? "descriptions" : "photos";
  const differing = desc.data?.stats?.differing ?? 0;
  const setView = (v: View) =>
    setParams(
      (p) => {
        const x = new URLSearchParams(p);
        if (v === "descriptions") x.set("view", v);
        else x.delete("view");
        return x;
      },
      { replace: true },
    );

  const switcher = (
    <Tabs<View>
      value={view}
      onChange={setView}
      tabs={[
        { key: "photos", label: "Photos" },
        {
          key: "descriptions",
          label: "Descriptions",
          count: differing || undefined,
          tone: differing ? "amber" : undefined,
          title: differing ? `${differing} area${differing === 1 ? "" : "s"} where the documents differ` : "What each document says about each area",
        },
      ]}
    />
  );
  return view === "descriptions" ? <DescriptionsView claimId={c.id} aside={switcher} /> : <PhotosView switcher={switcher} />;
}
