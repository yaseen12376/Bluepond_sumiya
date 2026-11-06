import { Navigate, Route, Routes, useLocation } from "react-router";
import { AuthProvider, useAuth } from "./auth";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import ClaimsList from "./pages/ClaimsList";
import Intake from "./pages/Intake";
import Placeholder from "./pages/Placeholder";
import ClaimLayout from "./pages/claim/ClaimLayout";
import Overview from "./pages/claim/Overview";
import Documents from "./pages/claim/Documents";
import DocumentView from "./pages/claim/DocumentView";
import Photos from "./pages/claim/Photos";
import InitialReview from "./pages/claim/InitialReview";
import StagePage from "./pages/claim/StagePage";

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
            <Route path="initial-review" element={<InitialReview />} />
            <Route path="coverage" element={<StagePage key="coverage" stage="coverage" />} />
            <Route path="adjuster" element={<StagePage key="adjuster" stage="adjuster" />} />
            <Route path="estimate" element={<StagePage key="estimate" stage="estimate" />} />
            <Route path="financials" element={<StagePage key="financials" stage="financials" />} />
            <Route path="settlement" element={<StagePage key="settlement" stage="settlement" />} />
          </Route>
          <Route path="reports" element={<Placeholder title="Reports" />} />
          <Route path="admin" element={<Placeholder title="Administration" />} />
          <Route path="*" element={<Placeholder title="Page not found" notFound />} />
        </Route>
      </Routes>
    </AuthProvider>
  );
}
