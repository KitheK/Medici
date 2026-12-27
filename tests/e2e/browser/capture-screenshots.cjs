// Capture job-board redesign screenshots. Usage: node capture-screenshots.cjs ORIGIN OUT_DIR
const { chromium } = require("playwright");
const { mkdirSync } = require("node:fs");
const { join } = require("node:path");

const [origin, outDir] = process.argv.slice(2);
mkdirSync(outDir, { recursive: true });

async function shot(page, name) {
  await page.screenshot({ path: join(outDir, name), fullPage: false });
}

async function waitReady(page) {
  await page.waitForFunction(() => {
    const main = document.getElementById("main");
    return main && !/Loading roles|Loading this role/.test(main.innerText);
  }, undefined, { timeout: 30_000 });
  await page.locator(".jobs li").first().waitFor({ timeout: 30_000 }).catch(() => {});
}

async function main() {
  const browser = await chromium.launch();
  for (const [name, width, height, theme] of [
    ["job-board-light", 1440, 900, "light"],
    ["job-board-dark", 1440, 900, "dark"],
    ["job-detail-light", 1440, 900, "light"],
    ["tracker-light", 1440, 900, "light"],
    ["profile-light", 1440, 900, "light"],
    ["job-board-mobile", 375, 812, "light"],
  ]) {
    const page = await browser.newPage({ viewport: { width, height }, colorScheme: theme });
    await page.route("**/*", (route) => {
      const url = route.request().url();
      if (url.startsWith(origin) || url.startsWith("blob:")) return route.continue();
      return route.abort();
    });
    if (name.startsWith("tracker")) {
      await page.goto(`${origin}/#/applications`);
      await waitReady(page);
    } else if (name.startsWith("profile")) {
      await page.goto(`${origin}/#/profile`);
      await waitReady(page);
    } else if (name === "job-board-mobile") {
      await page.goto(`${origin}/#/`);
      await waitReady(page);
    } else if (name.startsWith("job-detail")) {
      await page.goto(`${origin}/#/listing/1`);
      await waitReady(page);
      await page.getByRole("tab", { name: "People & proof" }).click().catch(() => {});
      await page.getByRole("tab", { name: "Overview & fit" }).click().catch(() => {});
      await page.getByRole("tab", { name: "Drafts & resume" }).click().catch(() => {});
    } else {
      await page.goto(`${origin}/#/`);
      await waitReady(page);
    }
    if (theme === "dark" || name.includes("dark")) {
      await page.evaluate(() => {
        document.documentElement.dataset.theme = "dark";
      });
    }
    await page.waitForTimeout(400);
    await shot(page, `${name}.png`);
    await page.close();
  }
  await browser.close();
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});