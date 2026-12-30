import { accessible, expect, openChecks, sideways, test } from "./helpers";
import { enter, hire, OFFICE, openStack, signIn } from "./office";

test("a stranger is asked to sign in, and comes back to the page they wanted", async ({ browser, page }) => {
  await page.goto(`${OFFICE}/live`);
  await expect(page).toHaveURL(`${OFFICE}/sign-in?then=%2Flive`);
  expect(await sideways(page)).toBe(0);
  await accessible(page);
  const olive = await signIn(browser, "olive", "/live");
  await expect(olive).toHaveURL(`${OFFICE}/live`);
});

test("a person whom nobody added is told what to do", async ({ browser }) => {
  await enter(browser, "olive");
  const sam = await signIn(browser, "sam", "/runs");
  await expect(sam).toHaveURL(`${OFFICE}/sign-in?problem=not-invited`);
  await expect(
    sam.getByRole("heading", { name: "Your GitHub account is in no workspace here" }),
  ).toBeVisible();
});

test("whoever installs Pulli is told how to become its first Owner", async ({ page }) => {
  await page.goto(`${OFFICE}/sign-in?problem=no-owner`);
  await expect(page.getByRole("heading", { name: "This Pulli has no Owner yet" })).toBeVisible();
  await expect(page.getByText("PULLI_OWNERS=your-github-name")).toBeVisible();
  expect(await sideways(page)).toBe(0);
  await accessible(page);
});

test("the top bar stays on one line, and no page scrolls sideways, at every width", async ({ browser }) => {
  const olive = await enter(browser, "olive");
  for (const path of ["/studio", "/check", "/controls"]) {
    await olive.goto(path);
    const bar = olive.getByRole("banner");
    await bar.locator("[popovertarget]").evaluate((button) => {
      button.textContent = "a-github-name-of-the-longest-kind-there-is";
    });
    for (const width of [320, 360, 640, 760, 900, 1024, 1240, 1280, 1420, 1536]) {
      await olive.setViewportSize({ width, height: 800 });
      const [tallest, closest] = await bar.evaluate((header) => {
        const items = [...header.querySelectorAll("a, nav > button, [popovertarget]")]
          .filter((item) => item.checkVisibility())
          .map((item) => item.getBoundingClientRect());
        const gaps = items.slice(1).map((item, index) => item.left - (items[index]?.right ?? 0));
        return [Math.max(...items.slice(1).map((item) => item.height)), Math.min(...gaps)] as const;
      });
      const where = `${path} at ${width}`;
      expect(tallest, where).toBeLessThan(30);
      expect(closest, where).toBeGreaterThan(12);
      expect(await sideways(olive), where).toBe(0);
    }
  }
});

test("each role is shown only what it may do", async ({ browser }) => {
  const olive = await hire(browser);
  const { run, stack } = await openStack(olive);
  const [eshan, rosa, vik] = [
    await enter(browser, "eshan"),
    await enter(browser, "rosa"),
    await enter(browser, "vik"),
  ];
  await expect(eshan.getByRole("textbox")).toBeVisible();
  await expect(vik).toHaveURL(`${OFFICE}/runs`);
  await expect(vik.getByRole("link", { name: "New request" })).toHaveCount(0);
  for (const page of [eshan, rosa, vik]) await page.goto(`/live/${stack}`);
  await expect(eshan.getByRole("button", { name: "Check it again" })).toBeVisible();
  await expect(vik.getByRole("heading", { name: "Checks of this stack" })).toBeVisible();
  await expect(vik.getByRole("button", { name: "Check it again" })).toHaveCount(0);
  await expect(vik.getByRole("button", { name: "Watch this stack" })).toHaveCount(0);
  await vik.goto(`/runs/${run}`);
  await expect(vik.getByRole("button", { name: "Download the evidence" })).toBeVisible();
  for (const name of ["Share", "Delete this run"])
    await expect(vik.getByRole("button", { name })).toHaveCount(0);
  for (const page of [rosa, vik]) await page.goto("/workspace");
  await expect(rosa.getByRole("list", { name: "Audit log" })).toBeVisible();
  await expect(vik.getByRole("list", { name: "Members" })).toBeVisible();
  for (const name of ["Audit log", "Data", "Feedback"])
    await expect(vik.getByRole("region", { name })).toHaveCount(0);
  await olive.goto("/workspace");
  await expect(olive.getByRole("region", { name: "Data" })).toBeVisible();
  expect(await sideways(olive)).toBe(0);
  await accessible(olive);
});

