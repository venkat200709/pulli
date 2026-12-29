import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const logs = "A private bucket for app logs, deleted after 90 days";
const photos = "A private bucket for press photos, encrypted with AES256";

const shop = "A public web server and a Postgres database for orders";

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

async function closed(page: Page, request: string): Promise<string> {
  const search = new URLSearchParams({ words: request, found: "closed", limit: "1" });
  const latest = async () => (await (await page.request.get(`/api/runs?${search}`)).json()).runs[0]?.id;
  const before = await latest();
  if (before) return before;
  await page.request.post("/api/runs", { data: { request } });
  await expect.poll(latest, { timeout: 170_000, intervals: [2000] }).toBeTruthy();
  return latest();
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
  await ask(page, photos);
  await expect(page.getByRole("tab", { name: "Round 1, all hold" })).toBeVisible({ timeout: 240_000 });
  await expect(page.getByText(/^Closed by round 1/).first()).toBeVisible();
  await page.getByRole("tab", { name: "First draft, 1 open" }).click();
  await openChecks(page);
  await expect(page.getByRole("heading", { name: "1 of 4 checks is open" })).toBeVisible();
  await expect(page.getByText("A later round closed the line.")).toBeVisible();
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

test("a web server and its database become one stack, and the page says who can reach what", async ({
  page,
}) => {
  await ask(page, shop);
  if (test.info().project.name === "phone")
    await page.getByRole("button", { name: "Show all 3 parts" }).click();
  await expect(page.getByRole("button", { name: "Reached from the internet, port 443" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Reached from web" })).toBeVisible();
  await expect(page.getByRole("button", { name: /^For connects the rest/ })).toBeVisible();
  await expect(page.getByRole("tab", { name: /^First draft, / })).toBeVisible();
  await openChecks(page);
  await expect(page.getByRole("heading", { name: /\b\d+ (of \d+ )?checks/ })).toBeVisible();
  expect(await sideways(page)).toBe(0);
  await accessible(page);
});

test("a request for something Pulli does not build says so and writes nothing", async ({ page }) => {
  await ask(page, "A private bucket for app logs, and a Lambda function that reads them");
  await expect(page.getByText("This also needs a function.")).toBeVisible();
  await expect(page.getByRole("tab")).toHaveCount(0);
});

test("a message that is not a request gets a plain answer", async ({ page }) => {
  await ask(page, "hello, how are you?");
  await expect(page.getByText("This does not say what to build.")).toBeVisible();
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

test("a finished run plays again from its log, and says that it is recorded", async ({ page }) => {
  await page.goto(`/runs/${await closed(page, logs)}`);
  await page.getByRole("button", { name: "Replay" }).click();
  const place = page.getByRole("slider", { name: "Place in the run" });
  await expect(place).toHaveAttribute("aria-valuetext", /into the run\. No checks yet/);
  await expect(page.getByText(/^A recorded run/)).toBeVisible();
  await expect(page.getByRole("button", { name: /^Files deleted after 90 days/ })).toBeVisible();
  await page.getByRole("button", { name: "Pause" }).click();
  await place.press("End");
  await expect(place).toHaveAttribute("aria-valuetext", /All 4 checks hold/);
  await place.press("Home");
  await expect(place).toHaveAttribute("aria-valuetext", /No checks yet/);
  expect(await sideways(page)).toBe(0);
  await accessible(page);
  await page.getByRole("button", { name: "End replay" }).click();
  await expect(page.getByRole("tab", { name: "First draft, all hold" })).toBeVisible();
});

test("two rounds can be compared, and the map shows what the stack holds", async ({ page }) => {
  test.setTimeout(300_000);
  await page.goto(`/runs/${await closed(page, photos)}`);
  await page.getByRole("button", { name: "Changes" }).click();
  await expect(page.getByLabel("Changes since")).toHaveValue("0");
  await expect(page.locator(".cm-deletedChunk")).toContainText("AES256");
  await expect(page.locator(".cm-changedLine")).toContainText("aws:kms");
  await accessible(page);
  await page.getByRole("button", { name: "Map" }).click();
  await expect(page.getByText("No way leads from the internet to stored data")).toBeVisible();
  await expect(page.getByRole("list", { name: "Everything on the map" })).toContainText(
    "press_photos, bucket, 4 checks hold",
  );
  await expect(page.locator(".react-flow__node")).toHaveCount(1);
  await accessible(page);
});

test("the map draws the way from the internet to a database", async ({ page }) => {
  await page.goto(`/runs/${await closed(page, shop)}`);
  await page.getByRole("button", { name: "Map" }).click();
  await expect(page.getByText("One way leads from the internet to stored data")).toBeVisible();
  await expect(page.getByText("The internet, port 443, web, port 5432, orders")).toBeVisible();
  await expect(page.locator(".react-flow__edge")).toHaveCount(2);
  expect(await sideways(page)).toBe(0);
  await accessible(page);
});

test("somebody checks their own code, sees the way in, and has the rest closed", async ({ page }) => {
  test.setTimeout(400_000);
  await page.goto("/check");
  await accessible(page);
  await page.getByRole("button", { name: "Try an example" }).click();
  await expect(page.getByRole("textbox", { name: "Code of main.tf" })).toHaveValue(/aws_db_instance/);
  await page.getByRole("button", { name: "Only check" }).click();
  await expect(page.getByRole("tab", { name: /^As given, \d+ open$/ })).toBeVisible();
  await page.getByRole("button", { name: "Map" }).click();
  await expect(page.getByText("The internet, port 5432, orders")).toBeVisible();
  await accessible(page);
  await page.getByRole("button", { name: /^Close the last \d+$/ }).click();
  await expect(page.getByRole("tab", { name: /^Round \d, all hold$/ })).toBeVisible({ timeout: 300_000 });
  await page.getByRole("button", { name: "Map" }).click();
  await expect(page.getByText("No way leads from the internet to stored data")).toBeVisible();
});

test("code that could run programs is refused with its line, and can be changed", async ({ page }) => {
  await page.goto("/check");
  await page.getByLabel("Terraform files").setInputFiles([
    { name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("hello") },
    {
      name: "server.tf",
      mimeType: "text/plain",
      buffer: Buffer.from(
        'resource "aws_s3_bucket" "logs" {\n  provisioner "local-exec" {\n    command = "id"\n  }\n}\n',
      ),
    },
  ]);
  await expect(page.getByText("notes.txt was left out")).toBeVisible();
  await page.getByRole("button", { name: "Check and repair" }).click();
  await expect(page.getByText("This code was refused before any tool ran it")).toBeVisible();
  await expect(page.getByText(/^Line 3: Provisioners run commands/)).toBeVisible();
  await expect(page.locator(".cm-chosen")).toContainText("provisioner");
  await accessible(page);
  await page.getByRole("link", { name: "Change the code" }).click();
  await expect(page.getByRole("textbox", { name: "Code of server.tf" })).toHaveValue(/provisioner/);
});

test("runs can be found, picked and put side by side", async ({ page }) => {
  test.setTimeout(400_000);
  const [one, other] = [await closed(page, logs), await closed(page, photos)];
  await page.goto("/runs");
  await page.getByRole("searchbox").fill(one);
  await expect(page.getByRole("list", { name: "Runs" }).getByRole("listitem")).toHaveCount(1);
  await page.getByRole("checkbox").check();
  await page.getByRole("searchbox").fill(other);
  await expect(page.getByRole("checkbox", { name: new RegExp(other) })).toBeVisible();
  await page.getByRole("checkbox").check();
  await openChecks(page);
  await accessible(page);
  await page.getByRole("link", { name: "Compare these two" }).click();
  await expect(page.getByRole("heading", { name: "Two runs side by side" })).toBeVisible();
  await expect(page.getByRole("row", { name: /Repair rounds 0 1/ })).toBeVisible();
  await openChecks(page);
  await expect(page.getByRole("heading", { name: "All 4 shared checks agree" })).toBeVisible();
  expect(await sideways(page)).toBe(0);
  await accessible(page);
});

test("a search without a match says so", async ({ page }) => {
  await page.goto("/runs?words=nothing-has-this-name");
  await expect(page.getByText("No run matches this search.")).toBeVisible();
});

test("a shared run can be read but not changed, until sharing stops", async ({ page, browser }) => {
  await page.goto(`/runs/${await closed(page, logs)}`);
  await page.getByRole("button", { name: "Share" }).click();
  const link = page.getByRole("textbox", { name: "Link" });
  await expect(link.or(page.getByRole("button", { name: "Make a link" }))).toBeVisible();
  if (!(await link.isVisible())) await page.getByRole("button", { name: "Make a link" }).click();
  await expect(link).toHaveValue(/\/shared\/[\w-]{32}$/);
  await accessible(page);
  const guest = await (await browser.newContext()).newPage();
  const address = await link.inputValue();
  await guest.goto(address);
  await expect(guest.getByText("You can read it, not change it")).toBeVisible();
  await expect(guest.getByRole("heading", { name: logs })).toBeVisible();
  await expect(guest.getByRole("textbox", { name: "Your request" })).toHaveCount(0);
  await expect(guest.getByRole("button", { name: "Share" })).toHaveCount(0);
  await accessible(guest);
  await guest.close();
});

test("the controls say what is checked, what code cannot show and what is missing", async ({ page }) => {
  await page.goto("/controls");
  await expect(page.getByText(/^\d+ controls$/)).toBeVisible();
  await accessible(page);
  await page.getByRole("searchbox").fill("S3.8");
  await expect(page.getByText(/^1 of \d+ controls$/)).toBeVisible();
  await page.getByText("Block public access", { exact: true }).click();
  await expect(page.getByText("No person has reviewed it yet")).toBeVisible();
  await page.getByLabel("Version").selectOption("cis-aws-5.0.0");
  await expect(page.locator("summary").getByText("2.1.4")).toBeVisible();
  await page.getByRole("searchbox").fill("");
  await page.getByRole("button", { name: "Not visible from code" }).click();
  await expect(page.locator("summary").getByText("Not visible from code").first()).toBeVisible();
  expect(await sideways(page)).toBe(0);
  await accessible(page);
});

test("the benchmark leads from a number to each run behind it", async ({ page }) => {
  await page.goto("/benchmarks");
  await expect(page.getByRole("heading", { name: "Runs that are secure and hold everything" })).toBeVisible();
  await expect(page.getByText(/^\d+ of 20 prompts pass in all 3 runs$/).first()).toBeAttached();
  await accessible(page);
  expect(await sideways(page)).toBe(0);
  await page.getByRole("link", { name: /^IaC-Eval/ }).click();
  await expect(page).toHaveURL(/group=iac_eval/);
  await expect(page.getByText("with its authors' own check")).toBeVisible();
  const runs = page.getByRole("list", { name: "Every run" });
  await expect(runs.getByRole("listitem")).toHaveCount(20);
  await runs
    .getByRole("link", { name: /Pulli after repairs, run 1/ })
    .first()
    .click();
  await expect(page).toHaveURL(/\/benchmarks\/[a-z0-9.-]+\/iac-\d+-1-repaired$/);
  await openChecks(page);
  await expect(page.getByRole("region", { name: "What the judge found" })).toContainText("Tokens");
  expect(await sideways(page)).toBe(0);
  await accessible(page);
  await page.goto("/benchmarks/nobody/s3-01-1-plain");
  await expect(page.getByRole("heading", { name: "There is no page here" })).toBeVisible();
  complaints = [];
});

test("the search opens from anywhere and leads to runs, pages and actions", async ({ page }) => {
  const run = await closed(page, logs);
  await page.goto(`/runs/${run}`);
  await expect(page.getByRole("button", { name: "Replay" })).toBeVisible();
  await page.keyboard.press("Control+k");
  const search = page.getByRole("combobox", { name: /^Search runs/ });
  await expect(search).toBeFocused();
  await expect(page.getByRole("option", { name: "Replay this run" })).toBeVisible();
  await accessible(page);
  await search.fill("show map");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Map" })).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.press("Control+k");
  await search.fill("controls");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/controls$/);
});

test("the start page is accessible, fits the screen and remembers the theme", async ({ page }) => {
  await page.goto("/");
  await accessible(page);
  expect(await sideways(page)).toBe(0);
  await page.emulateMedia({ colorScheme: "light" });
  if (test.info().project.name === "phone") {
    await page.getByRole("button", { name: "Menu" }).click();
    await page.getByRole("option", { name: "Dark theme" }).click();
  } else await page.getByRole("button", { name: "Dark theme" }).click();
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
