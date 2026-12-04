import { describe, expect, it } from "vitest";
import { zipOriginRows } from "./zipOrigin";

const en = (_ko: string, english: string) => english;
const attested = {
  status: "verified",
  repository: "https://gitlab.example.test/group/repository",
  commit_sha: "b".repeat(40),
  artifact_sha256: "a".repeat(64),
  attestation_sha256: "c".repeat(64),
  provider: "gitlab",
  key_id: "release",
};

describe("ZIP provenance in scan metadata", () => {
  it("shows trusted origin only with the provider and receipt evidence", () => {
    expect(zipOriginRows(attested, en)["ZIP origin"]).toBe(
      "Verified by trusted CI",
    );
    expect(
      zipOriginRows({ ...attested, provider: "ghes" }, en)["CI provider"],
    ).toBe("GitHub Enterprise Server");
    expect(
      zipOriginRows({ ...attested, attestation_sha256: undefined }, en)[
        "ZIP origin"
      ],
    ).toBe("Origin record incomplete");
  });
  it("distinguishes user declarations, ordinary uploads and old records", () => {
    expect(
      zipOriginRows({ ...attested, status: "declared" }, en)["ZIP origin"],
    ).toBe("Declared by submitter");
    expect(
      zipOriginRows(
        { status: "unverified", artifact_sha256: attested.artifact_sha256 },
        en,
      )["ZIP origin"],
    ).toBe("Unverified origin");
    expect(zipOriginRows(null, en)["ZIP origin"]).toBe("No origin record");
  });
});