test("a risk is accepted by somebody else, and the line stays open at that dot", async ({ browser }) => {
  await hire(browser);
  const eshan = await enter(browser, "eshan");
  const { stack } = await openStack(eshan);
  await eshan.goto(`/live/${stack}`);
  await openChecks(eshan);
  await eshan.getByRole("list", { name: "Checks" }).getByRole("button").first().click();
  await eshan.getByRole("button", { name: "Ask to accept this risk" }).click();
  await eshan.getByLabel("Why the risk is acceptable").fill("The pilot ends in two weeks");
  await accessible(eshan);
  await eshan.getByRole("button", { name: "Ask for approval" }).click();
  await expect(eshan.getByText(/Waits for a decision, until /)).toBeVisible();

  const rosa = await enter(browser, "rosa", "/workspace");
  await openChecks(rosa);
  const waiting = rosa.getByRole("list", { name: "Waiting for a decision" }).getByRole("listitem");
  const asked = waiting.filter({ has: rosa.locator(`a[href="/live/${stack}"]`) });
  await accessible(rosa);
  await asked.getByLabel("A word on your decision, if you like").fill("Fine for the pilot");
  await asked.getByRole("button", { name: "Accept the risk" }).click();
  const accepted = rosa.getByRole("list", { name: "Accepted now" }).getByRole("listitem");
  const mine = accepted.filter({ has: rosa.locator(`a[href="/live/${stack}"]`) });
  await expect(mine).toContainText("Fine for the pilot");

  await eshan.reload();
  await openChecks(eshan);
  await expect(eshan.getByRole("list", { name: "Checks" }).getByLabel("Risk accepted")).toHaveCount(1);
  await expect(eshan.getByText(/^rosa accepted a risk until /)).toBeVisible();
  await accessible(eshan);
  await mine.getByRole("button", { name: "End this exception now" }).click();
  await expect(mine).toHaveCount(0);
  await eshan.reload();
  await expect(eshan.getByText("rosa ended an accepted risk")).toBeVisible();
});

test("nobody can approve their own exception", async ({ browser }) => {
  const olive = await hire(browser);
  const { stack } = await openStack(olive);
  await olive.goto(`/live/${stack}`);
  await openChecks(olive);
  await olive.getByRole("list", { name: "Checks" }).getByRole("button").first().click();
  await olive.getByRole("button", { name: "Ask to accept this risk" }).click();
  await olive.getByLabel("Why the risk is acceptable").fill("The pilot ends in two weeks");
  await olive.getByRole("button", { name: "Ask for approval" }).click();
  await expect(olive.getByText("You asked for this, so another Owner or Reviewer decides.")).toBeVisible();
  await expect(olive.getByRole("button", { name: "Accept the risk" })).toHaveCount(0);
});

test("feedback reaches the list, and an Owner deletes a run for good", async ({ browser }) => {
  const olive = await hire(browser);
  const { run } = await openStack(olive);
  const vik = await enter(browser, "vik", `/runs/${run}`);
  await vik.getByRole("button", { name: "Say what is wrong" }).click();
  await vik.getByLabel("What you saw, and what you expected").fill(`The bucket of ${run} has no name`);
  await accessible(vik);
  await vik.getByRole("button", { name: "Send it" }).click();
  await expect(vik.getByText(/^Thank you/)).toBeVisible();

  await olive.goto("/workspace");
  const said = olive
    .getByRole("list", { name: "Feedback" })
    .getByRole("listitem")
    .filter({ hasText: `The bucket of ${run} has no name` });
  await said.getByRole("button", { name: "Mark as settled" }).click();
  await expect(said).toContainText("Settled by olive");
  await olive.goto(`/runs/${run}`);
  await olive.getByRole("button", { name: "Delete this run" }).click();
  await olive.getByRole("button", { name: "Delete it" }).click();
  await expect(olive).toHaveURL(`${OFFICE}/runs`);
  expect((await olive.request.get(`/api/runs/${run}/log`)).status()).toBe(404);
  await olive.goto("/workspace");
  await expect(olive.getByText(`deleted run ${run}`)).toBeVisible();
});

test("signing out closes every page", async ({ browser }) => {
  const olive = await signIn(browser, "olive", "/runs");
  await expect(olive).toHaveURL(`${OFFICE}/runs`);
  if (test.info().project.name === "phone") {
    await olive.getByRole("button", { name: "Menu" }).click();
    await olive.getByRole("option", { name: "Sign out" }).click();
  } else {
    await olive.getByRole("button", { name: "olive" }).click();
    await olive.getByRole("button", { name: "Sign out" }).click();
  }
  await expect(olive).toHaveURL(`${OFFICE}/sign-in`);
  await olive.goto("/runs");
  await expect(olive).toHaveURL(/\/sign-in\?then=/);
});

test("everybody can see which parts of Pulli work", async ({ page }) => {
  await page.goto(`${OFFICE}/sign-in`);
  await page.getByRole("link", { name: "status page" }).click();
  await expect(page).toHaveURL(`${OFFICE}/status`);
  const row = (name: string) => page.getByRole("listitem").filter({ hasText: name });
  await expect(row("Runs and files")).toContainText("Works.");
  for (const part of ["The model", "The sandbox", "Work in the background"])
    await expect(row(part)).toContainText(/Worked [\d.]+% of the time/, { timeout: 90_000 });
  expect(await sideways(page)).toBe(0);
  await accessible(page);
});

test("the status page answers when the API does not", async ({ page, complaints }) => {
  await page.goto(`${OFFICE}/status`);
  await page.route("**/api/status", (route) => route.fulfill({ status: 503, body: "" }));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Runs and files cannot be read", {
    timeout: 45_000,
  });
  complaints.length = 0;
});
