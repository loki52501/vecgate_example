import axios from "axios";
import type {
  TokenResponse,
  MeResponse,
  User,
  Role,
  Facet,
  Permission,
  SearchResult,
  VectorRecord,
} from "./types";

const api = axios.create({
  baseURL: import.meta.env.PROD
    ? (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "/"
    : "/api",
});

// ── Token wiring (set by AuthProvider) ──────────────────────────────

let tokenGetter: () => string | null = () => null;
let logoutFn: () => void = () => {};

export function setTokenGetter(fn: () => string | null) {
  tokenGetter = fn;
}

export function setLogoutFn(fn: () => void) {
  logoutFn = fn;
}

// ── Interceptors ────────────────────────────────────────────────────

api.interceptors.request.use((config) => {
  const token = tokenGetter();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401) {
      logoutFn();
    }
    return Promise.reject(err);
  },
);

// ── Auth ────────────────────────────────────────────────────────────

export async function login(
  username: string,
  password: string,
): Promise<TokenResponse> {
  const { data } = await api.post<TokenResponse>("/auth/login", { username, password });
  return data;
}

export async function getMe(): Promise<MeResponse> {
  const { data } = await api.get<MeResponse>("/auth/me");
  return data;
}

export async function refresh(): Promise<TokenResponse> {
  const { data } = await api.post<TokenResponse>("/auth/refresh");
  return data;
}

// ── Users ───────────────────────────────────────────────────────────

export async function getUsers(): Promise<User[]> {
  const { data } = await api.get<User[]>("/admin/users");
  return data;
}

export async function createUser(body: {
  username: string;
  password: string;
  is_active?: boolean;
  role_names?: string[];
}): Promise<User> {
  const { data } = await api.post<User>("/admin/users", body);
  return data;
}

export async function updateUser(
  id: number,
  body: Partial<{ is_active: boolean; role_ids: number[] }>,
): Promise<User> {
  const { data } = await api.put<User>(`/admin/users/${id}`, body);
  return data;
}

export async function deleteUser(id: number): Promise<void> {
  await api.delete(`/admin/users/${id}`);
}

// ── Roles ───────────────────────────────────────────────────────────

export async function getRoles(): Promise<Role[]> {
  const { data } = await api.get<Role[]>("/admin/roles");
  return data;
}

export async function createRole(body: {
  name: string;
  description?: string;
}): Promise<Role> {
  const { data } = await api.post<Role>("/admin/roles", body);
  return data;
}

export async function updateRole(
  id: number,
  body: Partial<{ name: string; description: string }>,
): Promise<Role> {
  const { data } = await api.put<Role>(`/admin/roles/${id}`, body);
  return data;
}

export async function deleteRole(id: number): Promise<void> {
  await api.delete(`/admin/roles/${id}`);
}

// ── Facets ──────────────────────────────────────────────────────────

export async function getFacets(): Promise<Facet[]> {
  const { data } = await api.get<Facet[]>("/admin/facets");
  return data;
}

export async function createFacet(body: {
  name: string;
  description?: string;
}): Promise<Facet> {
  const { data } = await api.post<Facet>("/admin/facets", body);
  return data;
}

export async function updateFacet(
  id: number,
  body: Partial<{ name: string; description: string }>,
): Promise<Facet> {
  const { data } = await api.put<Facet>(`/admin/facets/${id}`, body);
  return data;
}

export async function deleteFacet(id: number): Promise<void> {
  await api.delete(`/admin/facets/${id}`);
}

// ── Permissions ─────────────────────────────────────────────────────

export async function getPermissions(): Promise<Permission[]> {
  const { data } = await api.get<Permission[]>("/admin/permissions");
  return data;
}

export async function grantPermission(
  roleId: number,
  facetId: number,
): Promise<Permission> {
  const { data } = await api.post<Permission>("/admin/permissions", {
    role_id: roleId,
    facet_id: facetId,
  });
  return data;
}

export async function revokePermission(
  roleId: number,
  facetId: number,
): Promise<void> {
  await api.delete("/admin/permissions", {
    data: { role_id: roleId, facet_id: facetId },
  });
}

// ── Vectors / Search ────────────────────────────────────────────────

export async function searchVectors(
  body: { embedding: number[]; top_k?: number },
  actAsUserId?: number,
): Promise<{ results: SearchResult[] }> {
  const headers: Record<string, string> = {};
  if (actAsUserId != null) {
    headers["X-Act-As-User"] = String(actAsUserId);
  }
  const { data } = await api.post<{ results: SearchResult[] }>("/search", body, { headers });
  return data;
}

export interface VectorsResponse {
  vectors: VectorRecord[];
  total: number;
  page: number;
  page_size: number;
}

export async function getVectors(params?: {
  facet_id?: number;
  page?: number;
  page_size?: number;
}): Promise<VectorsResponse> {
  const { data } = await api.get<VectorsResponse>("/vectors", { params });
  return data;
}

export async function insertVector(body: {
  facet_name: string;
  content_text: string;
  source_label?: string;
}): Promise<VectorRecord> {
  const { data } = await api.post<VectorRecord>("/data/insert", body);
  return data;
}

export async function bulkInsertVectors(body: {
  items: { facet_name: string; content_text: string; source_label?: string }[];
}): Promise<{ inserted: number }> {
  const { data } = await api.post<{ inserted: number }>(
    "/data/bulk-insert",
    body,
  );
  return data;
}

// ── Health ──────────────────────────────────────────────────────────

export async function getHealth(): Promise<{ status: string }> {
  const { data } = await api.get<{ status: string }>("/health");
  return data;
}

export default api;
