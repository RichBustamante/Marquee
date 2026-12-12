import { useState, type FormEvent } from "react";
import { Alert } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDate } from "../lib/format";
import { useDocumentTitle } from "../lib/hooks";

export function AccountPage() {
  useDocumentTitle("Account");
  const { user, setUser } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [ok, setOk] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setOk("");
    if (next !== confirm) {
      setError("New passwords don't match");
      return;
    }
    setBusy(true);
    try {
      setUser(await api.changePassword(current, next));
      setCurrent("");
      setNext("");
      setConfirm("");
      setOk("Password changed. Other devices have been signed out.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't change password");
    } finally {
      setBusy(false);
    }
  }

  if (!user) return null;
  return (
    <div className="narrow">
      <div className="page-head">
        <div>
          <h1>Account</h1>
          <p className="muted">
            Signed in as <strong>{user.username}</strong>
            {user.is_admin ? " (admin)" : ""} · member since {formatDate(user.created_at)}
          </p>
        </div>
      </div>
      <form className="panel" onSubmit={submit}>
        <h2>Change password</h2>
        <label className="field">
          <span>Current password</span>
          <input
            type="password"
            autoComplete="current-password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            required
          />
        </label>
        <label className="field">
          <span>New password</span>
          <input
            type="password"
            autoComplete="new-password"
            minLength={8}
            value={next}
            onChange={(e) => setNext(e.target.value)}
            required
          />
        </label>
        <label className="field">
          <span>Confirm new password</span>
          <input
            type="password"
            autoComplete="new-password"
            minLength={8}
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            required
          />
        </label>
        <Alert>{error}</Alert>
        <Alert kind="success">{ok}</Alert>
        <button className="btn btn-primary" disabled={busy}>
          Update password
        </button>
      </form>
    </div>
  );
}
