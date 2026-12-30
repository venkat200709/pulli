import type { Browser, Page } from "@playwright/test";
import { accessible, expect, logs, sideways, test } from "./helpers";

const DEMO = process.env.PULLI_DEMO_URL ?? "http://127.0.0.1:3002";

async function visitor(browser: Browser): Promise<Page> {
  const part = () => Math.floor(Math.random() * 250) + 1;
  const context = await browser.newContext({
    baseURL: DEMO,
    extraHTTPHeaders: { "x-forwarded-for": `10.${part()}.${part()}.${part()}` },
  });
  return context.newPage();
}

async function start(page: Page): Promise<string> {
  await page.goto("/studio");
  await page.getByRole("textbox").fill(logs);
  await page.getByRole("button", { name: "Write the Terraform" }).click();
  await expect(page).toHaveURL(/\/runs\/[a-z0-9]{4}-[a-z0-9]{4}$/);
  return page.url();
}

test("the first page plays a recorded run, and leads to the Studio", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Pulli writes AWS Terraform");
  const run = page.getByRole("complementary", { name: "A recorded run" });
  await expect(page.getByText("The waits are shortened here").filter({ visible: true })).toHaveCount(1);
  await run.getByRole("button", { name: "Pause" }).click();
  const code = page.getByRole("region", { name: /^main\.tf/ });
  const before = await code.innerText();
  await page.waitForTimeout(1500);
  expect(await code.innerText()).toBe(before);
  await run.getByRole("button", { name: "Play", exact: true }).click();
  await expect(run.getByRole("heading", { name: /^All \d+ checks hold$/ })).toBeVisible();
  await expect(run.getByRole("button", { name: "Play again" })).toBeVisible();
  await expect(code).toContainText("resource");
  expect(await sideways(page)).toBe(0);
  await accessible(page);
  await page.getByRole("link", { name: "Open the Studio" }).click();
  await expect(page.getByRole("textbox")).toBeVisible();
});

test("somebody who wants no motion sees the end of the run at once", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /^All \d+ checks hold$/ })).toBeVisible({ timeout: 3000 });
  await expect(page.getByRole("button", { name: "Play again" })).toBeVisible();
});

test("a recorded run can be read, played again and downloaded, and not changed", async ({ page }) => {
  await page.goto("/recorded");
  expect(await sideways(page)).toBe(0);
  await accessible(page);
  await page.getByRole("link", { name: "Submitted code: invoices bucket and orders database" }).click();
  await expect(page).toHaveURL(/\/recorded\/[a-z0-9]{4}-[a-z0-9]{4}$/);
  await expect(page.getByText("A recorded run from")).toBeVisible();
  await expect(page.locator(".cm-line").first()).toBeVisible();
  for (const name of ["Share", "Save this stack", "Delete this run"])
    await expect(page.getByRole("button", { name })).toHaveCount(0);
  await accessible(page);
  const log = await page.request.get(`/api${new URL(page.url()).pathname}/log`);
  expect((await log.json()).at(-1).payload).toEqual({ type: "run.finished", outcome: "closed" });
  await page.getByRole("button", { name: "Replay" }).click();
  await expect(page.getByRole("slider", { name: "Place in the run" })).toBeVisible();
});

test("the page about Pulli says where the drawing comes from", async ({ page }) => {
  await page.goto("/about");
  await expect(page.getByText("drawn mostly by women, at doorsteps across Tamil Nadu")).toBeVisible();
  expect(await sideways(page)).toBe(0);
  await accessible(page);
});

test("a visitor starts live runs without an account until the day's share is used up", async ({
  browser,
}) => {
  const page = await visitor(browser);
  await page.goto("/");
  await page.getByRole("link", { name: "Open the Studio" }).click();
  await expect(page.getByText("You can start 2 live runs today")).toBeVisible();
  await accessible(page);
  const run = await start(page);
  await expect(page.getByRole("button", { name: "Download the evidence" })).toBeVisible();
  for (const name of ["Share", "Save this stack", "Delete this run"])
    await expect(page.getByRole("button", { name })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Live", exact: true })).toHaveCount(0);

  const other = await visitor(browser);
  await other.goto(run);
  await expect(other).toHaveURL(`${DEMO}/recorded`);

  await page.goto("/studio");
  await expect(page.getByText("You can start 1 live run today")).toBeVisible();
  await start(page);
  await page.goto("/studio");
  await expect(page.getByRole("heading", { name: "No live runs are left for today" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Write the Terraform" })).toBeDisabled();
  await page.goto("/check");
  await expect(page.getByRole("heading", { name: "No live runs are left for today" })).toBeVisible();
  await page.getByRole("link", { name: "Look at recorded runs" }).click();
  await expect(page.getByRole("heading", { name: "Recorded runs" })).toBeVisible();
});
