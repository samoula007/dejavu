import { defineConfig, devices } from "@playwright/test";
// Runs against the real local site: the production build in Cloudflare's runtime (`npm run build:worker` first).
export default defineConfig({
  testDir: "tests/e2e", timeout: 30000, workers: 2, reporter: "list",
  use: { baseURL: "http://127.0.0.1:3000", trace: "retain-on-failure" },
  projects: [{ name: "desktop", use: { ...devices["Desktop Chrome"] } }, { name: "phone", use: { ...devices["Pixel 7"] } }],
  webServer: { command: "npm start", url: "http://127.0.0.1:3000", reuseExistingServer: true, timeout: 60000 },
});
