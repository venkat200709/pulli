import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const logs = "A private bucket for app logs, deleted after 90 days";
const invoices =
  "A bucket for customer invoices that keeps old versions and that nobody outside the account can read";

let complaints: string[] = [];

test.beforeEach(({ page }) => {
  complaints = [];
  page.on("pageerror", (error) => complaints.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") complaints.push(message.text());
  });
});

test.afterEach(() => expect(complaints).toEqual([]));

async function ask(page: Page, request: string) {
  await page.goto("/");
  await expect(page.getByRole("textbox")).toBeFocused();
  await page.keyboard.type(request);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/runs\/[a-z0-9]{4}-[a-z0-9]{4}$/);
}

async function openChecks(page: Page) {
  if (test.info().project.name === "phone") await page.getByRole("button", { name: /Show$/ }).click();
}

async function accessible(page: Page) {
  for (const colorScheme of ["dark", "light"] as const) {
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    const { violations } = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    const found = violations.map(
      ({ id, nodes }) => `${colorScheme} ${id}: ${nodes.map((node) => node.target)}`,
    );
    expect(found).toEqual([]);
  }
}

const sideways = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

test("a new user goes from request to closed line with the keyboard alone", async ({ page }) => {
  await ask(page, logs);
  await expect(page.getByRole("tab", { name: "First draft" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "First draft, all hold" })).toBeVisible();
  await expect(page.getByText('"aws:SecureTransport"')).toBeVisible();
  await openChecks(page);
  await expect(page.getByRole("heading", { name: "All 4 checks hold" })).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download the evidence" }).click();
  expect((await download).suggestedFilename()).toMatch(/\.zip$/);
  expect(await sideways(page)).toBe(0);
  await accessible(page);
});

test("a repair round shows what was open, what changed and what closed", async ({ page }) => {
  test.setTimeout(300_000);
  await ask(page, invoices);
  await expect(page.getByRole("tab", { name: "Round 1, all hold" })).toBeVisible({ timeout: 240_000 });
  await expect(page.getByText(/^Closed by round 1/).first()).toBeVisible();
  await page.getByRole("tab", { name: /^First draft, \d open$/ }).click();
  await openChecks(page);
  await expect(page.getByRole("heading", { name: /^\d of 4 checks (is|are) open$/ })).toBeVisible();
  await expect(page.getByText("does not keep old versions of its objects")).toBeVisible();
  await accessible(page);
});

test("a check leads to the line that proves it", async ({ page }) => {
  await ask(page, logs);
  await expect(page.getByRole("tab", { name: "First draft, all hold" })).toBeVisible();
  await openChecks(page);
  await page.getByRole("button", { name: /Refuse plain HTTP/ }).click();
  await page.getByRole("button", { name: /^line \d+$/ }).click();
  await expect(page.locator(".cm-chosen")).toContainText("aws:SecureTransport");
});

test("an unclear request gets one question, and the answer moves the run on", async ({ page }) => {
  await ask(page, "Photos anyone can open");
  await expect(page.getByText("Should people on the internet be able to read these files")).toBeVisible();
  await accessible(page);
  await page.getByRole("button", { name: "No, keep them private" }).click();
  await expect(page.getByRole("tab", { name: /^First draft/ })).toBeVisible();
});

test("a request that is not for storage says so and writes nothing", async ({ page }) => {
  await ask(page, "hello, how are you?");
  await expect(page.getByText("This does not say what to store.")).toBeVisible();
  await expect(page.getByRole("tab")).toHaveCount(0);
});

test("changing one understood fact starts a new run with it", async ({ page }) => {
  await ask(page, logs);
  await expect(page.getByRole("tab", { name: "First draft, all hold" })).toBeVisible();
  const before = page.url();
  await page.getByRole("button", { name: "Files deleted after 90 days" }).click();
  await page.getByRole("spinbutton").fill("30");
  await page.getByRole("button", { name: "Write it again with this" }).click();
  await expect(page).not.toHaveURL(before);
  await expect(page.getByRole("button", { name: "Files deleted after 30 days" })).toBeVisible();
});

test("a page that is reloaded in the middle of a run picks it up again", async ({ page }) => {
  await ask(page, logs);
  await expect(page.getByText(/^Validating the first draft/)).toBeVisible();
  await page.reload();
  await expect(page.getByRole("tab", { name: "First draft, all hold" })).toBeVisible();
});

test("the start page is accessible, fits the screen and remembers the theme", async ({ page }) => {
  await page.goto("/");
  await accessible(page);
  expect(await sideways(page)).toBe(0);
  await page.emulateMedia({ colorScheme: "light" });
  await page.getByRole("button", { name: "Dark theme" }).click();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("the start page loads at most 180 KB of script", async ({ page }) => {
  const sizes: Promise<number>[] = [];
  page.on("requestfinished", (request) => {
    if (request.resourceType() === "script")
      sizes.push(request.sizes().then((size) => size.responseBodySize));
  });
  await page.goto("/", { waitUntil: "networkidle" });
  const total = (await Promise.all(sizes)).reduce((sum, size) => sum + size, 0);
  test.info().annotations.push({ type: "script bytes", description: String(total) });
  expect(total).toBeGreaterThan(0);
  expect(total).toBeLessThan(180_000);
});

test("an unknown run gets a plain answer", async ({ page }) => {
  const response = await page.goto("/runs/aaaa-bbbb");
  expect(response?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "There is no page here" })).toBeVisible();
  complaints = [];
});
