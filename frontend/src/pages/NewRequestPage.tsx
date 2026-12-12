import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Alert, Modal, Poster, Spinner, TypeIcon } from "../components/ui";
import { api, ApiError } from "../lib/api";
import {
  BOOK_FORMATS,
  CREATOR_LABEL,
  FORMAT_LABEL,
  MEDIA_TYPES,
  TYPE_LABEL,
  TYPE_LABEL_PLURAL,
} from "../lib/format";
import { useDebounced, useDocumentTitle } from "../lib/hooks";
import type { BookFormat, MediaType, MetadataResult, NewRequest } from "../lib/types";

const NOTES_PLACEHOLDER: Record<MediaType, string> = {
  book: "Edition, language, narrator…",
  movie: "Quality, edition (director's cut), subtitles…",
  show: "Which seasons? Quality? Subtitles?",
};

/** Ebook / audiobook picker shown for book requests. */
function FormatPicker({ value, onChange }: { value: BookFormat | null; onChange: (f: BookFormat) => void }) {
  return (
    <div className="segmented" role="radiogroup" aria-label="Book format">
      {BOOK_FORMATS.map((f) => (
        <button
          key={f}
          type="button"
          role="radio"
          aria-checked={value === f}
          className={`seg ${value === f ? "active" : ""}`}
          onClick={() => onChange(f)}
        >
          {FORMAT_LABEL[f]}
        </button>
      ))}
    </div>
  );
}

const PLACEHOLDER: Record<MediaType, string> = {
  book: "Search by title or author — e.g. Project Hail Mary",
  movie: "Search movies — e.g. Arrival",
  show: "Search TV shows — e.g. Severance",
};

