import { Link, useSearchParams } from "react-router";
import { Camera, CircleDot, Eye, FileText, Images, ScanSearch, TriangleExclamationPoint as TriangleAlert, X } from "lucide-react";
import { usePhotos } from "../../hooks";
import { PhotoViewer } from "../../components/PhotoViewer";
import { useCanStage } from "../../components/StageControls";
import { btnClass, Empty, ErrorBox, SectionHeader, Skeleton, Stat } from "../../components/ui";
import { useClaim } from "./ClaimLayout";

export default function Photos() {
  const c = useClaim();
  const photos = usePhotos(c.id);
  const [params, setParams] = useSearchParams();
  const canReview = useCanStage("adjuster") && !c.locked;
  const every = photos.data ?? [];
  // ?from=<document id>: only the photos printed in that file (the "photos found in this file" chip on Documents)
  const from = params.get("from");
  const fromFile = from ? every.find((p) => p.source?.parent_id === from)?.source : undefined;
  const list = fromFile ? every.filter((p) => p.source?.parent_id === from) : every;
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
  const analyzed = list.filter((p) => p.analysis).length;
  const observations = list.reduce((n, p) => n + (p.analysis?.observations.length ?? 0), 0);
  const toReview = list.filter((p) => p.needs_review).length;
  const signals = list.filter((p) => p.meta?.signals?.some((s) => s.severity === "review")).length;

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Damage photos"
        sub="What the local vision model can see in each photo. It describes visible damage only; cause, coverage and safety stay with people."
      />
      {photos.isPending ? (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            {Array.from({ length: 5 }, (_, i) => (
              <Skeleton key={i} className="h-[68px]" />
            ))}
          </div>
          <Skeleton className="h-[540px]" />
        </>
      ) : photos.error ? (
        <ErrorBox error={photos.error} />
      ) : !list.length ? (
        <div className="card">
          <Empty
            icon={<Camera className="size-6" />}
            title="No damage photos on this claim"
            action={
              <Link to={`/claims/${c.id}/documents`} className={btnClass("secondary")}>
                Add photos in Documents
              </Link>
            }
          >
            Upload JPEG, PNG or HEIC photos. Each one gets a damage read with boxes, plus capture-time and duplicate checks.
          </Empty>
        </div>
      ) : (
        <>
          {fromFile && (
            <div className="anim-fade flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 py-1 pr-1 pl-3 text-sm font-medium text-brand-800 ring-1 ring-brand-200/70">
                <FileText className="size-3.5" /> Photos printed in {fromFile.parent_filename ?? "one file"}
                <span className="text-brand-600 tabular">· {list.length}</span>
                <button type="button" aria-label="Show every photo of this claim" title="Show every photo" onClick={showAll} className="press grid size-6 place-items-center rounded-full hover:bg-brand-100">
                  <X className="size-3.5" />
                </button>
              </span>
              <span className="text-xs text-slate-500">of {every.length} photos on this claim</span>
            </div>
          )}
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            <Stat label="Photos" value={list.length} icon={<Images className="size-4" />} tone="blue" />
            <Stat label="Analyzed" value={`${analyzed} / ${list.length}`} icon={<ScanSearch className="size-4" />} tone="indigo" />
            <Stat label="Observations" value={observations} icon={<CircleDot className="size-4" />} tone="orange" />
            <Stat label="Waiting for review" value={toReview} icon={<Eye className="size-4" />} tone={toReview ? "amber" : "green"} />
            <Stat
              label="With review signals"
              value={signals}
              hint="Capture date, edits, location, duplicates"
              icon={<TriangleAlert className="size-4" />}
              tone={signals ? "amber" : "slate"}
            />
          </div>
          <PhotoViewer
            claimId={c.id}
            photos={list}
            canReview={canReview}
            selected={params.get("photo")}
            onSelect={(id) =>
              setParams(
                (p) => {
                  const x = new URLSearchParams(p);
                  x.set("photo", id);
                  return x;
                },
                { replace: true },
              )
            }
          />
        </>
      )}
    </div>
  );
}
