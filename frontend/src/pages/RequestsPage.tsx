import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { RequestDetail } from "../components/RequestDetail";
import { Alert, Poster, Spinner, StatusBadge, TypeIcon } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  MEDIA_TYPES,
  SORT_KEYS,
  SORT_LABEL,
  STATUSES,
  STATUS_LABEL,
  typeLabel,
  TYPE_LABEL_PLURAL,
  filtersFromParams,
  filtersToParams,
  timeAgo,
  toggle,
} from "../lib/format";
import { useDebounced, useDocumentTitle } from "../lib/hooks";
import type { MediaRequest, RequestFilters, RequestStats, UserWithStats } from "../lib/types";

const PAGE_SIZE = 24;

export function RequestsPage() {
  const { user } = useAuth();
  const isAdmin = !!user?.is_admin;
  useDocumentTitle(isAdmin ? "All requests" : "My requests");

  const [params, setParams] = useSearchParams();
  const flash = (useLocation().state as { flash?: string } | null)?.flash;
  const filters = filtersFromParams(params);
  const [searchText, setSearchText] = useState(filters.q);
  const debouncedSearch = useDebounced(searchText, 300);

  const [items, setItems] = useState<MediaRequest[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [stats, setStats] = useState<RequestStats | null>(null);
  const [users, setUsers] = useState<UserWithStats[]>([]);
  const [selected, setSelected] = useState<MediaRequest | null>(null);

  const update = useCallback(
    (patch: Partial<RequestFilters>) => {
      setParams(filtersToParams({ ...filtersFromParams(params), ...patch }), { replace: true });
    },
    [params, setParams],
  );

  // Push the debounced search box into the URL.
  useEffect(() => {
    if (debouncedSearch !== filters.q) update({ q: debouncedSearch });
  }, [debouncedSearch]);

  const key = params.toString();
  const requestSeq = useRef(0);

  const load = useCallback(
    async (pageToLoad: number) => {
      const seq = ++requestSeq.current;
      setLoading(true);
      setError("");
      try {
        const res = await api.listRequests(filtersFromParams(new URLSearchParams(key)), pageToLoad, PAGE_SIZE);
        if (seq !== requestSeq.current) return;
        setItems((prev) => (pageToLoad === 1 ? res.items : [...prev, ...res.items]));
        setTotal(res.total);
        setPage(pageToLoad);
      } catch (err) {
        if (seq === requestSeq.current) setError(err instanceof ApiError ? err.message : "Failed to load requests");
      } finally {
        if (seq === requestSeq.current) setLoading(false);
      }
    },
    [key],
  );

  const refreshStats = useCallback(() => {
    api
      .stats(filters.userId)
      .then(setStats)
      .catch(() => undefined);
  }, [filters.userId]);

  useEffect(() => {
    load(1);
  }, [load]);
  useEffect(refreshStats, [refreshStats]);
  useEffect(() => {
    if (isAdmin) api.listUsers().then(setUsers).catch(() => undefined);
  }, [isAdmin]);

  const hasFilters = filters.types.length > 0 || filters.statuses.length > 0 || !!filters.q || filters.userId !== null;

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>{isAdmin ? "All requests" : "My requests"}</h1>
          <p className="muted">
            {isAdmin
              ? "Review what people have asked for and keep them posted on progress."
              : "Everything you've asked for, and where it's at."}
          </p>
        </div>
        <Link to="/new" className="btn btn-primary">
          + New request
        </Link>
      </div>

      {stats && (
        <div className="stat-row" role="group" aria-label="Filter by status">
          {STATUSES.map((s) => (
            <button
              key={s}
              className={`stat stat-${s} ${filters.statuses.includes(s) ? "active" : ""}`}
              aria-pressed={filters.statuses.includes(s)}
              onClick={() => update({ statuses: toggle(filters.statuses, s) })}
            >
              <span className="stat-num">{stats.by_status[s]}</span>
              <span className="stat-label">{STATUS_LABEL[s]}</span>
            </button>
          ))}
        </div>
      )}

      <div className="toolbar">
        <div className="search">
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden>
            <circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" strokeWidth="2" />
            <path d="m20 20-3.5-3.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
          <input
            type="search"
            placeholder="Search titles, authors, notes…"
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            aria-label="Search requests"
          />
        </div>

        <div className="chips" role="group" aria-label="Filter by type">
          <button
            className={`chip ${filters.types.length === 0 ? "active" : ""}`}
            aria-pressed={filters.types.length === 0}
            onClick={() => update({ types: [] })}
          >
            All
          </button>
          {MEDIA_TYPES.map((t) => (
            <button
              key={t}
              className={`chip ${filters.types.includes(t) ? "active" : ""}`}
              aria-pressed={filters.types.includes(t)}
              onClick={() => update({ types: toggle(filters.types, t) })}
            >
              <TypeIcon type={t} size={14} /> {TYPE_LABEL_PLURAL[t]}
              {stats && <span className="chip-count">{stats.by_type[t]}</span>}
            </button>
          ))}
        </div>

        <div className="toolbar-right">
          {isAdmin && users.length > 0 && (
            <select
              aria-label="Filter by requester"
              value={filters.userId ?? ""}
              onChange={(e) => update({ userId: e.target.value ? Number(e.target.value) : null })}
            >
              <option value="">Everyone</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.username} ({u.request_count})
                </option>
              ))}
            </select>
          )}
          <select
            aria-label="Sort"
            value={filters.sort}
            onChange={(e) => update({ sort: e.target.value as RequestFilters["sort"] })}
          >
            {SORT_KEYS.map((s) => (
              <option key={s} value={s}>
                {SORT_LABEL[s]}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="result-line">
        <span className="muted">
          {loading && page === 1 ? "Loading…" : `${total} ${total === 1 ? "request" : "requests"}`}
        </span>
        {hasFilters && (
          <button
            className="link-btn"
            onClick={() => {
              setSearchText("");
              setParams(new URLSearchParams(), { replace: true });
            }}
          >
            Clear filters
          </button>
        )}
      </div>

      <Alert kind="success">{flash}</Alert>
      <Alert>{error}</Alert>

      {!loading && items.length === 0 && !error ? (
        <div className="empty">
          <div className="empty-icon" aria-hidden>
            🎟️
          </div>
          {hasFilters ? (
            <p>No requests match these filters.</p>
          ) : (
            <>
              <p>No requests yet.</p>
              <Link to="/new" className="btn btn-primary">
                Make the first one
              </Link>
            </>
          )}
        </div>
      ) : (
        <ul className="grid">
          {items.map((r) => (
            <li key={r.id}>
              <button className="card" onClick={() => setSelected(r)}>
                <div className="card-poster">
                  <Poster src={r.poster_url} title={r.title} type={r.media_type} />
                  <span className="card-type">
                    <TypeIcon type={r.media_type} size={13} /> {typeLabel(r)}
                  </span>
                </div>
                <div className="card-body">
                  <div className="card-title" title={r.title}>
                    {r.title}
                  </div>
                  <div className="card-sub muted">
                    {[r.year, r.creator].filter(Boolean).join(" · ") || " "}
                  </div>
                  <div className="card-foot">
                    <StatusBadge status={r.status} />
                  </div>
                  <div className="card-meta muted">
                    {isAdmin ? `${r.requested_by} · ` : ""}
                    {timeAgo(r.created_at)}
                  </div>
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}

      {items.length < total && (
        <div className="load-more">
          <button className="btn btn-ghost" disabled={loading} onClick={() => load(page + 1)}>
            {loading ? <Spinner /> : `Load more (${total - items.length} left)`}
          </button>
        </div>
      )}

      {selected && (
        <RequestDetail
          request={selected}
          onClose={() => setSelected(null)}
          onChanged={(updated) => {
            setSelected(updated);
            setItems((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
            refreshStats();
          }}
          onDeleted={(id) => {
            setSelected(null);
            setItems((prev) => prev.filter((r) => r.id !== id));
            setTotal((t) => t - 1);
            refreshStats();
          }}
        />
      )}
    </div>
  );
}
