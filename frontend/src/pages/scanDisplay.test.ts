import { expect, it } from "vitest";
import type { Job } from "../api";
import { displayJob } from "./scanDisplay";

it("keeps finding identity, risk and duplicate order when optional report fields are malformed", () => {
  const raw = {
    result: {
      engines: [
        { name: "skill", status: "failed", error: { detail: "private" } },
      ],
      findings: [
        { fingerprint: "one", severity: "high", title: "Risk", line: "7" },
        {
          fingerprint: "one",
          severity: "high",
          title: "Next",
          evidence: { text: "private" },
          line: 8,
        },
      ],
    },
  } as unknown as Job;
  const shown = displayJob(raw).result;
  expect(
    shown.findings?.map((f) => [f.fingerprint, f.severity, f.title, f.line]),
  ).toEqual([
    ["one", "high", "Risk", 7],
    ["one", "high", "Next", 8],
  ]);
  expect(shown.findings?.[1].evidence).toBeFalsy();
  expect(shown.engines?.[0].status).toBe("failed");
  expect(raw.result.findings?.[0].line).toBe("7");
});
