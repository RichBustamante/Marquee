import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/auth";

export function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  return (
    <div className="shell">
      <header className="topbar">
        <div className="topbar-inner">
          <NavLink to="/" className="brand" aria-label="Marquee home">
            <span className="brand-lights" aria-hidden>
              <i />
              <i />
              <i />
              <i />
            </span>
            Marquee
          </NavLink>
          <nav className="nav">
            <NavLink to="/" end>
              {user?.is_admin ? "All requests" : "My requests"}
            </NavLink>
            <NavLink to="/new" className="nav-cta">
              + New request
            </NavLink>
            {user?.is_admin && <NavLink to="/users">Users</NavLink>}
          </nav>
          <div className="topbar-user">
            <NavLink to="/account" className="user-chip" title="Account settings">
              <span className="avatar" aria-hidden>
                {user?.username.slice(0, 1).toUpperCase()}
              </span>
              <span className="user-name">{user?.username}</span>
              {user?.is_admin && <span className="role-tag">admin</span>}
            </NavLink>
            <button
              className="btn btn-ghost btn-sm"
              onClick={async () => {
                await logout();
                navigate("/login");
              }}
            >
              Sign out
            </button>
          </div>
        </div>
      </header>
      <main className="page">
        <Outlet />
      </main>
    </div>
  );
}
