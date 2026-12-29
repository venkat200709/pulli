import { defineConfig, devices } from "@playwright/test";

const { viewport: _, ...phone } = devices["iPhone 13"];

export default defineConfig({
  testDir: "e2e",
  timeout: 180_000,
  expect: { timeout: 90_000 },
  fullyParallel: true,
  workers: 2,
  retries: 0,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  use: {
    actionTimeout: 10_000,
    baseURL: process.env.PULLI_WEB_URL ?? "http://127.0.0.1:3000",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
    {
      name: "phone",
      use: { ...phone, viewport: { width: 390, height: 844 }, defaultBrowserType: "chromium" },
    },
  ],
});
