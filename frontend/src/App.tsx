import { Navigate, Route, Routes, useLocation } from "react-router";
import { AuthProvider, useAuth } from "./auth";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";
import { lazy } from "react";
import Login from "./pages/Login";

// Route-level code splitting: each screen is its own chunk; Suspense boundaries sit at the outlets so the shell stays put
const Dashboard = lazy(() => import("./pages/Dashboard"));
const ClaimsList = lazy(() => import("./pages/ClaimsList"));
const Intake = lazy(() => import("./pages/Intake"));
const Placeholder = lazy(() => import("./pages/Placeholder"));
const Reports = lazy(() => import("./pages/Reports"));
const Admin = lazy(() => import("./pages/Admin"));
const ClaimLayout = lazy(() => import("./pages/claim/ClaimLayout"));
const Overview = lazy(() => import("./pages/claim/Overview"));
const Documents = lazy(() => import("./pages/claim/Documents"));
const DocumentView = lazy(() => import("./pages/claim/DocumentView"));
const Photos = lazy(() => import("./pages/claim/Photos"));
const Descriptions = lazy(() => import("./pages/claim/Descriptions"));
const InitialReview = lazy(() => import("./pages/claim/InitialReview"));
const Adjuster = lazy(() => import("./pages/claim/Adjuster"));
const Coverage = lazy(() => import("./pages/claim/Coverage"));
const Estimate = lazy(() => import("./pages/claim/Estimate"));
const Financials = lazy(() => import("./pages/claim/Financials"));
const Settlement = lazy(() => import("./pages/claim/Settlement"));

function Protected() {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <Loading full />;
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(loc.pathname + loc.search)}`} replace />;
  return <Layout />;
}

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route element={<Protected />}>
          <Route index element={<Dashboard />} />
          <Route path="intake" element={<Intake />} />
          <Route path="claims" element={<ClaimsList />} />
          <Route path="claims/:id" element={<ClaimLayout />}>
            <Route index element={<Overview />} />
            <Route path="documents" element={<Documents />} />
            <Route path="documents/:docId" element={<DocumentView />} />
            <Route path="photos" element={<Photos />} />
            <Route path="descriptions" element={<Descriptions />} />
            <Route path="initial-review" element={<InitialReview />} />
            <Route path="coverage" element={<Coverage />} />
            <Route path="adjuster" element={<Adjuster />} />
            <Route path="estimate" element={<Estimate />} />
            <Route path="financials" element={<Financials />} />
            <Route path="settlement" element={<Settlement />} />
          </Route>
          <Route path="reports" element={<Reports />} />
          <Route path="admin" element={<Admin />} />
          <Route path="*" element={<Placeholder title="Page not found" notFound />} />
        </Route>
      </Routes>
    </AuthProvider>
  );
}
