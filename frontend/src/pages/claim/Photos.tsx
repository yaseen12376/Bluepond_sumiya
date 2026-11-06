import { Link, useSearchParams } from "react-router";
import { Camera, CircleDot, Eye, Images, ScanSearch, TriangleExclamationPoint as TriangleAlert } from "lucide-react";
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
  const list = photos.data ?? [];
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
