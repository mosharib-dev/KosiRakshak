import { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./hooks/useAuth";
import AppLayout from "./layouts/AppLayout";
import ProtectedRoute from "./components/ProtectedRoute";
import Landing from "./pages/Landing";
import { LoginPage, RegisterPage } from "./pages/AuthPages";
const Dashboard = lazy(() => import("./pages/Dashboard"));
import Profile from "./pages/Profile";
const Admin = lazy(() => import("./pages/Admin"));
import Placeholder from "./pages/Placeholder";
import Analytics from "./pages/Analytics";
const MapPage = lazy(() => import("./pages/MapPage"));
import Villages from "./pages/Villages";
import VillageDetail from "./pages/VillageDetail";
import Incidents from "./pages/Incidents";
import IncidentReport from "./pages/IncidentReport";
import IncidentDetail from "./pages/IncidentDetail";
import Relief from "./pages/Relief";
import FloodIntelligence from "./pages/FloodIntelligence";
import AiAnalysis from "./pages/AiAnalysis";

const P = (title: string, phase: number, summary: string, planned: string[]) => <Placeholder title={title} phase={phase} summary={summary} planned={planned} />;

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Suspense fallback={<p role="status" className="p-6 text-center text-sm text-slate-500">Loading…</p>}>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/app" element={<AppLayout />}>
            <Route index element={<Dashboard />} />
            <Route path="flood-intelligence" element={<FloodIntelligence />} />
            <Route path="map" element={<MapPage />} />
            <Route path="villages" element={<Villages />} />
            <Route path="villages/:id" element={<VillageDetail />} />
            <Route path="incidents" element={<Incidents />} />
            <Route path="incidents/new" element={<IncidentReport />} />
            <Route path="incidents/:id" element={<IncidentDetail />} />
            <Route path="analytics" element={<ProtectedRoute roles={["coordinator", "admin"]}><Analytics /></ProtectedRoute>} />
            <Route path="relief" element={<ProtectedRoute roles={["coordinator", "admin"]}><Relief /></ProtectedRoute>} />
            <Route path="ai" element={<ProtectedRoute roles={["coordinator", "admin"]}><AiAnalysis /></ProtectedRoute>} />
            <Route path="profile" element={<ProtectedRoute><Profile /></ProtectedRoute>} />
            <Route path="admin" element={<ProtectedRoute roles={["admin"]}><Admin /></ProtectedRoute>} />
            <Route path="*" element={<Navigate to="/app" replace />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  );
}
