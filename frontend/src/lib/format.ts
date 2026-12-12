import type { BookFormat, MediaType, RequestFilters, RequestStatus, SortKey } from "./types";

export const MEDIA_TYPES: MediaType[] = ["book", "movie", "show"];
export const STATUSES: RequestStatus[] = ["pending", "in_progress", "fulfilled", "rejected"];
export const SORT_KEYS: SortKey[] = ["newest", "oldest", "updated", "title", "year"];

export const TYPE_LABEL: Record<MediaType, string> = { book: "Book", movie: "Movie", show: "Show" };
export const TYPE_LABEL_PLURAL: Record<MediaType, string> = {
  book: "Books",
  movie: "Movies",
  show: "Shows",
};
export const BOOK_FORMATS: BookFormat[] = ["ebook", "audiobook"];
export const FORMAT_LABEL: Record<BookFormat, string> = { ebook: "Ebook", audiobook: "Audiobook" };

/** "Ebook" or "Audiobook" for books with a format, otherwise the plain type label. */
export function typeLabel(r: { media_type: MediaType; book_format?: BookFormat | null }): string {
  return r.media_type === "book" && r.book_format ? FORMAT_LABEL[r.book_format] : TYPE_LABEL[r.media_type];
}

export const CREATOR_LABEL: Record<MediaType, string> = {
  book: "Author",
  movie: "Director",
  show: "Network",
};
export const STATUS_LABEL: Record<RequestStatus, string> = {
  pending: "Pending",
  in_progress: "In progress",
  fulfilled: "Fulfilled",
  rejected: "Declined",
};
export const SORT_LABEL: Record<SortKey, string> = {
  newest: "Newest first",
  oldest: "Oldest first",
  updated: "Recently updated",
  title: "Title A–Z",
  year: "Release year",
};

export const DEFAULT_FILTERS: RequestFilters = {
  types: [],
  statuses: [],
  q: "",
  sort: "newest",
  userId: null,
};

const isType = (v: string): v is MediaType => (MEDIA_TYPES as string[]).includes(v);
const isStatus = (v: string): v is RequestStatus => (STATUSES as string[]).includes(v);
const isSort = (v: string): v is SortKey => (SORT_KEYS as string[]).includes(v);

/** Parse filters from the page URL so filtered views can be bookmarked and shared. */
export function filtersFromParams(params: URLSearchParams): RequestFilters {
  const userRaw = params.get("user");
  const userId = userRaw && /^\d+$/.test(userRaw) ? Number(userRaw) : null;
  const sort = params.get("sort") ?? "";
  return {
    types: params.getAll("type").filter(isType),
    statuses: params.getAll("status").filter(isStatus),
    q: params.get("q") ?? "",
    sort: isSort(sort) ? sort : "newest",
    userId,
  };
}

/** Serialize filters for the page URL (omits defaults to keep URLs tidy). */
export function filtersToParams(f: RequestFilters): URLSearchParams {
  const p = new URLSearchParams();
  f.types.forEach((t) => p.append("type", t));
  f.statuses.forEach((s) => p.append("status", s));
  if (f.q.trim()) p.set("q", f.q.trim());
  if (f.sort !== "newest") p.set("sort", f.sort);
  if (f.userId !== null) p.set("user", String(f.userId));
  return p;
}

/** Build the API query string for GET /api/requests. */
export function filtersToApiQuery(f: RequestFilters, page: number, pageSize: number): string {
  const p = new URLSearchParams();
  f.types.forEach((t) => p.append("media_type", t));
  f.statuses.forEach((s) => p.append("status", s));
  if (f.q.trim()) p.set("q", f.q.trim());
  p.set("sort", f.sort);
  if (f.userId !== null) p.set("user_id", String(f.userId));
  p.set("page", String(page));
  p.set("page_size", String(pageSize));
  return p.toString();
}

export function toggle<T>(list: T[], value: T): T[] {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
}

const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ["year", 31_536_000],
  ["month", 2_592_000],
  ["week", 604_800],
  ["day", 86_400],
  ["hour", 3_600],
  ["minute", 60],
];

export function timeAgo(iso: string, now: number = Date.now()): string {
  const seconds = Math.round((new Date(iso).getTime() - now) / 1000);
  for (const [unit, size] of UNITS) {
    if (Math.abs(seconds) >= size) return rtf.format(Math.round(seconds / size), unit);
  }
  return "just now";
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}
