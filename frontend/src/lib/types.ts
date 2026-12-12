export type MediaType = "book" | "movie" | "show";
export type BookFormat = "ebook" | "audiobook";
export type RequestStatus = "pending" | "in_progress" | "fulfilled" | "rejected";
export type SortKey = "newest" | "oldest" | "updated" | "title" | "year";

export interface User {
  id: number;
  username: string;
  is_admin: boolean;
  is_active: boolean;
  created_at: string;
}

export interface UserWithStats extends User {
  request_count: number;
}

export interface MediaRequest {
  id: number;
  media_type: MediaType;
  /** Set for books; null for movies, shows and books requested before formats existed. */
  book_format: BookFormat | null;
  title: string;
  year: number | null;
  creator: string | null;
  overview: string | null;
  poster_url: string | null;
  source: string | null;
  external_id: string | null;
  notes: string | null;
  status: RequestStatus;
  admin_note: string | null;
  created_at: string;
  updated_at: string;
  user_id: number;
  requested_by: string;
}

export interface RequestPage {
  items: MediaRequest[];
  total: number;
  page: number;
  page_size: number;
}

export interface RequestStats {
  total: number;
  by_status: Record<RequestStatus, number>;
  by_type: Record<MediaType, number>;
}

export interface MetadataResult {
  media_type: MediaType;
  book_format: BookFormat | null;
  source: string;
  external_id: string;
  title: string;
  year: number | null;
  creator: string | null;
  overview: string | null;
  poster_url: string | null;
}

export interface NewRequest {
  media_type: MediaType;
  book_format?: BookFormat | null;
  title: string;
  year?: number | null;
  creator?: string | null;
  overview?: string | null;
  poster_url?: string | null;
  source?: string | null;
  external_id?: string | null;
  notes?: string | null;
}

export interface RequestFilters {
  types: MediaType[];
  statuses: RequestStatus[];
  q: string;
  sort: SortKey;
  userId: number | null;
}
