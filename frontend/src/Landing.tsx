import { Navigate } from "react-router";
import { useAuth } from "./auth";

/** Where a signed-in user lands at "/" and after login: the Leadership Dashboard with `portfolio.view`, else the Workbench. */
export const landingPath = (can: (perm: string) => boolean) => (can("portfolio.view") ? "/leadership" : "/workbench");

export default function Landing() {
  const { can } = useAuth();
  return <Navigate to={landingPath(can)} replace />;
}