export function NewRequestPage() {
  useDocumentTitle("New request");
  const navigate = useNavigate();
  const [type, setType] = useState<MediaType>("movie");
  const [bookFormat, setBookFormat] = useState<BookFormat>("ebook");
  const [query, setQuery] = useState("");
  const debounced = useDebounced(query.trim(), 400);
  const [results, setResults] = useState<MetadataResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [picked, setPicked] = useState<NewRequest | null>(null);
  const [manual, setManual] = useState(false);

  useEffect(() => {
    if (debounced.length < 2) {
      setResults([]);
      setSearchError("");
      return;
    }
    const ctrl = new AbortController();
    setSearching(true);
    setSearchError("");
    api
      .search(type, debounced, bookFormat, ctrl.signal)
      .then((r) => setResults(r))
      .catch((err) => {
        if (ctrl.signal.aborted) return;
        setResults([]);
        setSearchError(err instanceof ApiError ? err.message : "Search failed");
      })
      .finally(() => !ctrl.signal.aborted && setSearching(false));
    return () => ctrl.abort();
  }, [type, bookFormat, debounced]);

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>New request</h1>
          <p className="muted">Find what you want, then send the request. Pick the cover that matches the edition you mean.</p>
        </div>
      </div>

      <div className="type-tabs" role="tablist" aria-label="Media type">
        {MEDIA_TYPES.map((t) => (
          <button
            key={t}
            role="tab"
            aria-selected={type === t}
            className={`type-tab ${type === t ? "active" : ""}`}
            onClick={() => setType(t)}
          >
            <TypeIcon type={t} size={20} />
            {TYPE_LABEL_PLURAL[t]}
          </button>
        ))}
      </div>

      {type === "book" && (
        <div className="format-row">
          <span className="muted">Format</span>
          <FormatPicker value={bookFormat} onChange={setBookFormat} />
        </div>
      )}

      <div className="search search-lg">
        <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden>
          <circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" strokeWidth="2" />
          <path d="m20 20-3.5-3.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        </svg>
        <input
          type="search"
          autoFocus
          placeholder={PLACEHOLDER[type]}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label={`Search ${TYPE_LABEL_PLURAL[type].toLowerCase()}`}
        />
        {searching && <Spinner label="Searching" />}
      </div>

      <Alert>{searchError}</Alert>

      {results.length > 0 && (
        <ul className="grid grid-search">
          {results.map((r) => (
            <li key={`${r.source}:${r.external_id}`}>
              <button
                className="card card-pick"
                onClick={() =>
                  setPicked({
                    media_type: r.media_type,
                    book_format: r.media_type === "book" ? (r.book_format ?? bookFormat) : null,
                    title: r.title,
                    year: r.year,
                    creator: r.creator,
                    overview: r.overview,
                    poster_url: r.poster_url,
                    source: r.source,
                    external_id: r.external_id,
                  })
                }
              >
                <div className="card-poster">
                  <Poster src={r.poster_url} title={r.title} type={r.media_type} />
                  <span className="card-add" aria-hidden>
                    + Request
                  </span>
                </div>
                <div className="card-body">
                  <div className="card-title" title={r.title}>
                    {r.title}
                  </div>
                  <div className="card-sub muted">{[r.year, r.creator].filter(Boolean).join(" · ") || " "}</div>
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}

      {!searching && debounced.length >= 2 && results.length === 0 && !searchError && (
        <p className="muted center">No matches for “{debounced}”.</p>
      )}

      <div className="manual-cta">
        <span className="muted">Can't find it, or the lookup is down?</span>
        <button className="link-btn" onClick={() => setManual(true)}>
          Enter it manually
        </button>
      </div>

      {picked && (
        <ConfirmRequest
          draft={picked}
          onClose={() => setPicked(null)}
          onDone={() => navigate("/", { state: { flash: `Requested “${picked.title}”` } })}
        />
      )}
      {manual && (
        <ManualRequest
          type={type}
          bookFormat={bookFormat}
          initialTitle={query.trim()}
          onClose={() => setManual(false)}
          onDone={(title) => navigate("/", { state: { flash: `Requested “${title}”` } })}
        />
      )}
    </div>
  );
}

function duplicateMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  return "Couldn't send the request";
}

function ConfirmRequest({ draft, onClose, onDone }: { draft: NewRequest; onClose: () => void; onDone: () => void }) {
  const [notes, setNotes] = useState("");
  const [bookFormat, setBookFormat] = useState<BookFormat | null>(draft.book_format ?? null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.createRequest({ ...draft, book_format: bookFormat, notes: notes.trim() || null });
      onDone();
    } catch (err) {
      setError(duplicateMessage(err));
      setBusy(false);
    }
  }

  return (
    <Modal title={`Request ${draft.title}`} onClose={onClose} wide>
      <form className="detail" onSubmit={submit}>
        <div className="detail-poster">
          <Poster src={draft.poster_url ?? null} title={draft.title} type={draft.media_type} />
        </div>
        <div className="detail-body">
          <div className="detail-kicker">
            <TypeIcon type={draft.media_type} /> {TYPE_LABEL[draft.media_type]}
            {draft.year && <span>· {draft.year}</span>}
          </div>
          <h2 className="detail-title">{draft.title}</h2>
          {draft.creator && (
            <p className="muted">
              {CREATOR_LABEL[draft.media_type]}: {draft.creator}
            </p>
          )}
          {draft.overview && <p className="overview clamp">{draft.overview}</p>}
          {draft.media_type === "book" && (
            <div className="field">
              <span>Format</span>
              <FormatPicker value={bookFormat} onChange={setBookFormat} />
            </div>
          )}
          <label className="field">
            <span>Notes for the admin (optional)</span>
            <textarea
              rows={3}
              maxLength={2000}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder={NOTES_PLACEHOLDER[draft.media_type]}
            />
          </label>
          <Alert>{error}</Alert>
          <div className="detail-actions">
            <button className="btn btn-primary" disabled={busy || (draft.media_type === "book" && !bookFormat)}>
              {busy ? "Sending…" : "Send request"}
            </button>
            <button type="button" className="btn btn-ghost" onClick={onClose}>
              Back
            </button>
          </div>
        </div>
      </form>
    </Modal>
  );
}

function ManualRequest({
  type: initialType,
  bookFormat: initialFormat,
  initialTitle,
  onClose,
  onDone,
}: {
  type: MediaType;
  bookFormat: BookFormat;
  initialTitle: string;
  onClose: () => void;
  onDone: (title: string) => void;
}) {
  const [type, setType] = useState<MediaType>(initialType);
  const [bookFormat, setBookFormat] = useState<BookFormat>(initialFormat);
  const [title, setTitle] = useState(initialTitle);
  const [year, setYear] = useState("");
  const [creator, setCreator] = useState("");
  const [posterUrl, setPosterUrl] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.createRequest({
        media_type: type,
        book_format: type === "book" ? bookFormat : null,
        title: title.trim(),
        year: year ? Number(year) : null,
        creator: creator.trim() || null,
        poster_url: posterUrl.trim() || null,
        notes: notes.trim() || null,
      });
      onDone(title.trim());
    } catch (err) {
      setError(duplicateMessage(err));
      setBusy(false);
    }
  }

  return (
    <Modal title="Manual request" onClose={onClose} wide>
      <form className="detail" onSubmit={submit}>
        <div className="detail-poster">
          <Poster src={posterUrl.trim() || null} title={title || "Untitled"} type={type} />
        </div>
        <div className="detail-body">
          <h2 className="detail-title">Enter details</h2>
          <div className="segmented" role="radiogroup" aria-label="Type">
            {MEDIA_TYPES.map((t) => (
              <button
                key={t}
                type="button"
                role="radio"
                aria-checked={type === t}
                className={`seg ${type === t ? "active" : ""}`}
                onClick={() => setType(t)}
              >
                {TYPE_LABEL[t]}
              </button>
            ))}
          </div>
          {type === "book" && <FormatPicker value={bookFormat} onChange={setBookFormat} />}
          <label className="field">
            <span>Title</span>
            <input value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={300} />
          </label>
          <div className="field-row">
            <label className="field">
              <span>Year</span>
              <input
                type="number"
                min={1000}
                max={2100}
                value={year}
                onChange={(e) => setYear(e.target.value)}
              />
            </label>
            <label className="field">
              <span>{CREATOR_LABEL[type]}</span>
              <input value={creator} onChange={(e) => setCreator(e.target.value)} maxLength={300} />
            </label>
          </div>
          <label className="field">
            <span>Image URL (optional)</span>
            <input
              type="url"
              value={posterUrl}
              onChange={(e) => setPosterUrl(e.target.value)}
              placeholder="https://… link to a cover or poster"
            />
          </label>
          <label className="field">
            <span>Notes (optional)</span>
            <textarea rows={2} maxLength={2000} value={notes} onChange={(e) => setNotes(e.target.value)} />
          </label>
          <Alert>{error}</Alert>
          <div className="detail-actions">
            <button className="btn btn-primary" disabled={busy || !title.trim()}>
              {busy ? "Sending…" : "Send request"}
            </button>
            <button type="button" className="btn btn-ghost" onClick={onClose}>
              Cancel
            </button>
          </div>
        </div>
      </form>
    </Modal>
  );
}
