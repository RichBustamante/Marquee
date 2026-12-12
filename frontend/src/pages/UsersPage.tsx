import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Alert, Modal } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDate } from "../lib/format";
import { useDocumentTitle } from "../lib/hooks";
import type { UserWithStats } from "../lib/types";

const msg = (err: unknown) => (err instanceof ApiError ? err.message : "Something went wrong");

export function UsersPage() {
  useDocumentTitle("Users");
  const { user: me } = useAuth();
  const [users, setUsers] = useState<UserWithStats[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [resetFor, setResetFor] = useState<UserWithStats | null>(null);
  const [deleteFor, setDeleteFor] = useState<UserWithStats | null>(null);

  const reload = useCallback(() => {
    api
      .listUsers()
      .then(setUsers)
      .catch((e) => setError(msg(e)));
  }, []);
  useEffect(reload, [reload]);

  async function patch(u: UserWithStats, change: { is_admin?: boolean; is_active?: boolean }, done: string) {
    setError("");
    setNotice("");
    try {
      await api.updateUser(u.id, change);
      setNotice(done);
      reload();
    } catch (e) {
      setError(msg(e));
    }
  }

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Users</h1>
          <p className="muted">Only admins can create accounts. Share the username and password with the person directly.</p>
        </div>
      </div>

      <CreateUserForm
        onCreated={(name) => {
          setNotice(`Created ${name}`);
          setError("");
          reload();
        }}
      />

      <Alert>{error}</Alert>
      <Alert kind="success">{notice}</Alert>

      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>User</th>
              <th>Role</th>
              <th>Status</th>
              <th className="num">Requests</th>
              <th>Created</th>
              <th aria-label="Actions" />
            </tr>
          </thead>
          <tbody>
            {users.map((u) => {
              const self = u.id === me?.id;
              return (
                <tr key={u.id} className={u.is_active ? "" : "row-muted"}>
                  <td>
                    <span className="avatar avatar-sm" aria-hidden>
                      {u.username.slice(0, 1).toUpperCase()}
                    </span>
                    <strong>{u.username}</strong>
                    {self && <span className="muted small"> (you)</span>}
                  </td>
                  <td>{u.is_admin ? <span className="role-tag">admin</span> : "User"}</td>
                  <td>{u.is_active ? "Active" : "Disabled"}</td>
                  <td className="num">
                    {u.request_count > 0 ? <Link to={`/?user=${u.id}`}>{u.request_count}</Link> : 0}
                  </td>
                  <td className="muted small">{formatDate(u.created_at)}</td>
                  <td className="actions">
                    {!self && (
                      <>
                        <button
                          className="btn btn-ghost btn-sm"
                          onClick={() =>
                            patch(
                              u,
                              { is_admin: !u.is_admin },
                              u.is_admin ? `${u.username} is no longer an admin` : `${u.username} is now an admin`,
                            )
                          }
                        >
                          {u.is_admin ? "Remove admin" : "Make admin"}
                        </button>
                        <button
                          className="btn btn-ghost btn-sm"
                          onClick={() =>
                            patch(
                              u,
                              { is_active: !u.is_active },
                              u.is_active ? `Disabled ${u.username}` : `Re-enabled ${u.username}`,
                            )
                          }
                        >
                          {u.is_active ? "Disable" : "Enable"}
                        </button>
                      </>
                    )}
                    <button className="btn btn-ghost btn-sm" onClick={() => setResetFor(u)}>
                      Reset password
                    </button>
                    {!self && (
                      <button className="btn btn-ghost btn-sm danger-text" onClick={() => setDeleteFor(u)}>
                        Delete
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {resetFor && (
        <ResetPasswordModal
          user={resetFor}
          onClose={() => setResetFor(null)}
          onDone={() => {
            setNotice(`Password reset for ${resetFor.username}. They've been signed out everywhere.`);
            setResetFor(null);
          }}
        />
      )}
      {deleteFor && (
        <Modal title="Delete user" onClose={() => setDeleteFor(null)}>
          <h2>Delete {deleteFor.username}?</h2>
          <p className="muted">
            This permanently removes the account and its {deleteFor.request_count}{" "}
            {deleteFor.request_count === 1 ? "request" : "requests"}. To keep their history, disable the account
            instead.
          </p>
          <div className="detail-actions">
            <button
              className="btn btn-danger"
              onClick={async () => {
                try {
                  await api.deleteUser(deleteFor.id);
                  setNotice(`Deleted ${deleteFor.username}`);
                  reload();
                } catch (e) {
                  setError(msg(e));
                }
                setDeleteFor(null);
              }}
            >
              Delete user
            </button>
            <button className="btn btn-ghost" onClick={() => setDeleteFor(null)}>
              Cancel
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}

function CreateUserForm({ onCreated }: { onCreated: (username: string) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [isAdmin, setIsAdmin] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const u = await api.createUser(username, password, isAdmin);
      setUsername("");
      setPassword("");
      setIsAdmin(false);
      onCreated(u.username);
    } catch (err) {
      setError(msg(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="panel create-user" onSubmit={submit}>
      <h2>Add a user</h2>
      <div className="field-row">
        <label className="field">
          <span>Username</span>
          <input
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="off"
            autoCapitalize="none"
            required
            minLength={2}
            maxLength={32}
            pattern="[A-Za-z0-9][A-Za-z0-9._\-]{1,31}"
            title="2–32 letters, digits, '.', '_' or '-'"
          />
        </label>
        <label className="field">
          <span>Temporary password</span>
          <input
            type="text"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
            required
            minLength={8}
          />
        </label>
        <label className="check">
          <input type="checkbox" checked={isAdmin} onChange={(e) => setIsAdmin(e.target.checked)} />
          Admin
        </label>
        <button className="btn btn-primary" disabled={busy}>
          Create user
        </button>
      </div>
      <Alert>{error}</Alert>
    </form>
  );
}

function ResetPasswordModal({
  user,
  onClose,
  onDone,
}: {
  user: UserWithStats;
  onClose: () => void;
  onDone: () => void;
}) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      await api.updateUser(user.id, { password });
      onDone();
    } catch (err) {
      setError(msg(err));
    }
  }

  return (
    <Modal title="Reset password" onClose={onClose}>
      <form onSubmit={submit}>
        <h2>Reset password for {user.username}</h2>
        <label className="field">
          <span>New password</span>
          <input
            type="text"
            autoFocus
            minLength={8}
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        <Alert>{error}</Alert>
        <div className="detail-actions">
          <button className="btn btn-primary">Set password</button>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>
    </Modal>
  );
}
