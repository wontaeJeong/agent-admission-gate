import { expect, test, type Browser, type Page } from "@playwright/test";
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
    "../../docs/engineering/screenshots/sbom-impact",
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
test("historical packages connect an operator's impact search to the owner's Full rescan", async ({
  browser,
}) => {
  test.setTimeout(75000);
  const fixture = await startOidcFixture({
    reviewWorkflow: true,
    sbomImpact: true,
  });
  try {
    const admin = await login(browser, fixture.origin, "alice"),
      owner = await login(browser, fixture.origin, "bob");
    await admin.goto(fixture.origin + "/admin");
    await admin
      .getByRole("button", { name: "SBOM impact" })
      .click({ timeout: 5000 });
    await admin.getByLabel("Package URL").fill("pkg:pypi/sample");
    await admin.getByLabel("Version", { exact: true }).fill("1.4.2");
    await admin.getByRole("button", { name: "Search", exact: true }).click();
    const impacted = admin
      .getByRole("row")
      .filter({ hasText: "inventory-agent.zip" });
    await expect(impacted).toContainText("Affected");
    await expect(impacted).toContainText("bob");
    await expect(
      admin.getByRole("row").filter({ hasText: "legacy-import.zip" }),
    ).toContainText("Impact unknown");
    await expect(admin.getByText("different-ecosystem.zip")).toHaveCount(0);
    await impacted.getByRole("button", { name: "Request rescan" }).click();
    await capture(admin, "operator-confirmation");
    await admin.getByRole("button", { name: "Confirm request" }).click();
    await expect(
      admin.getByText("Rescan requested. The owner was notified."),
    ).toBeVisible();
    await owner.goto(fixture.origin + "/notifications");
    await owner.getByText("Package rescan requested", { exact: true }).click();
    await expect(
      owner.getByRole("heading", { name: "Package rescan requests" }),
    ).toBeVisible();
    await expect(
      owner.getByText("pkg:pypi/sample", { exact: false }).first(),
    ).toBeVisible();
    await owner.setViewportSize({ width: 390, height: 844 });
    await capture(owner, "owner-mobile");
    await owner.getByRole("link", { name: "Prepare Full rescan" }).click();
    await expect(owner.getByRole("radio", { name: /^Full/ })).toBeChecked();
    await expect(owner.locator('input[type="file"]')).toHaveValue("");
    const denied = await owner.request.get(
      fixture.origin + "/api/admin/sbom-impact",
      {
        params: { package: "pkg:pypi/sample", version: "1.4.2" },
      },
    );
    expect(denied.status()).toBe(403);
    await admin.context().close();
    await owner.context().close();
  } finally {
    await fixture.stop();
  }
});
