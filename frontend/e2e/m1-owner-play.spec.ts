import {
  expect,
  test,
  type APIRequestContext,
  type Page,
} from "@playwright/test";

/**
 * CRD Issue 15d (#231) M1 Owner playtest in the BUILT app. The story, its
 * scripted GameMaster and dice, its two test-only seeds and its checks are
 * the runner's (tests/ingestion/mechanical/m1_owner_play.py), served by
 * scripts/e2e_m1_play_server.py in browser mode: the real create_app with
 * the production provider resolver on a disposable published store of the
 * certified release. Steps 13 and 14 build a second character (story Sage)
 * from what this test types, the background increase included.
 * Each runner prompt is answered here at its default, after this test has
 * done the player's part in the app: creating the story, every setup
 * message, confirming the world, choosing the package, accepting the
 * character, configuring and completing setup, every turn, the grant
 * repair, the level up and the Hit Point evidence repair. The runner still
 * proves over HTTP what the app's disabled buttons cannot send (Accept on a
 * faulty sheet, a stale or over-level confirm).
 *
 * Like the Owner, this test stays on one page and reloads only when a
 * prompt says so: after each of the three server restarts, and after the
 * runner's test-only seed of step 11. The runner's own checks must
 * all pass, and this test checks what the player's surfaces show.
 *
 * Run: npm --prefix frontend run e2e -- --config playwright.m1-owner-play.config.ts
 */

const CONTROL = "http://127.0.0.1:8008";

type Prompt = {
  seq?: number;
  key?: string;
  question?: string;
  busy?: boolean;
  done?: boolean;
  results?: [string, boolean | null][];
  log?: string[];
};

async function next(request: APIRequestContext, after: number) {
  for (;;) {
    const p = (await (await request.get(`${CONTROL}/prompt`)).json()) as Prompt;
    if (p.done || (!p.busy && (p.seq ?? 0) > after)) return p;
    await new Promise((r) => setTimeout(r, 200));
  }
}

async function answer(request: APIRequestContext, p: Prompt) {
  const resp = await request.post(`${CONTROL}/answer`, {
    data: { seq: p.seq, answer: "" },
  });
  expect(resp.ok()).toBe(true);
}

const sidebar = (page: Page) => page.locator(".rpg-visible-state");
const sheet = (page: Page) => page.getByLabel("Character sheet");
const narration = (page: Page) => page.locator(".transcript-assistant-output");

/** A fresh load of the story list. */
async function stories(page: Page) {
  await page.goto("/");
  // The app reopens the last story itself, after its first render.
  const back = page.getByRole("button", { name: "Back to stories" });
  const list = page.getByRole("heading", { name: "Your stories" });
  await expect(back.or(list)).toBeVisible();
  if (await back.isVisible()) await back.click();
}

