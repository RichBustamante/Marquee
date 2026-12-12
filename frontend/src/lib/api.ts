import type {
  BookFormat,
  MediaRequest,
  MediaType,
  MetadataResult,
  NewRequest,
  RequestFilters,
  RequestPage,
  RequestStats,
  RequestStatus,
  User,
  UserWithStats,
} from "./types";
import { filtersToApiQuery } from "./format";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public detail?: unknown,
  ) {
    super(message);
  }
}

/** Turn FastAPI error bodies (string, object or validation list) into a readable message. */
export function errorMessage(body: unknown, fallback: string): string {
  if (!body || typeof body !== "object") return fallback;
  const detail = (body as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => {
        const msg = String((d as { msg?: string }).msg ?? "Invalid value").replace(/^Value error, /, "");
        const loc = (d as { loc?: unknown[] }).loc;
        const field = Array.isArray(loc) ? loc[loc.length - 1] : undefined;
        return typeof field === "string" && field !== "body" ? `${field.replace(/_/g, " ")}: ${msg}` : msg;
      })
      .join("; ");
  }
  if (detail && typeof detail === "object" && "message" in detail) {
    return String((detail as { message: unknown }).message);
  }
  return fallback;
}

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(fn: (() => void) | null) {
  onUnauthorized = fn;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body !== undefined) headers.set("Content-Type", "application/json");
  headers.set("Accept", "application/json");

  let res: Response;
  try {
    res = await fetch(path, { ...init, headers, credentials: "same-origin" });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection.");
  }

  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/api/auth/")) onUnauthorized?.();
    const detail = (body as { detail?: unknown } | null)?.detail;
    throw new ApiError(res.status, errorMessage(body, `Request failed (${res.status})`), detail);
  }
  return body as T;
}

const json = (data: unknown) => JSON.stringify(data);

export const api = {
  login: (username: string, password: string) =>
    request<{ user: User }>("/api/auth/login", { method: "POST", body: json({ username, password }) }),
  logout: () => request<void>("/api/auth/logout", { method: "POST" }),
  me: () => request<User>("/api/auth/me"),
  changePassword: (current_password: string, new_password: string) =>
    request<User>("/api/auth/change-password", {
      method: "POST",
      body: json({ current_password, new_password }),
    }),

  listUsers: () => request<UserWithStats[]>("/api/users"),
  createUser: (username: string, password: string, is_admin: boolean) =>
    request<User>("/api/users", { method: "POST", body: json({ username, password, is_admin }) }),
  updateUser: (id: number, patch: { is_admin?: boolean; is_active?: boolean; password?: string }) =>
    request<User>(`/api/users/${id}`, { method: "PATCH", body: json(patch) }),
  deleteUser: (id: number) => request<void>(`/api/users/${id}`, { method: "DELETE" }),

  listRequests: (filters: RequestFilters, page: number, pageSize = 24) =>
    request<RequestPage>(`/api/requests?${filtersToApiQuery(filters, page, pageSize)}`),
  stats: (userId: number | null) =>
    request<RequestStats>(`/api/requests/stats${userId !== null ? `?user_id=${userId}` : ""}`),
  createRequest: (body: NewRequest) =>
    request<MediaRequest>("/api/requests", { method: "POST", body: json(body) }),
  updateRequest: (
    id: number,
    patch: Partial<{
      status: RequestStatus;
      admin_note: string | null;
      notes: string | null;
      title: string;
      year: number | null;
      creator: string | null;
      poster_url: string | null;
      book_format: BookFormat;
    }>,
  ) => request<MediaRequest>(`/api/requests/${id}`, { method: "PATCH", body: json(patch) }),
  deleteRequest: (id: number) => request<void>(`/api/requests/${id}`, { method: "DELETE" }),

  search: (type: MediaType, q: string, format: BookFormat | null, signal?: AbortSignal) => {
    const params = new URLSearchParams({ type, q, limit: "18" });
    if (type === "book" && format) params.set("format", format);
    return request<MetadataResult[]>(`/api/search?${params.toString()}`, { signal });
  },
};
