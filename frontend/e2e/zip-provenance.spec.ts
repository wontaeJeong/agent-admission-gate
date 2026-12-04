import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { createHash, generateKeyPairSync, randomUUID, sign } from "node:crypto";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { startOidcFixture } from "./oidcFixture";

test("ZIP metadata distinguishes verified CI, user declarations and ordinary uploads of identical bytes", async ({
  browser,
}) => {
  test.setTimeout(65000);
  const { publicKey, privateKey } = generateKeyPairSync("ed25519");
  const apiToken = randomUUID();
  const fixture = await startOidcFixture({
    keyReplacement: true,
    ciZip: {
      publicKey: publicKey.export({ format: "pem", type: "spki" }).toString(),
      apiToken,
    },
  });
  const context = await browser.newContext({ ignoreHTTPSErrors: true });
  try {
    await context.addCookies([
      { name: "oidc_test_account", value: "bob", url: fixture.origin },
    ]);
    await context.addInitScript(() => localStorage.setItem("aag-lang", "en"));
    const page = await context.newPage();
    await page.goto(fixture.origin + "/jobs");
    await page.getByRole("link", { name: /SSO/ }).click();
    await expect(
      page.getByRole("button", { name: "Account menu: bob" }),
    ).toBeVisible();
    const buffer = execFileSync("python3", [
      "-c",
      "import io,sys,zipfile;b=io.BytesIO();z=zipfile.ZipFile(b,'w');z.writestr('README.txt','Sample release');z.close();sys.stdout.buffer.write(b.getvalue())",
    ]);
    const file = { name: "agent.zip", mimeType: "application/zip", buffer };
    const digest = createHash("sha256").update(buffer).digest("hex");
    const repository = "https://gitlab.example.test/demo/agent",
      commit = "ab".repeat(20);
    const now = Math.floor(Date.now() / 1000);
    const encode = (x: unknown) =>
      Buffer.from(JSON.stringify(x)).toString("base64url");
    const input =
      encode({ alg: "EdDSA", kid: "fixture-ci", typ: "JWT" }) +
      "." +
      encode({
        aud: "aag:ci-zip:v1",
        provider: "gitlab",
        repository,
        commit_sha: commit,
        artifact_sha256: digest,
        iat: now,
        exp: now + 180,
      });
    const token =
      input +
      "." +
      sign(null, Buffer.from(input), privateKey).toString("base64url");
    for (const kind of ["verified", "declared", "unverified"] as const) {
      const multipart: Record<string, string | typeof file> = { file };
      if (kind !== "unverified")
        Object.assign(multipart, {
          origin_repository: repository,
          origin_commit: commit,
        });
      if (kind === "verified") multipart.ci_attestation = token;
      const res = await page.request.post(
        fixture.origin + "/api/scans/upload",
        {
          headers:
            kind === "verified"
              ? { Authorization: "Bearer " + apiToken }
              : { Origin: fixture.origin, "X-AAG-Account": "a1-bob" },
          multipart,
        },
      );
      expect(res.status()).toBe(202);
      const { id } = await res.json();
      await expect
        .poll(
          async () =>
            (
              await (
                await page.request.get(fixture.origin + "/api/scans/" + id)
              ).json()
            ).status,
        )
        .toBe("COMPLETED");
      await page.goto(fixture.origin + "/jobs/" + id);
      await page.getByRole("tab", { name: "Metadata" }).click();
      const label = {
        verified: "Verified by trusted CI",
        declared: "Declared by submitter",
        unverified: "Unverified origin",
      }[kind];
      await expect(page.getByText(label, { exact: true })).toBeVisible();
      await expect(page.getByText(digest, { exact: true })).toBeVisible();
      if (kind !== "unverified")
        await expect(page.getByText(repository, { exact: true })).toBeVisible();
      if (kind === "verified")
        await expect(page.getByText("GitLab", { exact: true })).toBeVisible();
      if (process.env.AAG_CAPTURE_EVIDENCE === "1" && kind !== "unverified") {
        if (kind === "declared")
          await page.setViewportSize({ width: 390, height: 844 });
        await page.evaluate(async () => {
          await document.fonts.ready;
          (document.activeElement as HTMLElement)?.blur();
        });
        const dir = resolve(
          import.meta.dirname,
          "../../docs/engineering/screenshots/ci-zip",
        );
        mkdirSync(dir, { recursive: true });
        await page.screenshot({
          path: resolve(dir, kind + ".png"),
          fullPage: true,
          animations: "disabled",
        });
      }
    }
  } finally {
    await context.close();
    await fixture.stop();
  }
});
