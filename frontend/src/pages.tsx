import { useState, useEffect, useCallback, useMemo, type FormEvent } from "react";
import { createColumnHelper } from "@tanstack/react-table";
import DataTable from "./components/DataTable";
import type { User, Role, Facet, Permission, SearchResult, VectorRecord } from "./types";
import * as api from "./api";
import { useAuth } from "./auth";

// ── Helpers ──────────────────────────────────────────────────────────

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("en-US", {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

// ── Users Page ───────────────────────────────────────────────────────

const userCol = createColumnHelper<User>();

const userColumns = [
  userCol.accessor("id", { header: "ID", size: 60 }),
  userCol.accessor("username", { header: "Username" }),
  userCol.accessor("is_active", {
    header: "Status",
    cell: (info) =>
      info.getValue() ? (
        <span className="inline-block px-1.5 py-0.5 text-xs rounded bg-green-900/50 text-green-400 border border-green-800">
          active
        </span>
      ) : (
        <span className="inline-block px-1.5 py-0.5 text-xs rounded bg-gray-800 text-gray-500 border border-gray-700">
          inactive
        </span>
      ),
  }),
  userCol.accessor("roles", {
    header: "Roles",
    cell: (info) => {
      const roles = info.getValue();
      if (!roles || roles.length === 0) return <span className="text-gray-500">-</span>;
      return (
        <div className="flex gap-1 flex-wrap">
          {roles.map((r) => (
            <span
              key={r}
              className="inline-block px-1.5 py-0.5 text-xs rounded bg-blue-900/40 text-blue-300 border border-blue-800"
            >
              {r}
            </span>
          ))}
        </div>
      );
    },
    enableSorting: false,
  }),
  userCol.accessor("created_at", {
    header: "Created",
    cell: (info) => formatDate(info.getValue()),
  }),
];

export function UsersPage() {
  const [users, setUsers] = useState<User[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [formUsername, setFormUsername] = useState("");
  const [formPassword, setFormPassword] = useState("");
  const [formRoles, setFormRoles] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [u, r] = await Promise.all([api.getUsers(), api.getRoles()]);
      setUsers(u);
      setRoles(r);
    } catch {
      setError("Failed to load users");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.createUser({
        username: formUsername,
        password: formPassword,
        role_names: formRoles.length > 0 ? formRoles : undefined,
      });
      setFormUsername("");
      setFormPassword("");
      setFormRoles([]);
      setShowForm(false);
      await fetchData();
    } catch {
      setError("Failed to create user");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete(id: number, username: string) {
    if (!confirm(`Delete user "${username}"?`)) return;
    try {
      await api.deleteUser(id);
      await fetchData();
    } catch {
      setError("Failed to delete user");
    }
  }

  function toggleRole(roleName: string) {
    setFormRoles((prev) =>
      prev.includes(roleName) ? prev.filter((r) => r !== roleName) : [...prev, roleName]
    );
  }

  const columnsWithActions = [
    ...userColumns,
    userCol.display({
      id: "actions",
      header: "",
      cell: (info) => (
        <button
          onClick={() => handleDelete(info.row.original.id, info.row.original.username)}
          className="text-xs text-red-500 hover:text-red-400 transition-colors"
        >
          Delete
        </button>
      ),
    }),
  ];

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-bold text-gray-400 uppercase tracking-wider">
          Users
        </h2>
        <button
          onClick={() => setShowForm(!showForm)}
          className="px-4 py-2 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded transition-colors"
        >
          {showForm ? "Cancel" : "Add User"}
        </button>
      </div>

      {error && (
        <div className="text-xs text-red-400 bg-red-950 border border-red-800 rounded px-3 py-2">
          {error}
        </div>
      )}

      {showForm && (
        <form
          onSubmit={handleCreate}
          className="bg-gray-900 border border-gray-800 rounded p-4 space-y-3"
        >
          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="text-xs text-gray-400">Username</span>
              <input
                type="text"
                value={formUsername}
                onChange={(e) => setFormUsername(e.target.value)}
                required
                className="mt-1 block w-full bg-gray-900 border border-gray-700 rounded px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-blue-500"
              />
            </label>
            <label className="block">
              <span className="text-xs text-gray-400">Password</span>
              <input
                type="password"
                value={formPassword}
                onChange={(e) => setFormPassword(e.target.value)}
                required
                className="mt-1 block w-full bg-gray-900 border border-gray-700 rounded px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-blue-500"
              />
            </label>
          </div>
          <div>
            <span className="text-xs text-gray-400 block mb-1">Roles</span>
            <div className="flex flex-wrap gap-2">
              {roles.map((role) => (
                <button
                  key={role.id}
                  type="button"
                  onClick={() => toggleRole(role.name)}
                  className={`px-2 py-1 text-xs rounded border transition-colors ${
                    formRoles.includes(role.name)
                      ? "bg-blue-600 border-blue-500 text-white"
                      : "bg-gray-800 border-gray-700 text-gray-400 hover:border-gray-600"
                  }`}
                >
                  {role.name}
                </button>
              ))}
              {roles.length === 0 && (
                <span className="text-xs text-gray-500">No roles available</span>
              )}
            </div>
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="px-4 py-2 text-sm bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded transition-colors"
          >
            {submitting ? "Creating..." : "Create User"}
          </button>
        </form>
      )}

      <DataTable columns={columnsWithActions} data={users} isLoading={loading} />
    </div>
  );
}

// ── Roles Page ───────────────────────────────────────────────────────

const roleCol = createColumnHelper<Role>();

const roleColumns = [
  roleCol.accessor("id", { header: "ID", size: 60 }),
  roleCol.accessor("name", { header: "Name" }),
  roleCol.accessor("description", {
    header: "Description",
    cell: (info) => info.getValue() || <span className="text-gray-500">-</span>,
  }),
  roleCol.accessor("created_at", {
    header: "Created",
    cell: (info) => formatDate(info.getValue()),
  }),
];

export function RolesPage() {
  const [roles, setRoles] = useState<Role[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [formName, setFormName] = useState("");
  const [formDesc, setFormDesc] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setRoles(await api.getRoles());
    } catch {
      setError("Failed to load roles");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.createRole({
        name: formName,
        description: formDesc || undefined,
      });
      setFormName("");
      setFormDesc("");
      setShowForm(false);
      await fetchData();
    } catch {
      setError("Failed to create role");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete(id: number, name: string) {
    if (!confirm(`Delete role "${name}"?`)) return;
    try {
      await api.deleteRole(id);
      await fetchData();
    } catch {
      setError("Failed to delete role");
    }
  }

  const columnsWithActions = [
    ...roleColumns,
    roleCol.display({
      id: "actions",
      header: "",
      cell: (info) => (
        <button
          onClick={() => handleDelete(info.row.original.id, info.row.original.name)}
          className="text-xs text-red-500 hover:text-red-400 transition-colors"
        >
          Delete
        </button>
      ),
    }),
  ];

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-bold text-gray-400 uppercase tracking-wider">
          Roles
        </h2>
        <button
          onClick={() => setShowForm(!showForm)}
          className="px-4 py-2 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded transition-colors"
        >
          {showForm ? "Cancel" : "Add Role"}
        </button>
      </div>

      {error && (
        <div className="text-xs text-red-400 bg-red-950 border border-red-800 rounded px-3 py-2">
          {error}
        </div>
      )}

      {showForm && (
        <form
          onSubmit={handleCreate}
          className="bg-gray-900 border border-gray-800 rounded p-4 space-y-3"
        >
          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="text-xs text-gray-400">Name</span>
              <input
                type="text"
                value={formName}
                onChange={(e) => setFormName(e.target.value)}
                required
                className="mt-1 block w-full bg-gray-900 border border-gray-700 rounded px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-blue-500"
              />
            </label>
            <label className="block">
              <span className="text-xs text-gray-400">Description</span>
              <input
                type="text"
                value={formDesc}
                onChange={(e) => setFormDesc(e.target.value)}
                className="mt-1 block w-full bg-gray-900 border border-gray-700 rounded px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-blue-500"
              />
            </label>
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="px-4 py-2 text-sm bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded transition-colors"
          >
            {submitting ? "Creating..." : "Create Role"}
          </button>
        </form>
      )}

      <DataTable columns={columnsWithActions} data={roles} isLoading={loading} />
    </div>
  );
}

// ── Facets Page ──────────────────────────────────────────────────────

const facetCol = createColumnHelper<Facet>();

const facetColumns = [
  facetCol.accessor("id", { header: "ID", size: 60 }),
  facetCol.accessor("name", { header: "Name" }),
  facetCol.accessor("description", {
    header: "Description",
    cell: (info) => info.getValue() || <span className="text-gray-500">-</span>,
  }),
  facetCol.accessor("created_at", {
    header: "Created",
    cell: (info) => formatDate(info.getValue()),
  }),
];

export function FacetsPage() {
  const [facets, setFacets] = useState<Facet[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [formName, setFormName] = useState("");
  const [formDesc, setFormDesc] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setFacets(await api.getFacets());
    } catch {
      setError("Failed to load facets");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.createFacet({
        name: formName,
        description: formDesc || undefined,
      });
      setFormName("");
      setFormDesc("");
      setShowForm(false);
      await fetchData();
    } catch {
      setError("Failed to create facet");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete(id: number, name: string) {
    if (!confirm(`Delete facet "${name}"?`)) return;
    try {
      await api.deleteFacet(id);
      await fetchData();
    } catch {
      setError("Failed to delete facet");
    }
  }

  const columnsWithActions = [
    ...facetColumns,
    facetCol.display({
      id: "actions",
      header: "",
      cell: (info) => (
        <button
          onClick={() => handleDelete(info.row.original.id, info.row.original.name)}
          className="text-xs text-red-500 hover:text-red-400 transition-colors"
        >
          Delete
        </button>
      ),
    }),
  ];

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-bold text-gray-400 uppercase tracking-wider">
          Facets
        </h2>
        <button
          onClick={() => setShowForm(!showForm)}
          className="px-4 py-2 text-sm bg-blue-600 hover:bg-blue-500 text-white rounded transition-colors"
        >
          {showForm ? "Cancel" : "Add Facet"}
        </button>
      </div>

      {error && (
        <div className="text-xs text-red-400 bg-red-950 border border-red-800 rounded px-3 py-2">
          {error}
        </div>
      )}

      {showForm && (
        <form
          onSubmit={handleCreate}
          className="bg-gray-900 border border-gray-800 rounded p-4 space-y-3"
        >
          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="text-xs text-gray-400">Name</span>
              <input
                type="text"
                value={formName}
                onChange={(e) => setFormName(e.target.value)}
                required
                className="mt-1 block w-full bg-gray-900 border border-gray-700 rounded px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-blue-500"
              />
            </label>
            <label className="block">
              <span className="text-xs text-gray-400">Description</span>
              <input
                type="text"
                value={formDesc}
                onChange={(e) => setFormDesc(e.target.value)}
                className="mt-1 block w-full bg-gray-900 border border-gray-700 rounded px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-blue-500"
              />
            </label>
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="px-4 py-2 text-sm bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded transition-colors"
          >
            {submitting ? "Creating..." : "Create Facet"}
          </button>
        </form>
      )}

      <DataTable columns={columnsWithActions} data={facets} isLoading={loading} />
    </div>
  );
}

// ── Permissions Page ─────────────────────────────────────────────────

export function PermissionsPage() {
  const [roles, setRoles] = useState<Role[]>([]);
  const [facets, setFacets] = useState<Facet[]>([]);
  const [perms, setPerms] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toggling, setToggling] = useState<string | null>(null);

  const key = (roleId: number, facetId: number) => `${roleId}:${facetId}`;

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [r, f, p] = await Promise.all([
        api.getRoles(),
        api.getFacets(),
        api.getPermissions(),
      ]);
      setRoles(r);
      setFacets(f);
      setPerms(new Set(p.map((pm: Permission) => key(pm.role_id, pm.facet_id))));
    } catch {
      setError("Failed to load permissions data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  async function handleToggle(roleId: number, facetId: number) {
    const k = key(roleId, facetId);
    setToggling(k);
    try {
      if (perms.has(k)) {
        await api.revokePermission(roleId, facetId);
        setPerms((prev) => {
          const next = new Set(prev);
          next.delete(k);
          return next;
        });
      } else {
        await api.grantPermission(roleId, facetId);
        setPerms((prev) => new Set(prev).add(k));
      }
    } catch {
      setError("Failed to update permission");
    } finally {
      setToggling(null);
    }
  }

  return (
    <div className="space-y-3">
      <h2 className="text-sm font-bold text-gray-400 uppercase tracking-wider">
        Permissions Matrix
      </h2>

      {error && (
        <div className="text-xs text-red-400 bg-red-950 border border-red-800 rounded px-3 py-2">
          {error}
        </div>
      )}

      {loading ? (
        <div className="bg-gray-900 border border-gray-800 rounded p-8 text-center text-gray-500 text-sm">
          Loading...
        </div>
      ) : roles.length === 0 || facets.length === 0 ? (
        <div className="bg-gray-900 border border-gray-800 rounded p-8 text-center text-gray-500 text-sm">
          No roles or facets configured yet.
        </div>
      ) : (
        <div className="bg-gray-900 border border-gray-800 rounded overflow-auto">
          <table className="w-full text-sm text-left font-mono">
            <thead className="bg-gray-900 sticky top-0 z-10">
              <tr>
                <th className="px-3 py-2 text-xs font-medium text-gray-400 uppercase tracking-wider border-b border-r border-gray-800 sticky left-0 bg-gray-900 z-20 min-w-[140px]">
                  Role / Facet
                </th>
                {facets.map((f) => (
                  <th
                    key={f.id}
                    className="px-3 py-2 text-xs font-medium text-gray-400 uppercase tracking-wider border-b border-gray-800 text-center whitespace-nowrap"
                  >
                    {f.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {roles.map((role) => (
                <tr key={role.id} className="border-b border-gray-800 hover:bg-gray-800/30">
                  <td className="px-3 py-1.5 text-gray-200 border-r border-gray-800 sticky left-0 bg-gray-900 font-medium whitespace-nowrap">
                    {role.name}
                  </td>
                  {facets.map((facet) => {
                    const k = key(role.id, facet.id);
                    const checked = perms.has(k);
                    const isToggling = toggling === k;
                    return (
                      <td key={facet.id} className="px-3 py-1.5 text-center border-gray-800">
                        <input
                          type="checkbox"
                          checked={checked}
                          disabled={isToggling}
                          onChange={() => handleToggle(role.id, facet.id)}
                          className="w-4 h-4 rounded border-gray-600 bg-gray-800 text-blue-500 focus:ring-blue-500 focus:ring-offset-0 cursor-pointer disabled:opacity-50 disabled:cursor-wait accent-blue-500"
                        />
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ── User Permissions Page ─────────────────────────────────────────────

export function UserPermissionsPage() {
  const [users, setUsers] = useState<User[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [facets, setFacets] = useState<Facet[]>([]);
  const [perms, setPerms] = useState<Permission[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toggling, setToggling] = useState<string | null>(null);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [u, r, f, p] = await Promise.all([
        api.getUsers(),
        api.getRoles(),
        api.getFacets(),
        api.getPermissions(),
      ]);
      setUsers(u);
      setRoles(r);
      setFacets(f);
      setPerms(p);
    } catch {
      setError("Failed to load data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const roleNameToId = useMemo(
    () => new Map(roles.map((r) => [r.name, r.id])),
    [roles],
  );

  const roleIdToFacetIds = useMemo(() => {
    const m = new Map<number, Set<number>>();
    for (const p of perms) {
      if (!m.has(p.role_id)) m.set(p.role_id, new Set());
      m.get(p.role_id)!.add(p.facet_id);
    }
    return m;
  }, [perms]);

  function userHasFacet(user: User, facetId: number): boolean {
    return user.roles.some((roleName) => {
      const roleId = roleNameToId.get(roleName);
      return roleId !== undefined && (roleIdToFacetIds.get(roleId)?.has(facetId) ?? false);
    });
  }

  async function handleToggleRole(user: User, role: Role) {
    const key = `${user.id}:${role.name}`;
    setToggling(key);
    try {
      const hasRole = user.roles.includes(role.name);
      const newRoleIds = hasRole
        ? user.roles
            .filter((r) => r !== role.name)
            .map((r) => roleNameToId.get(r))
            .filter((id): id is number => id !== undefined)
        : [
            ...user.roles
              .map((r) => roleNameToId.get(r))
              .filter((id): id is number => id !== undefined),
            role.id,
          ];
      await api.updateUser(user.id, { role_ids: newRoleIds });
      await fetchData();
    } catch {
      setError("Failed to update user roles");
    } finally {
      setToggling(null);
    }
  }

  return (
    <div className="space-y-3">
      <h2 className="text-sm font-bold text-gray-400 uppercase tracking-wider">
        User Permissions
      </h2>

      {error && (
        <div className="text-xs text-red-400 bg-red-950 border border-red-800 rounded px-3 py-2">
          {error}
        </div>
      )}

      {loading ? (
        <div className="bg-gray-900 border border-gray-800 rounded p-8 text-center text-gray-500 text-sm">
          Loading...
        </div>
      ) : users.length === 0 || facets.length === 0 ? (
        <div className="bg-gray-900 border border-gray-800 rounded p-8 text-center text-gray-500 text-sm">
          No users or facets configured yet.
        </div>
      ) : (
        <div className="bg-gray-900 border border-gray-800 rounded overflow-auto">
          <table className="w-full text-sm text-left font-mono">
            <thead className="bg-gray-900 sticky top-0 z-10">
              <tr>
                <th className="px-3 py-2 text-xs font-medium text-gray-400 uppercase tracking-wider border-b border-r border-gray-800 sticky left-0 bg-gray-900 z-20 min-w-[220px]">
                  User / Roles
                </th>
                {facets.map((f) => (
                  <th
                    key={f.id}
                    className="px-3 py-2 text-xs font-medium text-gray-400 uppercase tracking-wider border-b border-gray-800 text-center whitespace-nowrap"
                  >
                    {f.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {users.map((user) => (
                <tr key={user.id} className="border-b border-gray-800 hover:bg-gray-800/30">
                  <td className="px-3 py-2 border-r border-gray-800 sticky left-0 bg-gray-900 z-10">
                    <div className="font-medium text-gray-200 text-sm mb-1.5">
                      {user.username}
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {roles.map((role) => {
                        const hasRole = user.roles.includes(role.name);
                        const key = `${user.id}:${role.name}`;
                        const isToggling = toggling === key;
                        return (
                          <button
                            key={role.id}
                            onClick={() => handleToggleRole(user, role)}
                            disabled={isToggling}
                            title={hasRole ? `Remove role "${role.name}"` : `Add role "${role.name}"`}
                            className={`px-1.5 py-0.5 text-xs rounded border transition-colors disabled:opacity-50 disabled:cursor-wait ${
                              hasRole
                                ? "bg-blue-900/40 text-blue-300 border-blue-800 hover:bg-red-900/30 hover:text-red-300 hover:border-red-800"
                                : "bg-gray-800 text-gray-500 border-gray-700 hover:bg-blue-900/30 hover:text-blue-300 hover:border-blue-800"
                            }`}
                          >
                            {role.name}
                          </button>
                        );
                      })}
                      {roles.length === 0 && (
                        <span className="text-xs text-gray-600">no roles defined</span>
                      )}
                    </div>
                  </td>
                  {facets.map((facet) => {
                    const has = userHasFacet(user, facet.id);
                    return (
                      <td key={facet.id} className="px-3 py-2 text-center">
                        {has ? (
                          <span className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-green-900/40 border border-green-700 text-green-400 text-xs">
                            ✓
                          </span>
                        ) : (
                          <span className="inline-block w-5 h-5 rounded-full bg-gray-800/50 border border-gray-700" />
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <p className="text-xs text-gray-600">
        Effective facet access is derived from role assignments. Click a role badge to add or remove it.
      </p>
    </div>
  );
}

// ── Search Page (Search Explorer) ────────────────────────────────────

const FACET_COLORS: Record<string, string> = {
  customer_feedback: "bg-blue-900/50 text-blue-300 border-blue-800",
  codebase_docs: "bg-green-900/50 text-green-300 border-green-800",
  financial_reports: "bg-yellow-900/50 text-yellow-300 border-yellow-800",
  hr_records: "bg-purple-900/50 text-purple-300 border-purple-800",
};

const FACET_FALLBACK = "bg-gray-800 text-gray-300 border-gray-700";

function facetBadge(name: string) {
  const cls = FACET_COLORS[name] ?? FACET_FALLBACK;
  return (
    <span className={`inline-block px-1.5 py-0.5 text-xs rounded border ${cls}`}>
      {name}
    </span>
  );
}

const searchCol = createColumnHelper<SearchResult>();

export function SearchPage() {
  const { user } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [actAsUserId, setActAsUserId] = useState<number | undefined>(undefined);
  const [vectorText, setVectorText] = useState("");
  const [topK, setTopK] = useState(10);
  const [results, setResults] = useState<SearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searched, setSearched] = useState(false);

  const isAdmin = user?.roles?.includes("admin");

  useEffect(() => {
    if (isAdmin) {
      api.getUsers().then(setUsers).catch(() => {});
    }
  }, [isAdmin]);

  function generateRandom() {
    const vec = Array.from({ length: 1536 }, () => {
      const u1 = Math.random();
      const u2 = Math.random();
      return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
    });
    // Normalize to unit vector
    const norm = Math.sqrt(vec.reduce((s, v) => s + v * v, 0));
    const normalized = vec.map((v) => v / norm);
    setVectorText(JSON.stringify(normalized));
  }

  async function handleSearch(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSearching(true);
    setSearched(true);
    try {
      let embedding: number[];
      try {
        embedding = JSON.parse(vectorText);
        if (!Array.isArray(embedding) || embedding.length !== 1536) {
          throw new Error("Must be a JSON array of 1536 floats");
        }
      } catch (parseErr) {
        setError(parseErr instanceof Error ? parseErr.message : "Invalid vector JSON");
        setSearching(false);
        return;
      }
      const resp = await api.searchVectors(
        { embedding, top_k: topK },
        actAsUserId,
      );
      setResults(resp.results);
    } catch (err) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Search failed";
      setError(msg);
    } finally {
      setSearching(false);
    }
  }

  const searchColumns = [
    searchCol.accessor("id", { header: "ID", size: 60 }),
    searchCol.accessor("facet_name", {
      header: "Facet",
      cell: (info) => facetBadge(info.getValue()),
    }),
    searchCol.accessor("content_text", {
      header: "Content",
      cell: (info) => {
        const txt = info.getValue();
        return (
          <span title={txt} className="text-gray-300">
            {txt.length > 100 ? txt.slice(0, 100) + "..." : txt}
          </span>
        );
      },
    }),
    searchCol.accessor("source_label", {
      header: "Source",
      cell: (info) => info.getValue() || <span className="text-gray-500">-</span>,
    }),
    searchCol.accessor("distance", {
      header: "Distance",
      cell: (info) => (
        <span className="font-mono text-yellow-400">{info.getValue().toFixed(4)}</span>
      ),
    }),
  ];

  return (
    <div className="space-y-3">
      <h2 className="text-sm font-bold text-gray-400 uppercase tracking-wider">
        Search Explorer
      </h2>

      <form onSubmit={handleSearch} className="bg-gray-900 border border-gray-800 rounded p-4 space-y-3">
        {/* Act-as dropdown (admin only) */}
        {isAdmin && (
          <div>
            <label className="text-xs text-gray-400 block mb-1">Act as User</label>
            <select
              value={actAsUserId ?? ""}
              onChange={(e) => setActAsUserId(e.target.value ? Number(e.target.value) : undefined)}
              className="bg-gray-800 border border-gray-700 rounded px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-blue-500 w-64 font-mono"
            >
              <option value="">Current user ({user?.username})</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.username} (id={u.id})
                </option>
              ))}
            </select>
          </div>
        )}

        {/* Vector input */}
        <div>
          <div className="flex items-center justify-between mb-1">
            <label className="text-xs text-gray-400">Query Vector (1536-dim JSON array)</label>
            <button
              type="button"
              onClick={generateRandom}
              className="px-3 py-1 text-xs bg-gray-700 hover:bg-gray-600 text-gray-300 rounded transition-colors border border-gray-600"
            >
              Generate Random
            </button>
          </div>
          <textarea
            value={vectorText}
            onChange={(e) => setVectorText(e.target.value)}
            rows={4}
            placeholder="[0.0123, -0.0456, ...] — paste a 1536-dim vector or click Generate Random"
            className="w-full bg-gray-800 border border-gray-700 rounded px-3 py-2 text-xs text-gray-200 font-mono placeholder-gray-500 focus:outline-none focus:border-blue-500 resize-y"
          />
        </div>

        {/* top_k slider */}
        <div>
          <label className="text-xs text-gray-400 block mb-1">
            top_k: <span className="text-gray-200 font-mono">{topK}</span>
          </label>
          <input
            type="range"
            min={1}
            max={100}
            value={topK}
            onChange={(e) => setTopK(Number(e.target.value))}
            className="w-64 accent-blue-500"
          />
        </div>

        {/* Search button */}
        <button
          type="submit"
          disabled={searching || !vectorText.trim()}
          className="px-6 py-2 text-sm bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded transition-colors font-medium"
        >
          {searching ? "Searching..." : "Search"}
        </button>
      </form>

      {error && (
        <div className="text-xs text-red-400 bg-red-950 border border-red-800 rounded px-3 py-2">
          {error}
        </div>
      )}

      {searched && (
        <div>
          <div className="text-xs text-gray-500 mb-1">
            {results.length} result{results.length !== 1 ? "s" : ""}
          </div>
          <DataTable columns={searchColumns} data={results} isLoading={searching} />
        </div>
      )}
    </div>
  );
}

// ── Vectors Page (Vector Browser) ────────────────────────────────────

const vectorCol = createColumnHelper<VectorRecord>();

export function VectorsPage() {
  const [facets, setFacets] = useState<Facet[]>([]);
  const [vectors, setVectors] = useState<VectorRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(50);
  const [facetFilter, setFacetFilter] = useState<number | undefined>(undefined);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  useEffect(() => {
    api.getFacets().then(setFacets).catch(() => {});
  }, []);

  const fetchVectors = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const resp = await api.getVectors({
        page,
        page_size: pageSize,
        facet_id: facetFilter,
      });
      setVectors(resp.vectors);
      setTotal(resp.total);
    } catch {
      setError("Failed to load vectors");
    } finally {
      setLoading(false);
    }
  }, [page, pageSize, facetFilter]);

  useEffect(() => {
    fetchVectors();
  }, [fetchVectors]);

  function handleFacetChange(val: string) {
    setFacetFilter(val ? Number(val) : undefined);
    setPage(1);
  }

  const vectorColumns = [
    vectorCol.accessor("id", { header: "ID", size: 60 }),
    vectorCol.accessor("facet_name", {
      header: "Facet",
      cell: (info) => facetBadge(info.getValue()),
    }),
    vectorCol.accessor("content_text", {
      header: "Content",
      cell: (info) => {
        const txt = info.getValue();
        return (
          <span title={txt} className="text-gray-300">
            {txt.length > 100 ? txt.slice(0, 100) + "..." : txt}
          </span>
        );
      },
    }),
    vectorCol.accessor("source_label", {
      header: "Source",
      cell: (info) => info.getValue() || <span className="text-gray-500">-</span>,
    }),
    vectorCol.accessor("created_at", {
      header: "Created",
      cell: (info) => formatDate(info.getValue()),
    }),
  ];

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-bold text-gray-400 uppercase tracking-wider">
          Vectors
        </h2>
        <select
          value={facetFilter ?? ""}
          onChange={(e) => handleFacetChange(e.target.value)}
          className="bg-gray-800 border border-gray-700 rounded px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-blue-500 font-mono"
        >
          <option value="">All facets</option>
          {facets.map((f) => (
            <option key={f.id} value={f.id}>
              {f.name}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <div className="text-xs text-red-400 bg-red-950 border border-red-800 rounded px-3 py-2">
          {error}
        </div>
      )}

      <DataTable columns={vectorColumns} data={vectors} isLoading={loading} />

      {/* Pagination */}
      <div className="flex items-center justify-between bg-gray-900 border border-gray-800 rounded px-4 py-2">
        <button
          onClick={() => setPage((p) => Math.max(1, p - 1))}
          disabled={page <= 1 || loading}
          className="px-3 py-1 text-xs bg-gray-700 hover:bg-gray-600 disabled:opacity-30 disabled:cursor-not-allowed text-gray-300 rounded transition-colors border border-gray-600"
        >
          Previous
        </button>
        <span className="text-xs text-gray-400 font-mono">
          Page {page} of {totalPages} ({total} records)
        </span>
        <button
          onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
          disabled={page >= totalPages || loading}
          className="px-3 py-1 text-xs bg-gray-700 hover:bg-gray-600 disabled:opacity-30 disabled:cursor-not-allowed text-gray-300 rounded transition-colors border border-gray-600"
        >
          Next
        </button>
      </div>
    </div>
  );
}
