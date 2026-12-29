import { type Browser, devices, expect, type Page, test } from "@playwright/test";

const logs = "A private bucket for app logs, deleted after 90 days";
const shop = "A public web server and a Postgres database for orders";
const SLOW_4G = { offline: false, latency: 150, downloadThroughput: 204_800, uploadThroughput: 96_000 };

type Vitals = { lcp: number; cls: number; inp: number };

async function watched(browser: Browser, phone: boolean): Promise<Page> {
  const { defaultBrowserType: _, ...pixel } = devices["Pixel 7"];
  const context = await browser.newContext(phone ? pixel : { viewport: { width: 1440, height: 900 } });
  await context.addInitScript(() => {
    const seen = { lcp: 0, cls: 0, inp: 0 };
    Object.assign(window, { vitals: seen });
    const watch = (type: string, take: (entry: PerformanceEntry) => void, more = {}) =>
      new PerformanceObserver((list) => list.getEntries().forEach(take)).observe({
        type,
        buffered: true,
        ...more,
      });
    watch("largest-contentful-paint", (entry) => {
      seen.lcp = entry.startTime;
    });
    watch("layout-shift", (entry) => {
      const shift = entry as PerformanceEntry & { value: number; hadRecentInput: boolean };
      if (!shift.hadRecentInput) seen.cls += shift.value;
    });
    watch(
      "event",
      (entry) => {
        if ((entry as PerformanceEventTiming).interactionId) seen.inp = Math.max(seen.inp, entry.duration);
      },
      { durationThreshold: 16 },
    );
  });
  const page = await context.newPage();
  if (phone) {
    const session = await context.newCDPSession(page);
    await session.send("Network.enable");
    await session.send("Network.emulateNetworkConditions", SLOW_4G);
    await session.send("Emulation.setCPUThrottlingRate", { rate: 4 });
  }
  return page;
}

const vitals = (page: Page) => page.evaluate(() => (window as unknown as { vitals: Vitals }).vitals);

function told(name: string, value: number, unit: string) {
  console.log(`${name}: ${Math.round(value * 1000) / 1000} ${unit}`);
}

async function latest(page: Page, words: string): Promise<string> {
  const response = await page.request.get(`/api/runs?${new URLSearchParams({ words, found: "closed" })}`);
  const id = (await response.json()).runs[0]?.id;
  expect(id, `Start this request once and let it close: ${words}`).toBeTruthy();
  return id;
}

for (const path of ["/", "/check", "/runs", "/controls", "run"])
  test(`${path} on a slow phone`, async ({ browser }) => {
    const page = await watched(browser, true);
    await page.goto(path === "run" ? `/runs/${await latest(page, shop)}` : path, { waitUntil: "networkidle" });
    await page.waitForTimeout(500);
    const { lcp, cls } = await vitals(page);
    told(`LCP of ${path}`, lcp, "ms");
    told(`CLS of ${path}`, cls, "");
    expect(lcp).toBeLessThan(2000);
    expect(cls).toBeLessThan(0.05);
  });

test("interactions on a slow phone", async ({ browser }) => {
  const page = await watched(browser, true);
  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByRole("textbox").pressSequentially("A private bucket for logs", { delay: 60 });
  await page.getByLabel("Checked against").selectOption("cis-aws-5.0.0");
  await page.getByRole("button", { name: /Show$/ }).tap();
  await page.waitForTimeout(300);
  const typing = (await vitals(page)).inp;
  await page.goto(`/runs/${await latest(page, shop)}`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Map" }).tap();
  await expect(page.locator(".react-flow__edge").first()).toBeAttached();
  await page.getByRole("button", { name: "Code" }).tap();
  await page.getByRole("button", { name: /Show$/ }).tap();
  await page.getByRole("button", { name: /^Holds Record network traffic/ }).tap();
  await page.getByRole("button", { name: "Menu" }).tap();
  await expect(page.getByRole("combobox")).toBeFocused();
  await page.keyboard.type("map", { delay: 80 });
  await page.waitForTimeout(500);
  const working = (await vitals(page)).inp;
  told("INP of the start page", typing, "ms");
  told("INP of a run", working, "ms");
  expect(Math.max(typing, working)).toBeLessThan(200);
});

test("the first sign of a run after submitting", async ({ browser }) => {
  const page = await watched(browser, false);
  const waits: number[] = [];
  for (let turn = 0; turn < 5; turn++) {
    await page.goto("/", { waitUntil: "networkidle" });
    await page.getByRole("textbox").fill(logs);
    await page.evaluate(() => {
      const state = window as unknown as { sent: number; shown: number };
      addEventListener("keydown", () => {
        state.sent ||= performance.now();
      });
      new MutationObserver(() => {
        if (document.querySelector(".busy")) state.shown ||= performance.now();
      }).observe(document.body, { childList: true, subtree: true });
    });
    await page.keyboard.press("Enter");
    await page.waitForSelector(".busy");
    waits.push(
      await page.evaluate(() => {
        const { sent, shown } = window as unknown as { sent: number; shown: number };
        return shown - sent;
      }),
    );
  }
  waits.sort((one, other) => one - other);
  told("First sign of a run, middle of 5", waits[2] ?? 0, "ms");
  told("First sign of a run, slowest of 5", waits[4] ?? 0, "ms");
  expect(waits[4]).toBeLessThan(300);
});

test("frames while a whole run plays again", async ({ browser }) => {
  const page = await watched(browser, false);
  await page.goto(`/runs/${await latest(page, shop)}`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Replay" }).click();
  await page.waitForSelector("input[type=range]");
  const frames = await page.evaluate(async () => {
    const gaps: number[] = [];
    let last = performance.now();
    const end = last + 12_000;
    while (last < end) {
      const now = await new Promise<number>((done) => requestAnimationFrame(done));
      gaps.push(now - last);
      last = now;
    }
    return gaps.slice(2);
  });
  const rate = (1000 * frames.length) / frames.reduce((sum, gap) => sum + gap, 0);
  const late = frames.filter((gap) => gap > 25).length / frames.length;
  told("Frames each second in a replay", rate, "");
  told("Frames that came late", late * 100, "%");
  expect(rate).toBeGreaterThan(57);
  expect(late).toBeLessThan(0.05);
});
