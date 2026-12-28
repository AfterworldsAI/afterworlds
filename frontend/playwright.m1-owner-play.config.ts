import { delimiter } from "node:path";

import { defineConfig } from "@playwright/test";

/**
 * CRD Issue 15d (#231) M1 Owner playtest in the BUILT app (local only; not in
 * the default suite). One server, scripts/e2e_m1_play_server.py: the runner
 * of review-15d-m1/m1-owner-play in browser mode, on a disposable copy of a
 * published store of the certified release (CRD21_G1_STORE, or built fresh
 * in minutes). It needs
 * the dev extras (pytest) and a built frontend/dist.
 *
 *   npm --prefix frontend run e2e -- --config playwright.m1-owner-play.config.ts
 */
export default defineConfig({
  testDir: "./e2e",
  testMatch: "m1-owner-play.spec.ts",
  fullyParallel: false,
  retries: 0, // the server plays the story once
  workers: 1,
  reporter: "list",
  timeout: 600_000,
  expect: { timeout: 60_000 },
  use: {
    baseURL: "http://127.0.0.1:8007",
    actionTimeout: 60_000,
    trace: "retain-on-failure",
  },
  webServer: {
    command:
      "python scripts/e2e_m1_play_server.py --port 8007 --control-port 8008",
    cwd: "..",
    url: "http://127.0.0.1:8008/health",
    reuseExistingServer: false,
    timeout: 900_000,
    stdout: "pipe",
    env: { PYTHONPATH: `src${delimiter}.` },
  },
});
