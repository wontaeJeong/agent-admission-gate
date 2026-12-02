import { expect, test, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { startOidcFixture } from "./oidcFixture";
test.use({ ignoreHTTPSErrors: true });
async function capture(page: Page, name: string) {
  if (process.env.AAG_CAPTURE_EVIDENCE !== "1") return;
  const directory = resolve(
    import.meta.dirname,
    "../../docs/engineering/screenshots/device-app-keys",
  );
  mkdirSync(directory, { recursive: true });
  await page.screenshot({
    path: resolve(directory, name + ".png"),
    fullPage: true,
    animations: "disabled",
  });
}
async function issue(page: Page, origin: string, client_id: string) {
  const headers = { Origin: origin, "X-AAG-Account": "a1-alice" };
  const grant = await page.request.post(origin + "/api/device/authorize", {
    data: { client_id },
  });
  expect(grant.status()).toBe(200);
  const { user_code, device_code } = await grant.json();
  const decision = await page.request.post(origin + "/api/device/decision", {
    headers,
    data: { user_code, approve: true },
  });
  expect(decision.status()).toBe(200);
  const token = await page.request.post(origin + "/api/device/token", {
    data: { client_id, device_code },
  });
  expect(token.status()).toBe(200);
  return (await token.json()).access_token as string;
}

test("registration owner previews exact active keys before bulk revocation", async ({
  page,
}) => {
  test.setTimeout(90000);
  const fixture = await startOidcFixture({ keyReplacement: true });
  try {
    const origin = fixture.origin;
    await page.addInitScript(() => localStorage.setItem("aag-lang", "en"));
    await page.goto(origin + "/device-clients");
    await page.getByRole("link", { name: /SSO/ }).click();
    await expect(
      page.getByRole("heading", { name: "Connect your tools" }),
    ).toBeVisible();
    const headers = { Origin: origin, "X-AAG-Account": "a1-alice" };
    const registered = await page.request.post(origin + "/api/device-clients", {
      headers,
      data: { name: "Build connector" },
    });
    expect(registered.status()).toBe(201);
    const client_id = (await registered.json()).id;
    const key = await issue(page, origin, client_id);
    async function authenticate() {
      return (
        await page.request.get(origin + "/api/scans", {
          headers: { Authorization: "Bearer " + key },
        })
      ).status();
    }
    expect(await authenticate()).toBe(200);
    await page.reload();
    const card = page.getByRole("article", { name: "Build connector" });
    await expect(card).toContainText("Active keys · 1");
    await card.getByRole("button", { name: "Review key revocation" }).click();
    await expect(card).toContainText("1 active key");
    await capture(page, "preview");
    await issue(page, origin, client_id);
    await card
      .getByLabel("Reason for revocation")
      .fill("Synthetic connector retirement");
    await card.getByRole("button", { name: "Confirm revocation" }).click();
    await expect(page.getByRole("alert")).toContainText("active keys changed");
    await expect(card).toContainText("Active keys · 2");
    expect(await authenticate()).toBe(200);
    page.once("dialog", (d) => d.accept());
    await card.getByRole("button", { name: "Disable", exact: true }).click();
    await expect(card).toContainText("disabled");
    expect(await authenticate()).toBe(200);
    await card.getByRole("button", { name: "Review key revocation" }).click();
    await card
      .getByLabel("Reason for revocation")
      .fill("Synthetic connector retirement");
    await page.setViewportSize({ width: 390, height: 844 });
    await capture(page, "disabled-mobile");
    await card.getByRole("button", { name: "Confirm revocation" }).click();
    await expect(card).toContainText("Active keys · 0");
    expect(await authenticate()).toBe(401);
    await capture(page, "revoked-mobile");
  } finally {
    await fixture.stop();
  }
});
test("changed cookie reconciles account before loading another registration list", async ({
  page,
  browser,
}) => {
  const fixture = await startOidcFixture({ keyReplacement: true });
  const origin = fixture.origin;
  const other = await browser.newContext({ ignoreHTTPSErrors: true });
  try {
    const alice = page;
    const bob = await other.newPage();
    await other.addCookies([
      { name: "oidc_test_account", value: "bob", url: origin },
    ]);
    for (const [tab, owner] of [
      [alice, "alice"],
      [bob, "bob"],
    ] as const) {
      await tab.addInitScript(() => localStorage.setItem("aag-lang", "en"));
      await tab.goto(origin + "/device-clients");
      await tab.getByRole("link", { name: /SSO/ }).click();
      await expect(
        tab.getByRole("button", { name: "Account menu: " + owner }),
      ).toBeVisible();
      const response = await tab.request.post(origin + "/api/device-clients", {
        headers: { Origin: origin, "X-AAG-Account": "a1-" + owner },
        data: { name: owner + " connector" },
      });
      expect(response.status()).toBe(201);
      if (owner === "alice")
        await issue(tab, origin, (await response.json()).id);
    }
    await alice.reload();
    const card = alice.getByRole("article", { name: "alice connector" });
    await card.getByRole("button", { name: "Review key revocation" }).click();
    await card
      .getByLabel("Reason for revocation")
      .fill("Synthetic account switch");
    await alice.context().addCookies(await other.cookies());
    const reads: string[] = [];
    alice.on("request", (req) => {
      if (req.method() === "GET") reads.push(new URL(req.url()).pathname);
    });
    await card.getByRole("button", { name: "Confirm revocation" }).click();
    await expect(
      alice.getByRole("button", { name: "Account menu: bob" }),
    ).toBeVisible();
    await expect(
      alice.getByRole("article", { name: "bob connector" }),
    ).toBeVisible();
    expect(reads.indexOf("/api/auth/me")).toBeGreaterThanOrEqual(0);
    expect(reads.indexOf("/api/device-clients")).toBeGreaterThan(
      reads.indexOf("/api/auth/me"),
    );
  } finally {
    await other.close();
    await fixture.stop();
  }
});