/** A reload of the story, as the Owner does after a server restart. */
async function reload(page: Page) {
  await stories(page);
  await page.getByRole("button", { name: /^Deep \(rpg/ }).click();
  await expect(page.getByPlaceholder("What do you do?")).toBeVisible();
}

// The first message of a cold server takes over a minute (the GameMaster's
// first context build); every later one is quick. Bounded, not unlimited.
const ANSWER_TIMEOUT = 300_000;

async function say(page: Page, text: string, refused?: RegExp) {
  const count = await narration(page).count();
  await page.getByPlaceholder("What do you do?").fill(text);
  await page.getByRole("button", { name: "Submit", exact: true }).click();
  if (refused) {
    await expect(page.getByRole("alert")).toContainText(refused, {
      timeout: ANSWER_TIMEOUT,
    });
    await expect(narration(page)).toHaveCount(count);
  } else {
    await expect(narration(page)).toHaveCount(count + 1, {
      timeout: ANSWER_TIMEOUT,
    });
  }
}

test("M1 Owner playtest plays through the built app", async ({
  page,
  request,
}) => {
  const candidate = page.locator(".rpg-candidate");
  const problems = page.getByLabel("Outstanding problems");
  const accept = page.getByRole("button", { name: "Accept character" });
  const button = (name: string) => sheet(page).getByRole("button", { name });
  let seq = 0;
  let turns = 0;
  let reloads = 0;
  for (;;) {
    const p = await next(request, seq);
    if (p.done) {
      const log = (p.log ?? []).join("\n");
      const results = p.results ?? [];
      expect(
        results.filter(([, ok]) => ok !== true),
        log,
      ).toEqual([]);
      expect(results.length, log).toBeGreaterThanOrEqual(40);
      expect(reloads).toBe(4);
      break;
    }
    seq = p.seq as number;
    const said = /\(say: (.*)\)$/.exec(p.question ?? "")?.[1] ?? "I act.";
    // Only where the prompt tells the Owner to: after each server restart,
    // and after the runner's test-only seed of step 11.
    if (/Reload the app/.test(p.question ?? "")) {
      reloads += 1;
      await reload(page);
    }
    switch (p.key) {
      case "browser-create":
        await stories(page);
        await page.getByPlaceholder("Title").fill("Deep");
        await page.getByRole("combobox", { name: "Mode" }).selectOption("rpg");
        await page.getByPlaceholder("Character name").fill("Brom");
        await page.getByRole("button", { name: "Create" }).click();
        await expect(
          page.getByRole("heading", { name: "RPG setup" }),
        ).toBeVisible();
        break;
      case "browser-create-sage":
        // Step 13: a second story, built from what the player types.
        await stories(page);
        await page.getByPlaceholder("Title").fill("Sage");
        await page.getByRole("combobox", { name: "Mode" }).selectOption("rpg");
        await page.getByPlaceholder("Character name").fill("Ilse");
        await page.getByRole("button", { name: "Create" }).click();
        await expect(
          page.getByRole("heading", { name: "RPG setup" }),
        ).toBeVisible();
        break;
      case "browser-setup":
        await say(page, said);
        break;
      case "sage-increase":
        // The GameMaster recorded +2 Strength from the Sage: named; no Accept.
        await expect(candidate).toBeVisible();
        await expect(problems).toContainText("ability_adjustments");
        await expect(accept).toBeDisabled();
        break;
      case "browser-reload-sage":
        // Step 14, after the reload above: the second character's maximum.
        await page.getByRole("button", { name: "Back to stories" }).click();
        await page.getByRole("button", { name: /^Sage \(rpg/ }).click();
        await expect(sidebar(page)).toContainText("Ilse");
        await expect(sidebar(page)).toContainText("HP 8 / 8");
        await expect(sheet(page)).toContainText(
          "8 matches this character's build",
        );
        break;
      case "browser-confirm-world":
        await page.getByRole("button", { name: "Confirm world" }).click();
        await expect(page.getByTestId("rpg-setup-phase")).toContainText(
          "character",
        );
        await page
          .getByRole("button", { name: "Use this Rules Package" })
          .click();
        await expect(page.getByText("Selected.")).toBeVisible();
        break;
      case "proposal#2":
        // The setup panel names the first proposal's faults; no Accept.
        await expect(candidate).toBeVisible();
        await expect(problems).toContainText("maximum 11 is not the 12");
        await expect(problems).toContainText(
          "resistance to poison damage, which is not recorded",
        );
        await expect(accept).toBeDisabled();
        break;
      case "proposal#3":
        await expect(problems).toContainText("swim Speed 30 ft.");
        await expect(problems).toContainText("resistance to fire damage");
        await expect(accept).toBeDisabled();
        break;
      case "browser-accept":
        await expect(problems).toHaveCount(0);
        await accept.click();
        await expect(page.getByTestId("rpg-setup-phase")).toContainText(
          "play configuration",
        );
        break;
      case "browser-configure":
        await page.getByLabel("Session type").selectOption("campaign");
        await page.getByLabel("Tone").selectOption("gritty");
        await page.getByLabel("Dice handling").selectOption("ai_rolls");
        await page.getByLabel(/GM cheating/).uncheck();
        await page.getByLabel("Content boundaries").fill("no gore");
        await page.getByRole("button", { name: "Save configuration" }).click();
        await expect(
          page.getByText(/Ask the GM below to summarize/),
        ).toBeVisible();
        break;
      case "browser-complete":
        await expect(page.getByText(/GM summary to confirm/)).toContainText(
          "acceptable_content: no gore",
        );
        await page.getByRole("button", { name: "Complete setup" }).click();
        await expect(page.getByTestId("rpg-setup-phase")).toHaveCount(0);
        break;
      case "athletics-1-d20":
        // Setup is complete: in play, the sheet and sidebar show Brom.
        await expect(sidebar(page)).toContainText("Brom");
        await expect(sidebar(page)).toContainText("HP 12 / 12");
        break;
      case "browser-turn":
        turns += 1;
        // Turn 9 is the Intelligence check the unrecorded Sage increase may
        // raise: refused. Turn 6, the Fighter 2 check, was refused naming
        // Tactical Mind in M1; since C28 it plays (browser-tactical-mind).
        await say(
          page,
          said,
          turns === 9 ? /make the choice on the sheet first/ : undefined,
        );
        if (turns === 11)
          await expect(narration(page).last()).toContainText(
            "rolled 15, vs DC 10",
          );
        if (turns === 1)
          await expect(narration(page).last()).toContainText(
            "rolled 11, vs DC 15",
          );
        if (turns === 3) {
          await expect(narration(page).last()).toContainText(
            "You took 5 damage (rolled 6; Resistance applied)",
          );
          await expect(sidebar(page)).toContainText("HP 7 / 12");
        }
        break;
      case "browser-tactical-mind": {
        // Step 8: the failed check offers Tactical Mind in the roll panel,
        // never the total or the DC; Use resumes, and the runner's d10 (4)
        // makes 11 into 15.
        const panel = page.getByLabel("Pending action");
        await expect(panel).toContainText(
          "The check fails. Expend a use of Second Wind for Tactical Mind",
        );
        await expect(panel).not.toContainText("DC");
        const count = await narration(page).count();
        await panel.getByRole("button", { name: "Use Tactical Mind" }).click();
        await expect(narration(page)).toHaveCount(count + 1);
        await expect(narration(page).last()).toContainText(
          "rolled 15, vs DC 15, — success",
        );
        await expect(panel).toHaveCount(0);
        await expect(sidebar(page)).toContainText("HP 7 / 20");
        break;
      }
      case "browser-repair-grant":
        await expect(sheet(page)).toContainText(
          "dwarven_resilience grants resistance to poison damage",
        );
        await button("Review repair").click();
        await expect(sheet(page)).toContainText("These are put right");
        await button("Confirm repair").click();
        await expect(sheet(page)).toContainText("Sheet repaired and saved.");
        await expect(sheet(page)).not.toContainText(
          "dwarven_resilience grants resistance to poison damage",
        );
        break;
      case "browser-level-up": {
        const offer = sheet(page).getByRole("group", {
          name: "Fighter level 2",
        });
        await offer.getByLabel("Fixed value").check();
        await offer
          .getByRole("button", { name: "Review Fighter level 2" })
          .click();
        await expect(sheet(page)).toContainText(
          "Hit Point maximum: 12 becomes 20.",
        );
        await expect(sheet(page)).toContainText("Current Hit Points stay 7");
        await button("Confirm level").click();
        await expect(sheet(page)).toContainText("Level 2, 300 Experience");
        await expect(sidebar(page)).toContainText("HP 7 / 20");
        break;
      }
      case "browser-repair-maximum":
        await expect(sidebar(page)).toContainText("HP 7 / 30");
        await sheet(page)
          .getByRole("group", { name: /^Level 2 \(Fighter\)/ })
          .getByLabel("Fixed value")
          .check();
        await button("Review repair").click();
        await expect(sheet(page)).toContainText(
          "Hit Point maximum: 30 becomes 20.",
        );
        await button("Confirm repair").click();
        await expect(sheet(page)).toContainText("Sheet repaired and saved.");
        await expect(sidebar(page)).toContainText("HP 7 / 20");
        break;
      case "browser-repair-increase":
        // Step 15: the sheet offers the Sage's increase; pick it and repair.
        await sheet(page)
          .getByLabel("+2 Constitution and +1 Intelligence", { exact: true })
          .check();
        await button("Review sheet changes").click();
        await expect(sheet(page)).toContainText("These are put right");
        await expect(sheet(page)).toContainText(
          "+2 Constitution and +1 Intelligence from character_origins.sage recorded",
        );
        await button("Confirm repair").click();
        await expect(sheet(page)).toContainText("Sheet repaired and saved.");
        await expect(sidebar(page)).toContainText("HP 8 / 8");
        break;
      case "browser-reload":
        // After each restart: the same character, sheet and HP.
        await expect(sidebar(page)).toContainText("HP 7 / 20");
        await expect(sheet(page)).toContainText("Level 2, 300 Experience");
        await expect(sheet(page)).toContainText(
          "20 matches this character's build",
        );
        break;
      default:
        // Dice faces, seeds and the Hit Point method: the defaults.
        break;
    }
    await answer(request, p);
  }
});
