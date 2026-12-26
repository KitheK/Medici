// Rasterize readme emblem SVGs to PNG: node render_brand_logos.cjs
const { chromium } = require("playwright");
const fs = require("node:fs");
const path = require("node:path");

const svgDir = path.join(__dirname, "../../../docs/assets/readme/brand-logos/svg");
const outDir = path.join(__dirname, "../../../docs/assets/readme/brand-logos");

(async () => {
  const files = fs.readdirSync(svgDir).filter((name) => name.endsWith(".svg"));
  const browser = await chromium.launch();
  for (const file of files) {
    const page = await browser.newPage({ viewport: { width: 128, height: 128 }, deviceScaleFactor: 2 });
    const svg = fs.readFileSync(path.join(svgDir, file), "utf8");
    await page.setContent(`<!doctype html><body style="margin:0;background:transparent">${svg}</body>`);
    const base = file.replace(/\.svg$/, "");
    await page.locator("svg").screenshot({
      path: path.join(outDir, `${base}.png`),
      omitBackground: true,
    });
    await page.close();
    process.stdout.write(`${base}.png\n`);
  }
  await browser.close();
})();