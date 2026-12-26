// Capture readme screenshots: node readme_shots.cjs ORIGIN OUT_DIR
const { chromium } = require("playwright");
const fs = require("node:fs");
const path = require("node:path");

const [origin, outDir] = process.argv.slice(2);
const shots = [
  { name: "home-light", hash: "", theme: "light" },
  { name: "home-dark", hash: "", theme: "dark" },
  { name: "listing-light", hash: "listing/2", theme: "light" },
  { name: "listing-dark", hash: "listing/2", theme: "dark" },
  { name: "applications-light", hash: "applications", theme: "light", seedApplications: true },
  { name: "applications-dark", hash: "applications", theme: "dark", seedApplications: true },
  { name: "profile-light", hash: "profile", theme: "light" },
];

async function open(browser, theme, { seedApplications = false } = {}) {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 2,
    colorScheme: theme,
  });
  await page.addInitScript(({ mode, seed }) => {
    try {
      localStorage.setItem("medici-theme", mode);
      if (seed) {
        localStorage.setItem(
          "medici-stages",
          JSON.stringify({ 1: "applied", 2: "interviewing", 3: "offer", 4: "closed" }),
        );
        localStorage.setItem("medici-saved", JSON.stringify([5]));
      }
    } catch {
      /* storage may be blocked */
    }
  }, { mode: theme, seed: seedApplications });
  page.setDefaultTimeout(20_000);
  await page.route("**/*", (route) => {
    const url = route.request().url();
    if (url.startsWith(origin) || url.startsWith("blob:")) return route.continue();
    return route.abort();
  });
  return page;
}

async function waitForLogos(page) {
  await page.waitForTimeout(800);
  for (let i = 0; i < 12; i += 1) {
    const missing = await page.evaluate(() =>
      [...document.querySelectorAll(".company-logo img")].filter((img) => !img.complete || !img.naturalWidth).length,
    );
    if (!missing) break;
    await page.waitForTimeout(400);
  }
}

(async () => {
  const problems = [];
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch();
  try {
    for (const { name, hash, theme, seedApplications } of shots) {
      const page = await open(browser, theme, { seedApplications: Boolean(seedApplications) });
      await page.goto(`${origin}/#/${hash}`);
      if (hash === "listing/2") {
        await page.getByRole("heading", { name: "Embedded software co-op" }).waitFor();
      }
      if (hash === "applications") {
        await page.getByRole("heading", { name: "Your applications" }).waitFor();
        await page.locator(".app-cards").first().waitFor({ timeout: 15_000 });
      }
      if (hash === "" || hash.startsWith("listing") || hash === "applications") {
        await waitForLogos(page);
      }
      await page.waitForTimeout(250);
      const file = path.join(outDir, `${name}.png`);
      await page.screenshot({ path: file, fullPage: false });
      const logos = await page.locator(".company-logo img").count();
      if ((hash === "" || hash.startsWith("listing") || hash === "applications") && logos === 0) {
        problems.push(`${name}: no company-logo img elements`);
      }
      await page.close();
    }
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify({ ok: true, problems, count: shots.length }));
})();