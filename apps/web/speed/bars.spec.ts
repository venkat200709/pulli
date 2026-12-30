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
        if ((entry as PerformanceEntry & { interactionId: number }).interactionId)
          seen.inp = Math.max(seen.inp, entry.duration);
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

for (const path of ["/", "/studio", "/check", "/runs", "/controls", "run"])
  test(`${path} on a slow phone`, async ({ browser }) => {
    const page = await watched(browser, true);
    await page.goto(path === "run" ? `/runs/${await latest(page, shop)}` : path, {
      waitUntil: "networkidle",
    });
    await page.waitForTimeout(500);
    const { lcp, cls } = await vitals(page);
    told(`LCP of ${path}`, lcp, "ms");
    told(`CLS of ${path}`, cls, "");
    expect(lcp).toBeLessThan(2000);
    expect(cls).toBeLessThan(0.05);
  });

test("interactions on a slow phone", async ({ browser }) => {
  test.setTimeout(240_000);
  const page = await watched(browser, true);
  const waits: number[] = [];
  const measure = async (name: string, act: () => Promise<unknown>) => {
    await page.evaluate(() => {
      (window as unknown as { vitals: Vitals }).vitals.inp = 0;
    });
    await act();
    await page.waitForTimeout(700);
    waits.push((await vitals(page)).inp);
    told(name, waits.at(-1) ?? 0, "ms");
  };
  const press = (name: string | RegExp) => page.getByRole("button", { name }).first().tap();
  await page.goto("/", { waitUntil: "networkidle" });
  await measure("Pausing the first page", () => press("Pause"));
  await page.goto("/studio", { waitUntil: "networkidle" });
  await measure("Typing a request", () =>
    page.getByRole("textbox").pressSequentially("A private bucket for logs", { delay: 60 }),
  );
  await measure("Opening the border", () => press(/Show$/));
  await page.goto(`/runs/${await latest(page, shop)}`, { waitUntil: "networkidle" });
  await measure("Opening the map", () => press("Map"));
  await measure("Back to the code", () => press("Code"));
  await measure("Opening the checks", () => press(/Show$/));
  await measure("Choosing a check", () => press(/^Holds Record network traffic/));
  await measure("Closing the checks", () => press(/Close$/));
  await measure("Opening the menu", () => press("Menu"));
  await measure("Typing in the menu", () => page.keyboard.type("map", { delay: 80 }));
  await measure("Choosing in the menu", () => page.keyboard.press("Enter"));
  await measure("Starting a replay", () => press("Replay"));
  await page.goto("/runs", { waitUntil: "networkidle" });
  await measure("Picking a run", () => page.getByRole("checkbox").first().tap());
  await measure("Searching the runs", () => page.getByRole("searchbox").pressSequentially("web"));
  await page.goto("/controls", { waitUntil: "networkidle" });
  await measure("Searching the controls", () => page.getByRole("searchbox").pressSequentially("key"));
  expect(Math.max(...waits)).toBeLessThan(200);
});

test("the first sign of a run after submitting", async ({ browser }) => {
  const page = await watched(browser, false);
  const waits: number[] = [];
  for (let turn = 0; turn < 5; turn++) {
    await page.goto("/studio", { waitUntil: "networkidle" });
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

async function smooth(page: Page, name: string) {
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
  told(`Frames each second ${name}`, rate, "");
  told(`Frames that came late ${name}`, late * 100, "%");
  expect(rate).toBeGreaterThan(57);
  expect(late).toBeLessThan(0.05);
}

test("frames while a whole run plays again", async ({ browser }) => {
  const page = await watched(browser, false);
  await page.goto(`/runs/${await latest(page, shop)}`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Replay" }).click();
  await page.waitForSelector("input[type=range]");
  await smooth(page, "in a replay");
});

test("frames while the first page plays", async ({ browser }) => {
  const page = await watched(browser, false);
  await page.goto("/");
  await page.waitForTimeout(5000);
  await smooth(page, "on the first page");
});
