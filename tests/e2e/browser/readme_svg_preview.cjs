const { chromium } = require("playwright");
const fs = require("node:fs");
const path = require("node:path");

const [, , assetsDir, outDir, ...svgPaths] = process.argv;

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 400 }, deviceScaleFactor: 2 });
  for (const svgPath of svgPaths) {
    const svg = fs.readFileSync(svgPath, "utf8");
    await page.setContent(
      `<!doctype html><body style="margin:0;background:#888">${svg}</body>`,
      { waitUntil: "load" },
    );
    await page.waitForTimeout(300);
    const base = path.basename(svgPath, ".svg");
    await page.screenshot({ path: path.join(outDir, `${base}-preview.png`), fullPage: true });
  }
  await browser.close();
})();