import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "./App";
import { AuthProvider } from "./lib/auth";
import type { MediaRequest, User } from "./lib/types";

const admin: User = { id: 1, username: "admin", is_admin: true, is_active: true, created_at: "2026-01-01T00:00:00Z" };
const alice: User = { ...admin, id: 2, username: "alice", is_admin: false };

const dune: MediaRequest = {
  id: 10,
  media_type: "book",
  book_format: "ebook",
  title: "Dune",
  year: 1965,
  creator: "Frank Herbert",
  overview: null,
  poster_url: "https://assets.hardcover.app/dune.jpg",
  source: "chaptarr",
  external_id: "hc:312460",
  notes: "EPUB please",
  status: "pending",
  admin_note: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
  user_id: 2,
  requested_by: "alice",
};

const stats = {
  total: 1,
  by_status: { pending: 1, in_progress: 0, fulfilled: 0, rejected: 0 },
  by_type: { book: 1, movie: 0, show: 0 },
};

type Handler = (url: URL, init: RequestInit) => unknown;

function mockFetch(routes: Record<string, Handler>) {
  const calls: { url: URL; init: RequestInit }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string, init: RequestInit = {}) => {
      const url = new URL(input, "http://localhost");
      calls.push({ url, init });
      const key = `${init.method ?? "GET"} ${url.pathname}`;
      const handler = routes[key];
      if (!handler) return new Response(JSON.stringify({ detail: "Not authenticated" }), { status: 401 });
      const body = handler(url, init);
      if (body instanceof Response) return body;
      return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
    }),
  );
  return calls;
}

function renderAt(path: string) {
  return render(
    <AuthProvider>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </AuthProvider>,
  );
}

beforeEach(() => {
  document.title = "";
});
afterEach(() => {
  vi.unstubAllGlobals();
});

describe("App", () => {
  it("redirects anonymous users to the login page and signs in", async () => {
    let loggedIn = false;
    mockFetch({
      "GET /api/auth/me": () => (loggedIn ? alice : new Response("{}", { status: 401 })),
      "POST /api/auth/login": () => {
        loggedIn = true;
        return { user: alice, access_token: "t" };
      },
      "GET /api/requests": () => ({ items: [dune], total: 1, page: 1, page_size: 24 }),
      "GET /api/requests/stats": () => stats,
    });

    renderAt("/");
    expect(await screen.findByRole("button", { name: "Sign in" })).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Username"), "alice");
    await userEvent.type(screen.getByLabelText("Password"), "alice-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "My requests" })).toBeInTheDocument();
    expect(await screen.findByText("Dune")).toBeInTheDocument();
    expect(screen.getByAltText("Book cover for Dune")).toHaveAttribute("src", dune.poster_url);
    expect(screen.queryByRole("link", { name: "Users" })).not.toBeInTheDocument();
  });

  it("shows login errors", async () => {
    mockFetch({
      "POST /api/auth/login": () =>
        new Response(JSON.stringify({ detail: "Invalid username or password" }), { status: 401 }),
    });
    renderAt("/login");
    await userEvent.type(await screen.findByLabelText("Username"), "x");
    await userEvent.type(screen.getByLabelText("Password"), "y");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid username or password");
  });

  it("sends filter selections to the API", async () => {
    const calls = mockFetch({
      "GET /api/auth/me": () => alice,
      "GET /api/requests": () => ({ items: [dune], total: 1, page: 1, page_size: 24 }),
      "GET /api/requests/stats": () => stats,
    });
    renderAt("/");
    await screen.findByText("Dune");

    await userEvent.click(screen.getByRole("button", { name: /Books/ }));
    await waitFor(() =>
      expect(calls.some((c) => c.url.pathname === "/api/requests" && c.url.searchParams.get("media_type") === "book"))
        .toBe(true),
    );

    await userEvent.click(screen.getByRole("button", { name: /Fulfilled/ }));
    await waitFor(() =>
      expect(calls.some((c) => c.url.searchParams.get("status") === "fulfilled")).toBe(true),
    );

    await userEvent.type(screen.getByLabelText("Search requests"), "herbert");
    await waitFor(() => expect(calls.some((c) => c.url.searchParams.get("q") === "herbert")).toBe(true));
  });

  it("lets an admin change a request's status", async () => {
    const calls = mockFetch({
      "GET /api/auth/me": () => admin,
      "GET /api/users": () => [{ ...alice, request_count: 1 }],
      "GET /api/requests": () => ({ items: [dune], total: 1, page: 1, page_size: 24 }),
      "GET /api/requests/stats": () => stats,
      "PATCH /api/requests/10": (_u, init) => ({ ...dune, ...JSON.parse(String(init.body)) }),
    });
    renderAt("/");
    await userEvent.click(await screen.findByText("Dune"));

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("EPUB please");
    await userEvent.click(screen.getByRole("radio", { name: "In progress" }));
    await userEvent.type(screen.getByLabelText("Note to requester"), "On it");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      const patch = calls.find((c) => c.init.method === "PATCH");
      expect(JSON.parse(String(patch?.init.body))).toMatchObject({ status: "in_progress", admin_note: "On it" });
    });
    expect(await screen.findByText("Saved")).toBeInTheDocument();
  });

  it("requests a book in the chosen format", async () => {
    const result = { ...dune, book_format: null, overview: "Arrakis." };
    const calls = mockFetch({
      "GET /api/auth/me": () => alice,
      "GET /api/search": () => [result],
      "POST /api/requests": (_u, init) => ({ ...dune, ...JSON.parse(String(init.body)) }),
      "GET /api/requests": () => ({ items: [], total: 0, page: 1, page_size: 24 }),
      "GET /api/requests/stats": () => stats,
    });
    renderAt("/new");

    await userEvent.click(await screen.findByRole("tab", { name: /Books/ }));
    expect(screen.getByRole("radio", { name: "Ebook" })).toHaveAttribute("aria-checked", "true");
    await userEvent.click(screen.getByRole("radio", { name: "Audiobook" }));
    await userEvent.type(screen.getByRole("searchbox"), "dune");

    await waitFor(() =>
      expect(
        calls.some((c) => c.url.pathname === "/api/search" && c.url.searchParams.get("format") === "audiobook"),
      ).toBe(true),
    );
    await userEvent.click(await screen.findByRole("button", { name: /Dune/ }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("radio", { name: "Audiobook" })).toHaveAttribute("aria-checked", "true");
    // The format can still be changed before sending.
    await userEvent.click(within(dialog).getByRole("radio", { name: "Ebook" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Send request" }));

    await waitFor(() => {
      const post = calls.find((c) => c.init.method === "POST" && c.url.pathname === "/api/requests");
      expect(JSON.parse(String(post?.init.body))).toMatchObject({
        media_type: "book",
        book_format: "ebook",
        source: "chaptarr",
      });
    });
  });

  it("keeps non-admins out of the users page", async () => {
    mockFetch({
      "GET /api/auth/me": () => alice,
      "GET /api/requests": () => ({ items: [], total: 0, page: 1, page_size: 24 }),
      "GET /api/requests/stats": () => stats,
    });
    renderAt("/users");
    expect(await screen.findByRole("heading", { name: "My requests" })).toBeInTheDocument();
  });
});
