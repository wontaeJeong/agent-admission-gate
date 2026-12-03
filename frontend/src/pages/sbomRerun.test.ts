import { expect, it } from "vitest";
import type { Job } from "../api";
import { normalizeReturnTo } from "../returnPaths";
import { notificationLabel } from "../notifications";
import { rerunFields } from "./scanRerun";

it("prepares fresh Full evidence for an SBOM request on a historic Static scan", () => {
  const origin = { profile: "static", source_type: "upload" } as Job;
  expect(rerunFields(origin, true)).toMatchObject({
    profile: "full",
    force: true,
  });
  expect(rerunFields(origin)).toMatchObject({
    profile: "static",
    force: false,
  });
});

it("restores the owner rescan route after sign-in only for a valid Full rerun", () => {
  const path = "/new?from=old-1&mode=latest";
  expect(normalizeReturnTo(path + "&profile=full")).toBe(
    path + "&profile=full",
  );
  expect(normalizeReturnTo(path + "&profile=full&profile=full")).toBe(path);
  expect(normalizeReturnTo("/new?profile=full")).toBe("/new");
});

it("names the package rescan in the owner's inbox", () => {
  expect(notificationLabel("scan.rescan_requested", (_, en) => en)).toBe(
    "Package rescan requested",
  );
});
