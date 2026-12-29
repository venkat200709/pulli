import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "speed",
  timeout: 180_000,
  workers: 1,
  retries: 0,
  reporter: "list",
  use: { baseURL: process.env.PULLI_WEB_URL ?? "http://127.0.0.1:3000" },
});
