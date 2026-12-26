const { chromium } = require("playwright");
const fs = require("node:fs");
const path = require("node:path");

const [, , assetsDir, outDir, ...svgPaths] = process.argv;

function viewBoxSize(svg) {
  const match = svg.match(/viewBox="[\d.]+\s+[\d.]+\s+([\d.]+)\s+([\d.]+)"/);
  if (!match) return { width: 1200, height: 320 };
  return { width: Math.ceil(Number(match[1])), height: Math.ceil(Number(match[2])) };
}

(async () => {
  const browser = await chromium.launch();
  for (const svgPath of svgPaths) {
    const svg = fs.readFileSync(svgPath, "utf8");
    const { width, height } = viewBoxSize(svg);
    const page = await browser.newPage({
      viewport: { width, height },
      deviceScaleFactor: 2,
    });
    await page.setContent(
      `<!doctype html><html><head><style>html,body{margin:0;padding:0;overflow:hidden}svg{display:block}</style></head>`
        + `<body>${svg}</body></html>`,
      { waitUntil: "load" },
    );
    await page.waitForTimeout(300);
    const base = path.basename(svgPath, ".svg");
    await page.locator("svg").screenshot({
      path: path.join(outDir, `${base}-preview.png`),
    });
    await page.close();
  }
  await browser.close();
})();