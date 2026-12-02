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
    async function issue() {
      const grant = await page.request.post(origin + "/api/device/authorize", {
        data: { client_id },
      });
      expect(grant.status()).toBe(200);
      const { user_code, device_code } = await grant.json();
      const decision = await page.request.post(
        origin + "/api/device/decision",
        { headers, data: { user_code, approve: true } },
      );
      expect(decision.status()).toBe(200);
      const token = await page.request.post(origin + "/api/device/token", {
        data: { client_id, device_code },
      });
      expect(token.status()).toBe(200);
      return (await token.json()).access_token as string;
    }
    const key = await issue();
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
    await issue();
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
