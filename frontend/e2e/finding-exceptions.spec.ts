import { expect, test, type Browser, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { startOidcFixture } from "./oidcFixture";

async function login(browser: Browser, origin: string, account: string) {
  const context = await browser.newContext({ ignoreHTTPSErrors: true });
  await context.addCookies([
    { name: "oidc_test_account", value: account, url: origin },
  ]);
  await context.addInitScript(() => localStorage.setItem("aag-lang", "en"));
  const page = await context.newPage();
  await page.goto(origin + "/jobs");
  await page.getByRole("link", { name: /SSO/ }).click();
  await expect(
    page.getByRole("button", { name: "Account menu: " + account }),
  ).toBeVisible();
  return page;
}
async function capture(page: Page, name: string) {
  if (process.env.AAG_CAPTURE_EVIDENCE !== "1") return;
  const dir = resolve(
    import.meta.dirname,
    "../../docs/engineering/screenshots/finding-exceptions",
  );
  mkdirSync(dir, { recursive: true });
  await page.evaluate(async () => {
    await document.fonts.ready;
    (document.activeElement as HTMLElement)?.blur();
    window.scrollTo(0, 0);
  });
  await page.screenshot({
    path: resolve(dir, name + ".png"),
    fullPage: true,
    animations: "disabled",
  });
}
test("finding request follows original evidence, admin decision and applied scan in both directions", async ({
  browser,
}) => {
  test.setTimeout(90000);
  const fixture = await startOidcFixture({ reviewWorkflow: true });
  try {
    const owner = await login(browser, fixture.origin, "bob"),
      admin = await login(browser, fixture.origin, "alice");
    const zip = execFileSync("python3", [
      "-c",
      "import io,sys,zipfile;b=io.BytesIO();z=zipfile.ZipFile(b,'w');z.writestr('settings.js','process.env.EXAMPLE');z.close();sys.stdout.buffer.write(b.getvalue())",
    ]);
    const submit = async () => {
      const res = await owner.request.post(
        fixture.origin + "/api/scans/upload",
        {
          headers: { Origin: fixture.origin, "X-AAG-Account": "a1-bob" },
          multipart: {
            file: {
              name: "example-settings.zip",
              mimeType: "application/zip",
              buffer: zip,
            },
          },
        },
      );
      expect(res.status()).toBe(202);
      const { id } = await res.json();
      await expect
        .poll(
          async () =>
            (
              await (
                await owner.request.get(fixture.origin + "/api/scans/" + id)
              ).json()
            ).status,
        )
        .toBe("COMPLETED");
      return id as string;
    };
    const original = await submit();
    await owner.goto(fixture.origin + "/jobs/" + original + "?tab=findings");
    await owner.getByRole("button", { name: "Request an exception" }).click();
    await owner
      .getByLabel("Request reason", { exact: true })
      .fill("Synthetic environment setting is required");
    const invalidExpiry = new Date(Date.now() + 100 * 86400000)
      .toISOString()
      .slice(0, 16);
    await owner.getByLabel("Requested expiry").fill(invalidExpiry);
    await owner
      .getByRole("button", { name: "Submit exception request" })
      .click();
    await expect(owner.getByRole("alert")).toContainText("90 days");
    await expect(
      owner.getByLabel("Request reason", { exact: true }),
    ).toHaveValue("Synthetic environment setting is required");
    await expect(owner.getByLabel("Requested expiry")).toHaveValue(
      invalidExpiry,
    );
    await owner
      .getByLabel("Requested expiry")
      .fill(new Date(Date.now() + 48 * 3600000).toISOString().slice(0, 16));
    await capture(owner, "request");
    await owner
      .getByRole("button", { name: "Submit exception request" })
      .click();
    await expect(
      owner.getByRole("region", { name: "Finding exception" }),
    ).toContainText("pending");
    await admin.goto(fixture.origin + "/admin?tab=allowlist");
    const queue = admin.getByRole("region", { name: "Exception requests" });
    await expect(queue).toContainText(
      "Synthetic environment setting is required",
    );
    const sourceLink = queue.getByRole("link", { name: "Origin finding" });
    await expect(sourceLink).toHaveAttribute(
      "href",
      new RegExp(original + ".*finding="),
    );
    await queue
      .getByLabel("Decision reason")
      .fill("Synthetic source and finding verified");
    await capture(admin, "decision");
    await queue.getByRole("button", { name: "Approve request" }).click();
    await expect(queue).toContainText("approved");
    const next = await submit();
    const evidence = await (
      await owner.request.get(fixture.origin + "/api/scans/" + next)
    ).json();
    expect(evidence.effective_verdict).toBe("ALLOW");
    await owner.goto(fixture.origin + "/jobs/" + next + "?tab=findings");
    await expect(
      owner.getByRole("link", { name: "Origin finding" }),
    ).toHaveAttribute("href", new RegExp(original + ".*finding="));
    const traced = owner.waitForRequest(
      (req) =>
        req.url().includes("/exception-requests?") &&
        new URL(req.url()).searchParams.has("request_id"),
    );
    await owner.getByRole("link", { name: "Origin finding" }).click();
    const params = new URL((await traced).url()).searchParams;
    expect(params.get("fingerprint")).toBe(
      evidence.result.findings[0].fingerprint,
    );
    expect(params.get("occurrence")).toBe("0");
    await expect(
      owner.getByRole("link", { name: new RegExp("Applied scan") }),
    ).toHaveAttribute("href", new RegExp(next));
    await owner.setViewportSize({ width: 390, height: 844 });
    await capture(owner, "trace-mobile");
  } finally {
    await Promise.all(browser.contexts().map((c) => c.close()));
    await fixture.stop();
  }
});
