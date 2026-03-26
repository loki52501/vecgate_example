import { NavLink } from "react-router-dom";
import { useAuth } from "../auth";

const NAV_ITEMS = [
  { to: "/users", label: "Users", icon: "U" },
  { to: "/roles", label: "Roles", icon: "R" },
  { to: "/facets", label: "Facets", icon: "F" },
  { to: "/permissions", label: "Permissions", icon: "P" },
  { to: "/user-permissions", label: "User Perms", icon: "UP" },
  { to: "/search", label: "Search", icon: "S" },
  { to: "/vectors", label: "Vectors", icon: "V" },
] as const;

export default function Sidebar() {
  const { user, logout } = useAuth();

  return (
    <aside className="w-56 flex-shrink-0 bg-gray-900 border-r border-gray-800 flex flex-col">
      {/* Title */}
      <div className="px-4 py-3 border-b border-gray-800">
        <span className="text-sm font-bold text-gray-200 tracking-wide">
          VectorDB ACL
        </span>
      </div>

      {/* Navigation */}
      <nav className="flex-1 py-2 space-y-0.5">
        {NAV_ITEMS.map(({ to, label, icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              `flex items-center gap-2 px-4 py-1.5 text-sm transition-colors ${
                isActive
                  ? "bg-gray-800 text-white border-l-2 border-blue-500 pl-[14px]"
                  : "text-gray-400 hover:text-gray-200 hover:bg-gray-800/50"
              }`
            }
          >
            <span className="w-5 text-center text-xs font-bold text-gray-500">{icon}</span>
            {label}
          </NavLink>
        ))}
      </nav>

      {/* User info */}
      <div className="px-4 py-3 border-t border-gray-800 text-xs text-gray-500 space-y-1.5">
        <div className="truncate" title={user?.username}>
          Logged in as{" "}
          <span className="text-gray-300">{user?.username}</span>
        </div>
        <button
          onClick={logout}
          className="text-red-500 hover:text-red-400 transition-colors"
        >
          Logout
        </button>
      </div>
    </aside>
  );
}
