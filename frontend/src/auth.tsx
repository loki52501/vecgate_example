import {
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
  type ReactNode,
  type FormEvent,
} from "react";
import type { MeResponse } from "./types";
import * as api from "./api";
import { setTokenGetter, setLogoutFn } from "./api";

// ── Context ─────────────────────────────────────────────────────────

interface AuthCtx {
  token: string | null;
  user: MeResponse | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthCtx | null>(null);

export function useAuth(): AuthCtx {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

// ── Provider ────────────────────────────────────────────────────────

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<MeResponse | null>(null);

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
  }, []);

  // Wire api interceptors
  useEffect(() => {
    setTokenGetter(() => token);
    setLogoutFn(logout);
  }, [token, logout]);

  const login = useCallback(async (username: string, password: string) => {
    const res = await api.login(username, password);
    setToken(res.access_token);
    // fetch user details with the new token — need to set getter first
    setTokenGetter(() => res.access_token);
    const me = await api.getMe();
    setUser(me);
  }, []);

  return (
    <AuthContext.Provider value={{ token, user, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

// ── Login Component ─────────────────────────────────────────────────

export function Login() {
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await login(username, password);
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Login failed";
      setError(msg);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex items-center justify-center min-h-screen">
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-sm bg-gray-900 border border-gray-700 rounded p-6 space-y-4"
      >
        <h1 className="text-sm font-bold text-gray-300 uppercase tracking-wider">
          ACL Vector DB — Login
        </h1>

        {error && (
          <div className="text-xs text-red-400 bg-red-950 border border-red-800 rounded px-3 py-2">
            {error}
          </div>
        )}

        <label className="block">
          <span className="text-xs text-gray-400">Username</span>
          <input
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
            autoFocus
            className="mt-1 block w-full bg-gray-800 border border-gray-700 rounded px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-blue-500"
          />
        </label>

        <label className="block">
          <span className="text-xs text-gray-400">Password</span>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            className="mt-1 block w-full bg-gray-800 border border-gray-700 rounded px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-blue-500"
          />
        </label>

        <button
          type="submit"
          disabled={loading}
          className="w-full bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white text-sm font-medium rounded px-3 py-1.5 transition-colors"
        >
          {loading ? "Authenticating…" : "Sign In"}
        </button>
      </form>
    </div>
  );
}
