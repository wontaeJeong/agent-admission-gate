import { describe, expect, it } from "vitest";
import { scanHistoryReturn } from "./scanHistoryReturn";

const state = {
  accountId: "alice",
  sourceId: "anchor",
  currentId: "current",
  baselineId: "baseline",
  filters: "ref=release%2Fv2&profile=full&page=3&page_size=25",
};

describe("comparison history return", () => {
  it("binds the source history to the signed-in account and the exact compared pair", () => {
    expect(scanHistoryReturn(state, "alice", "current", "baseline")).toBe(
      "/jobs/anchor?tab=history&ref=release%2Fv2&profile=full&page=3&page_size=25",
    );
    expect(scanHistoryReturn(state, "bob", "current", "baseline")).toBeNull();
    expect(scanHistoryReturn(state, "alice", "baseline", "current")).toBeNull();
  });

  it("preserves a maximum-length Korean ref within the navigation URL limit", () => {
    const ref = "가".repeat(200);
    const filters = new URLSearchParams({ ref, page: "1" }).toString();
    expect(
      scanHistoryReturn({ ...state, filters }, "alice", "current", "baseline"),
    ).toBe("/jobs/anchor?tab=history&" + filters);
  });

  it("rejects path injection, unknown and duplicate query parameters", () => {
    for (const value of [
      { ...state, sourceId: "../outside" },
      { ...state, filters: "tab=history&redirect=https://example.test" },
      { ...state, filters: "page=2&page=3" },
      { ...state, filters: "ref=next%0aline" },
      { ...state, filters: "page_size=101" },
    ]) {
      expect(
        scanHistoryReturn(value, "alice", "current", "baseline"),
      ).toBeNull();
    }
  });
});
