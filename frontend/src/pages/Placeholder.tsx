import { Link, useLocation } from "react-router";
import { ArrowLeft, House } from "lucide-react";
import { vars } from "../components/motion";
import { btnClass, PageHeader } from "../components/ui";

function NotFound() {
  const loc = useLocation();
  return (
    <div className="grid min-h-[60vh] place-items-center">
      <div className="text-center">
        <div className="relative inline-block">
          <span className="hl-box" style={{ inset: "18% -6% 8%", ...vars({ "--i": 0 }) }} />
          <span className="relative font-display text-[clamp(6rem,18vw,11rem)] leading-none font-bold tracking-[-0.05em] text-fg">404</span>
        </div>
        <h1 className="mt-4 font-display text-2xl font-semibold text-fg">No evidence at this address</h1>
        <p className="mx-auto mt-2 max-w-sm text-sm text-fg-3">
          Nothing lives at <code className="rounded bg-surface-3 px-1 py-0.5 text-xs text-fg-2">{loc.pathname}</code>. The link may be old, or the
          claim number mistyped.
        </p>
        <div className="mt-6 flex justify-center gap-2">
          <Link to="/" className={btnClass()}>
            <House className="size-4" /> Home
          </Link>
          <Link to="/workbench" className={btnClass("secondary")}>
            <ArrowLeft className="size-4" /> All claims
          </Link>
        </div>
      </div>
    </div>
  );
}

export default function Placeholder({ title, notFound }: { title: string; notFound?: boolean }) {
  if (notFound) return <NotFound />;
  return <PageHeader title={title} sub="Planned after the 10 Nov release." />;
}
