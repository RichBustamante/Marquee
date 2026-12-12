import { useState } from "react";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  BOOK_FORMATS,
  CREATOR_LABEL,
  FORMAT_LABEL,
  STATUSES,
  STATUS_LABEL,
  TYPE_LABEL,
  formatDate,
} from "../lib/format";
import type { BookFormat, MediaRequest, RequestStatus } from "../lib/types";
import { Alert, Modal, Poster, StatusBadge, TypeIcon } from "./ui";

interface Props {
  request: MediaRequest;
  onClose: () => void;
  onChanged: (updated: MediaRequest) => void;
  onDeleted: (id: number) => void;
}

export function RequestDetail({ request, onClose, onChanged, onDeleted }: Props) {
  const { user } = useAuth();
  const isAdmin = !!user?.is_admin;
  const isOwner = user?.id === request.user_id;
  const canEditNotes = isOwner && request.status === "pending";

  const [status, setStatus] = useState<RequestStatus>(request.status);
  const [adminNote, setAdminNote] = useState(request.admin_note ?? "");
  const [notes, setNotes] = useState(request.notes ?? "");
  const [posterUrl, setPosterUrl] = useState(request.poster_url ?? "");
  const [bookFormat, setBookFormat] = useState<BookFormat | null>(request.book_format);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const adminDirty =
    status !== request.status ||
    adminNote !== (request.admin_note ?? "") ||
    posterUrl !== (request.poster_url ?? "") ||
    bookFormat !== request.book_format;
  const notesDirty = notes !== (request.notes ?? "");

  async function run(fn: () => Promise<void>, ok?: string) {
    setBusy(true);
    setError("");
    setSaved("");
    try {
      await fn();
      if (ok) setSaved(ok);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  const saveAdmin = () =>
    run(async () => {
      const updated = await api.updateRequest(request.id, {
        status,
        admin_note: adminNote.trim() || null,
        poster_url: posterUrl.trim() || null,
        ...(bookFormat && bookFormat !== request.book_format ? { book_format: bookFormat } : {}),
        ...(isOwner && notesDirty ? { notes: notes.trim() || null } : {}),
      });
      onChanged(updated);
    }, "Saved");

  const saveNotes = () =>
    run(async () => {
      onChanged(await api.updateRequest(request.id, { notes: notes.trim() || null }));
    }, "Notes updated");

  const remove = () =>
    run(async () => {
      await api.deleteRequest(request.id);
      onDeleted(request.id);
    });

  return (
    <Modal title={request.title} onClose={onClose} wide>
      <div className="detail">
        <div className="detail-poster">
          <Poster src={posterUrl.trim() || request.poster_url} title={request.title} type={request.media_type} />
        </div>
        <div className="detail-body">
          <div className="detail-kicker">
            <TypeIcon type={request.media_type} /> {TYPE_LABEL[request.media_type]}
            {request.book_format && <span>· {FORMAT_LABEL[request.book_format]}</span>}
            {request.year && <span>· {request.year}</span>}
          </div>
          <h2 className="detail-title">{request.title}</h2>
          {request.creator && (
            <p className="muted">
              {CREATOR_LABEL[request.media_type]}: {request.creator}
            </p>
          )}
          <div className="detail-status">
            <StatusBadge status={request.status} />
            <span className="muted small">Updated {formatDate(request.updated_at)}</span>
          </div>

          {request.overview && <p className="overview">{request.overview}</p>}

          <dl className="meta-list">
            <div>
              <dt>Requested by</dt>
              <dd>{request.requested_by}</dd>
            </div>
            <div>
              <dt>Requested</dt>
              <dd>{formatDate(request.created_at)}</dd>
            </div>
            {request.source && (
              <div>
                <dt>Source</dt>
                <dd>{request.source}</dd>
              </div>
            )}
          </dl>

          {request.admin_note && !isAdmin && (
            <div className="note note-admin">
              <strong>Note from admin</strong>
              <p>{request.admin_note}</p>
            </div>
          )}

          {canEditNotes ? (
            <label className="field">
              <span>Your notes</span>
              <textarea
                rows={2}
                maxLength={2000}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Edition, format, language, season…"
              />
            </label>
          ) : (
            request.notes && (
              <div className="note">
                <strong>{isOwner ? "Your notes" : `Notes from ${request.requested_by}`}</strong>
                <p>{request.notes}</p>
              </div>
            )
          )}

          {isAdmin && (
            <section className="admin-panel" aria-label="Admin controls">
              <h3>Update status</h3>
              <div className="segmented" role="radiogroup" aria-label="Status">
                {STATUSES.map((s) => (
                  <button
                    key={s}
                    type="button"
                    role="radio"
                    aria-checked={status === s}
                    className={`seg seg-${s} ${status === s ? "active" : ""}`}
                    onClick={() => setStatus(s)}
                  >
                    {STATUS_LABEL[s]}
                  </button>
                ))}
              </div>
              {request.media_type === "book" && (
                <>
                  <h3>Format</h3>
                  <div className="segmented" role="radiogroup" aria-label="Book format">
                    {BOOK_FORMATS.map((f) => (
                      <button
                        key={f}
                        type="button"
                        role="radio"
                        aria-checked={bookFormat === f}
                        className={`seg ${bookFormat === f ? "active" : ""}`}
                        onClick={() => setBookFormat(f)}
                      >
                        {FORMAT_LABEL[f]}
                      </button>
                    ))}
                  </div>
                </>
              )}
              <label className="field">
                <span>Note to requester</span>
                <textarea
                  rows={2}
                  maxLength={2000}
                  value={adminNote}
                  onChange={(e) => setAdminNote(e.target.value)}
                  placeholder="e.g. Added to the Plex library, or why it was declined"
                />
              </label>
              <label className="field">
                <span>Image URL</span>
                <input
                  type="url"
                  value={posterUrl}
                  onChange={(e) => setPosterUrl(e.target.value)}
                  placeholder="https://…"
                />
              </label>
            </section>
          )}

          <Alert>{error}</Alert>
          <Alert kind="success">{saved}</Alert>

          <div className="detail-actions">
            {isAdmin ? (
              <button className="btn btn-primary" disabled={busy || !(adminDirty || notesDirty)} onClick={saveAdmin}>
                Save changes
              </button>
            ) : (
              canEditNotes && (
                <button className="btn btn-primary" disabled={busy || !notesDirty} onClick={saveNotes}>
                  Save notes
                </button>
              )
            )}
            {(isAdmin || canEditNotes) &&
              (confirmDelete ? (
                <span className="confirm">
                  {isAdmin ? "Delete this request?" : "Cancel this request?"}
                  <button className="btn btn-danger btn-sm" disabled={busy} onClick={remove}>
                    Yes, {isAdmin ? "delete" : "cancel it"}
                  </button>
                  <button className="btn btn-ghost btn-sm" onClick={() => setConfirmDelete(false)}>
                    No
                  </button>
                </span>
              ) : (
                <button className="btn btn-ghost danger-text" onClick={() => setConfirmDelete(true)}>
                  {isAdmin ? "Delete" : "Cancel request"}
                </button>
              ))}
          </div>
        </div>
      </div>
    </Modal>
  );
}
