import {
  accessible,
  closed,
  expect,
  fresh,
  logs,
  openChecks,
  type Page,
  photos,
  sideways,
  test,
} from "./helpers";

async function keep(page: Page, run: string): Promise<string> {
  await page.goto(`/runs/${run}`);
  const save = page.getByRole("button", { name: "Save this stack" });
  const open = page.getByRole("link", { name: "Open it in Live" });
  await expect(save.or(open)).toBeVisible();
  if (await save.isVisible()) await save.click();
  await open.click();
  await expect(page).toHaveURL(/\/live\/[a-z0-9]{4}-[a-z0-9]{4}$/);
  return page.url().slice(-9);
}

test("a finished stack is saved, listed in Live and checked again on request", async ({ page }) => {
  const stack = await keep(page, await closed(page, logs));
  await expect(
    page
      .getByText(/^Saved from its run/)
      .or(page.getByText("All 4 checks hold"))
      .first(),
  ).toBeVisible();
  const lines = page.getByRole("region", { name: "Checks of this stack" }).getByRole("listitem");
  const before = await lines.count();
  await page.getByRole("button", { name: "Check it again" }).click();
  await expect(lines).not.toHaveCount(before);
  await expect(page.getByText("Somebody asked for it").first()).toBeVisible();
  await openChecks(page);
  expect(await sideways(page)).toBe(0);
  await accessible(page);
  await page.goto("/live");
  const row = page.getByRole("list", { name: "Saved stacks" }).locator(`a[href="/live/${stack}"]`);
  await expect(row).toBeVisible();
  await openChecks(page);
  expect(await sideways(page)).toBe(0);
  await accessible(page);
});

test("the news arrives by itself, or the page says which source is down", async ({ page }) => {
  test.setTimeout(300_000);
  const live = async () => (await page.request.get("/api/stacks")).json();
  type Source = { name: string; worked_at: string | null; trouble: string | null };
  const waiting = async () =>
    (await live()).sources.filter((item: Source) => !item.worked_at && !item.trouble).length;
  await expect.poll(waiting, { timeout: 240_000, intervals: [3000] }).toBe(0);
  const { sources, signals } = await live();
  for (const { name, trouble } of sources) console.log(`${name}: ${trouble ?? "read"}`);
  console.log(`${signals.length} signals`);
  await page.goto("/live");
  await openChecks(page);
  const down = sources.filter((item: Source) => item.trouble).length;
  await expect(page.getByText(/ cannot be read\. /)).toHaveCount(Math.min(down, 1));
  await expect(page.getByRole("list", { name: "Signals" }).getByRole("button")).toHaveCount(signals.length);
});

test("a signal draws a thread to each stack that it touches", async ({ page }) => {
  const [one, other] = [
    await keep(page, await closed(page, logs)),
    await keep(page, await closed(page, photos)),
  ];
  const signal = {
    id: 0,
    source: "aws-bulletins",
    title: "A made-up bulletin about Amazon S3",
    link: "https://example.test/",
    at: new Date().toISOString(),
    published: true,
    summary: null,
    summary_by: null,
    touches: [one, other].map((stack) => ({ stack, why: "It uses Amazon S3" })),
  };
  await page.route("**/api/stacks", async (route) => {
    const given = await (await route.fetch()).json();
    await route.fulfill({ json: { ...given, signals: [signal, ...given.signals] } });
  });
  await page.goto("/live");
  await openChecks(page);
  await page.getByRole("button", { name: /made-up bulletin/ }).click();
  await expect(page.getByRole("list", { name: "Stacks that it touches" }).getByRole("link")).toHaveCount(2);
  await expect(page.getByRole("list", { name: "Saved stacks" }).getByText("It uses Amazon S3")).toHaveCount(
    2,
  );
  await expect(page.locator("svg:has(.thread)").first().locator(".thread:visible")).toHaveCount(
    test.info().project.name === "phone" ? 0 : 2,
  );
  expect(await sideways(page)).toBe(0);
  await accessible(page);
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

test("a bucket made public on the emulator opens the line within 30 seconds", async ({ page }) => {
  test.setTimeout(900_000);
  await keep(page, await fresh(page, photos));
  const region = page.getByRole("region", { name: "Watch it run" });
  const starting = region.getByText(/^(Starting the emulator|Planning|Deploying|Every part)/);
  await expect(async () => {
    await region.getByRole("button", { name: "Watch this stack" }).click();
    await expect(starting).toBeVisible({ timeout: 5000 });
  }).toPass({ timeout: 420_000, intervals: [5000] });
  const demo = region.getByRole("button", { name: "Make this bucket public" });
  await expect(demo).toBeVisible({ timeout: 300_000 });
  await expect(page.getByText("This is what runs on the emulator now.")).toBeAttached();
  await accessible(page);
  await demo.click();
  await expect(region.getByText(/ is public since /)).toBeVisible();
  const opened = Date.now();
  await expect(region.getByText(/^Something changed, and \d checks? opened$/)).toBeVisible({
    timeout: 30_000,
  });
  console.log(`The line opened ${Math.round((Date.now() - opened) / 1000)} s after the bucket was public`);
  await expect(region.getByRole("list", { name: "What changed" })).toContainText("aws_s3_bucket_policy");
  await openChecks(page);
  await expect(page.getByRole("heading", { name: /^\d of 4 checks (is|are) open$/ })).toBeVisible();
  expect(await sideways(page)).toBe(0);
  await accessible(page);
  await region.getByRole("button", { name: "Put it back" }).click();
  await expect(page.getByRole("heading", { name: "All 4 checks hold" })).toBeVisible();
  await region.getByRole("button", { name: "Stop watching" }).click();
  await expect(region.getByText("The watch has ended")).toBeVisible();
});
