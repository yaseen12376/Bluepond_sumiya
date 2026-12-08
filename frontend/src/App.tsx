import { Navigate, Route, Routes, useLocation, useParams } from "react-router";
import { AuthProvider, useAuth } from "./auth";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";
import { lazy } from "react";
import Landing, { landingPath } from "./Landing";
import Login from "./pages/Login";

// Route-level code splitting: each screen is its own chunk; Suspense boundaries sit at the outlets so the shell stays put
const Leadership = lazy(() => import("./pages/Leadership"));
const Workbench = lazy(() => import("./pages/Workbench"));
const AuditTrail = lazy(() => import("./pages/AuditTrail"));
const ReportsList = lazy(() => import("./pages/ReportsList"));
const Intake = lazy(() => import("./pages/Intake"));
const Placeholder = lazy(() => import("./pages/Placeholder"));
const Admin = lazy(() => import("./pages/Admin"));
const ClaimLayout = lazy(() => import("./pages/claim/ClaimLayout"));
const Overview = lazy(() => import("./pages/claim/Overview"));
const Documents = lazy(() => import("./pages/claim/Documents"));
const DocumentView = lazy(() => import("./pages/claim/DocumentView"));
const Photos = lazy(() => import("./pages/claim/Photos"));
const Descriptions = lazy(() => import("./pages/claim/Descriptions"));
const InitialReview = lazy(() => import("./pages/claim/InitialReview"));
const Adjuster = lazy(() => import("./pages/claim/Adjuster"));
const Estimate = lazy(() => import("./pages/claim/Estimate"));
const Supporting = lazy(() => import("./pages/claim/Supporting"));
const Sol = lazy(() => import("./pages/claim/Sol"));
const Settlement = lazy(() => import("./pages/claim/Settlement"));

function Protected() {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <Loading full />;
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(loc.pathname + loc.search)}`} replace />;
  return <Layout />;
}

/** Redirect keeping the query string (filters, ?tab=). */
function KeepSearch({ to }: { to: string }) {
  const { search } = useLocation();
  return <Navigate to={{ pathname: to, search }} replace />;
}

/** Old claim-stage URLs (/claims/:id/coverage, /financials) go to the renamed stage pages. */
function StageRedirect({ to }: { to: string }) {
  const { id } = useParams();
  const { search } = useLocation();
  return <Navigate to={{ pathname: `/claims/${id}/${to}`, search }} replace />;
}

/** Reports (7 Dec 2026, the client's prototype): the audit reports and claim audit packs, for those who see the
 *  portfolio; anyone else goes to their landing page. */
function ReportsRoute() {
  const { can } = useAuth();
  return can("portfolio.view") ? <ReportsList /> : <Navigate to={landingPath(can)} replace />;
}

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route element={<Protected />}>
          <Route index element={<Landing />} />
          <Route path="leadership" element={<Leadership />} />
          <Route path="workbench" element={<Workbench />} />
          <Route path="audit" element={<AuditTrail />} />
          <Route path="intake" element={<Intake />} />
          <Route path="claims" element={<KeepSearch to="/workbench" />} />
          <Route path="claims/:id" element={<ClaimLayout />}>
            <Route index element={<Overview />} />
            <Route path="documents" element={<Documents />} />
            <Route path="documents/:docId" element={<DocumentView />} />
            <Route path="photos" element={<Photos />} />
            <Route path="descriptions" element={<Descriptions />} />
            <Route path="initial-review" element={<InitialReview />} />
            <Route path="coverage" element={<StageRedirect to="initial-review" />} />
            <Route path="adjuster" element={<Adjuster />} />
            <Route path="estimate" element={<Estimate />} />
            <Route path="financials" element={<StageRedirect to="supporting" />} />
            <Route path="supporting" element={<Supporting />} />
            <Route path="sol" element={<Sol />} />
            <Route path="settlement" element={<Settlement />} />
          </Route>
          <Route path="reports" element={<ReportsRoute />} />
          <Route path="admin" element={<Admin />} />
          <Route path="*" element={<Placeholder title="Page not found" notFound />} />
        </Route>
      </Routes>
    </AuthProvider>
  );
}
