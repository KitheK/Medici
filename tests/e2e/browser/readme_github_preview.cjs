// Full-page README render previews: node readme_github_preview.cjs README_PATH ORIGIN OUT_DIR MODE
const { chromium } = require("playwright");
const { marked } = require("marked");
const fs = require("node:fs");
const path = require("node:path");

const [readmePath, origin, outDir, mode] = process.argv.slice(2);
const branch = "Agent/readme-showcase-bf8c";
const GITHUB = `https://github.com/KitheK/Medici/tree/${branch}`;

marked.use({ gfm: true });

function localHtml(theme, bodyHtml) {
  const base = origin.endsWith("/") ? origin : `${origin}/`;
  return `<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"/>
<base href="${base}"/>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/github-markdown-css/5.6.1/github-markdown-${theme}.min.css"/>
<style>
  body { box-sizing: border-box; min-width: 200px; max-width: 980px; margin: 0 auto; padding: 45px; }
  @media (max-width: 767px) { body { padding: 15px; } }
  .markdown-body { background: transparent !important; }
  .markdown-body img, .markdown-body svg, .markdown-body picture { max-width: 100%; height: auto; display: block; }
</style>
</head><body class="markdown-body">${bodyHtml}</body></html>`;
}

async function dismissGitHubNoise(page) {
  const agree = page.getByRole("button", { name: /accept|agree|allow all/i });
  if (await agree.isVisible({ timeout: 2000 }).catch(() => false)) await agree.click();
}

async function waitImages(page) {
  await page.evaluate(async () => {
    const imgs = [...document.querySelectorAll("img")];
    await Promise.all(
      imgs.map((img) =>
        img.complete
          ? Promise.resolve()
          : new Promise((resolve) => {
              img.onload = img.onerror = resolve;
            }),
      ),
    );
  });
}

async function shotGitHub(browser, theme, file) {
  const page = await browser.newPage({
    viewport: { width: 1280, height: 900 },
    deviceScaleFactor: 2,
    colorScheme: theme,
  });
  await page.goto(GITHUB, { waitUntil: "networkidle", timeout: 90_000 });
  await dismissGitHubNoise(page);
  await page.waitForSelector("article.markdown-body", { timeout: 60_000 });
  await page.waitForTimeout(4000);
  const readme = page.locator("article.markdown-body").first();
  await waitImages(page);
  try {
    await readme.screenshot({ path: file, timeout: 120_000 });
  } catch {
    await page.screenshot({ path: file, fullPage: true });
  }
  await page.close();
}

async function shotLocal(browser, theme, cssTheme, file) {
  const md = fs.readFileSync(readmePath, "utf8");
  const bodyHtml = marked.parse(md);
  const page = await browser.newPage({
    viewport: { width: 1010, height: 800 },
    deviceScaleFactor: 2,
    colorScheme: theme,
  });
  await page.setContent(localHtml(cssTheme, bodyHtml), { waitUntil: "load" });
  await page.waitForTimeout(500);
  await waitImages(page);
  await page.waitForTimeout(500);
  await page.screenshot({ path: file, fullPage: true });
  await page.close();
}

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch();
  try {
    if (mode === "github-light") {
      await shotGitHub(browser, "light", path.join(outDir, "readme-github-light.png"));
    } else if (mode === "github-dark") {
      await shotGitHub(browser, "dark", path.join(outDir, "readme-github-dark.png"));
    } else if (mode === "local-light") {
      await shotLocal(browser, "light", "light", path.join(outDir, "readme-github-light.png"));
    } else if (mode === "local-dark") {
      await shotLocal(browser, "dark", "dark", path.join(outDir, "readme-github-dark.png"));
    } else {
      throw new Error(`unknown mode: ${mode}`);
    }
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify({ ok: true, mode }));
})();