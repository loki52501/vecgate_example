import {
  BrowserRouter,
  Routes,
  Route,
  Navigate,
} from "react-router-dom";
import { AuthProvider, Login, useAuth } from "./auth";
import Sidebar from "./components/Sidebar";
import {
  UsersPage,
  RolesPage,
  FacetsPage,
  PermissionsPage,
  UserPermissionsPage,
  SearchPage,
  VectorsPage,
} from "./pages";

// ── Layout ──────────────────────────────────────────────────────────

function Shell() {
  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar />

      {/* Main content */}
      <main className="flex-1 overflow-auto p-4">
        <Routes>
          <Route path="/users" element={<UsersPage />} />
          <Route path="/roles" element={<RolesPage />} />
          <Route path="/facets" element={<FacetsPage />} />
          <Route path="/permissions" element={<PermissionsPage />} />
          <Route path="/user-permissions" element={<UserPermissionsPage />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/vectors" element={<VectorsPage />} />
          <Route path="*" element={<Navigate to="/users" replace />} />
        </Routes>
      </main>
    </div>
  );
}

// ── Gate ─────────────────────────────────────────────────────────────

function AuthGate() {
  const { token } = useAuth();
  return token ? <Shell /> : <Login />;
}

// ── App ─────────────────────────────────────────────────────────────

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <AuthGate />
      </BrowserRouter>
    </AuthProvider>
  );
}
