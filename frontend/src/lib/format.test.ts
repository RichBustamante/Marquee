import { describe, expect, it } from "vitest";
import { errorMessage } from "./api";
import { DEFAULT_FILTERS, filtersFromParams, filtersToApiQuery, filtersToParams, timeAgo, toggle } from "./format";

describe("filters <-> URL", () => {
  it("round-trips through URL params", () => {
    const f = { types: ["book", "show"] as const, statuses: ["fulfilled"] as const, q: "dune", sort: "title", userId: 3 };
    const params = filtersToParams({ ...f, types: [...f.types], statuses: [...f.statuses], sort: "title" });
    expect(params.toString()).toBe("type=book&type=show&status=fulfilled&q=dune&sort=title&user=3");
    expect(filtersFromParams(params)).toEqual({ ...f, types: ["book", "show"], statuses: ["fulfilled"] });
  });

  it("omits defaults and ignores junk", () => {
    expect(filtersToParams(DEFAULT_FILTERS).toString()).toBe("");
    const parsed = filtersFromParams(new URLSearchParams("type=podcast&status=lost&sort=random&user=abc"));
    expect(parsed).toEqual(DEFAULT_FILTERS);
  });

  it("builds the API query with backend parameter names", () => {
    const q = filtersToApiQuery({ ...DEFAULT_FILTERS, types: ["movie"], statuses: ["pending"], q: "  x " }, 2, 24);
    expect(q).toBe("media_type=movie&status=pending&q=x&sort=newest&page=2&page_size=24");
  });
});

describe("helpers", () => {
  it("toggles list membership", () => {
    expect(toggle([1, 2], 2)).toEqual([1]);
    expect(toggle([1], 2)).toEqual([1, 2]);
  });

  it("formats relative time", () => {
    const now = Date.parse("2026-01-10T12:00:00Z");
    expect(timeAgo("2026-01-10T11:59:50Z", now)).toBe("just now");
    expect(timeAgo("2026-01-10T09:00:00Z", now)).toMatch(/3 hours ago/);
    expect(timeAgo("2026-01-09T12:00:00Z", now)).toMatch(/yesterday|1 day ago/);
  });

  it("extracts FastAPI error messages", () => {
    expect(errorMessage({ detail: "Nope" }, "x")).toBe("Nope");
    expect(errorMessage({ detail: { message: "Already requested" } }, "x")).toBe("Already requested");
    expect(
      errorMessage({ detail: [{ loc: ["body", "new_password"], msg: "Value error, Password too short" }] }, "x"),
    ).toBe("new password: Password too short");
    expect(errorMessage(null, "fallback")).toBe("fallback");
  });
});
