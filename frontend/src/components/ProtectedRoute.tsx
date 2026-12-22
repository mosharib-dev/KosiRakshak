import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import { Spinner } from "./ui";
import { hasRole } from "../utils/roles";
import type { Role } from "../types";
import type { ReactNode } from "react";

export default function ProtectedRoute({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <Spinner />;
  if (!user) return <Navigate to="/login" state={{ from: loc.pathname }} replace />;
  if (!hasRole(user.role, roles))
    return <div className="p-8 text-center"><h1 className="text-lg font-semibold">Access denied</h1><p className="mt-1 text-sm text-slate-600">Your role does not have access to this page.</p></div>;
  return <>{children}</>;
}
