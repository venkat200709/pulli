import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Page } from "@playwright/test";

export { expect, type Page };

export const logs = "A private bucket for app logs, deleted after 90 days";
export const photos = "A private bucket for press photos, encrypted with AES256";
export const shop = "A public web server and a Postgres database for orders";

export const test = base.extend<{ complaints: string[] }>({
  complaints: [
    async ({ page }, use) => {
      const complaints: string[] = [];
      page.on("pageerror", (error) => complaints.push(error.message));
      page.on("console", (message) => {
        if (message.type() === "error") complaints.push(message.text());
      });
      await use(complaints);
      expect(complaints).toEqual([]);
    },
    { auto: true },
  ],
});

export async function ask(page: Page, request: string) {
  await page.goto("/studio");
  await expect(page.getByRole("textbox")).toBeFocused();
  await page.keyboard.type(request);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/runs\/[a-z0-9]{4}-[a-z0-9]{4}$/);
}

export async function openChecks(page: Page) {
  if (test.info().project.name === "phone") await page.getByRole("button", { name: /Show$/ }).click();
}

export async function accessible(page: Page) {
  for (const colorScheme of ["dark", "light"] as const) {
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    await page.evaluate(
      () =>
        new Promise((settled) => {
          requestAnimationFrame(() => {
            scrollTo({ top: 0, behavior: "instant" });
            requestAnimationFrame(settled);
          });
        }),
    );
    const { violations } = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    const found = violations.map(
      ({ id, nodes }) => `${colorScheme} ${id}: ${nodes.map((node) => node.target)}`,
    );
    expect(found).toEqual([]);
  }
}

async function finished(page: Page, words: string): Promise<string | undefined> {
  const search = new URLSearchParams({ words, found: "closed", limit: "1" });
  return (await (await page.request.get(`/api/runs?${search}`)).json()).runs[0]?.id;
}

export async function fresh(page: Page, request: string): Promise<string> {
  const { id: run } = await (await page.request.post("/api/runs", { data: { request } })).json();
  await expect.poll(() => finished(page, run), { timeout: 170_000, intervals: [2000] }).toBe(run);
  return run;
}

export async function closed(page: Page, request: string): Promise<string> {
  return (await finished(page, request)) ?? (await fresh(page, request));
}

export const sideways = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
