import { delimiter } from "node:path";

import { defineConfig } from "@playwright/test";

/**
 * CRD Issue 15d (#231) M2 Owner route in the BUILT app (local only; not in
 * the default suite). One server, review-15d-m2/m2-owner-play/e2e_server.py:
 * the M2 runner in browser mode on a disposable copy of M2_OWNER_STORE (a
 * built store of the selected release; never written). It needs the dev
 * extras (pytest) and a built frontend/dist.
 *
 *   set M2_OWNER_STORE=<absolute path to store.db>
 *   npm --prefix frontend run e2e -- --config playwright.m2-owner-play.config.ts
 */
export default defineConfig({
  testDir: "./e2e",
  testMatch: "m2-owner-play.spec.ts",
  fullyParallel: false,
  retries: 0, // the server plays the story once
  workers: 1,
  reporter: "list",
  timeout: 1_800_000,
  expect: { timeout: 60_000 },
  use: {
    baseURL: "http://127.0.0.1:8027",
    actionTimeout: 60_000,
    trace: "retain-on-failure",
  },
  webServer: {
    command:
      "python review-15d-m2/m2-owner-play/e2e_server.py --port 8027 --control-port 8028",
    cwd: "..",
    url: "http://127.0.0.1:8028/health",
    reuseExistingServer: false,
    timeout: 900_000,
    stdout: "pipe",
    env: { PYTHONPATH: `src${delimiter}.` },
  },
});
