import { type Browser, type BrowserContext, expect, type Page } from "@playwright/test";

export const OFFICE = process.env.PULLI_OFFICE_URL ?? "http://127.0.0.1:3001";
export const staff = { eshan: "engineer", rosa: "reviewer", vik: "viewer" } as const;
type Login = "olive" | "sam" | keyof typeof staff;

export async function signIn(browser: Browser, login: Login, path = "/studio"): Promise<Page> {
  const page = await (await browser.newContext({ baseURL: OFFICE })).newPage();
  await page.goto(path);
  await page.getByRole("link", { name: "Continue with GitHub" }).click();
  await page.getByRole("link", { name: `Continue as ${login}` }).click();
  await expect(page.getByRole("heading", { level: 1 }).first()).not.toHaveText("Stand-in for GitHub");
  return page;
}

type Session = Awaited<ReturnType<BrowserContext["storageState"]>>;
const sessions = new Map<Login, Session>();

export async function enter(browser: Browser, login: Login, path = "/studio"): Promise<Page> {
  const session = sessions.get(login);
  if (!session) {
    const page = await signIn(browser, login, path);
    sessions.set(login, await page.context().storageState());
    return page;
  }
  const page = await (await browser.newContext({ baseURL: OFFICE, storageState: session })).newPage();
  await page.goto(path);
  return page;
}

export async function hire(browser: Browser): Promise<Page> {
  const olive = await enter(browser, "olive");
  for (const [login, role] of Object.entries(staff)) {
    const added = await olive.request.post("/api/workspace/members", { data: { login, role } });
    expect(added.status()).toBe(201);
  }
  return olive;
}

export async function openStack(page: Page): Promise<{ run: string; stack: string }> {
  const { example } = await (await page.request.get("/api/library")).json();
  const files = [{ name: "main.tf", text: example }];
  const asked = await page.request.post("/api/runs/check", { data: { files, repair: false } });
  const { id: run } = await asked.json();
  const save = () => page.request.post(`/api/runs/${run}/stack`, { data: {} });
  await expect.poll(async () => (await save()).status(), { timeout: 120_000, intervals: [1000] }).toBe(201);
  return { run, stack: (await (await save()).json()).stack };
}
