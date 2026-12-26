// Full-page README render previews: node readme_github_preview.cjs ORIGIN OUT_DIR MODE
// MODE = github | local-light | local-dark
const { chromium } = require("playwright");
const fs = require("node:fs");
const path = require("node:path");

const [origin, outDir, mode] = process.argv.slice(2);
const branch = "Agent/readme-showcase-bf8c";
const GITHUB = `https://github.com/KitheK/Medici/tree/${branch}`;

const localShell = (theme) => `<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"/>
<base href="${origin}/"/>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/github-markdown-css/5.6.1/github-markdown-${theme}.min.css"/>
<style>
  body { box-sizing: border-box; min-width: 200px; max-width: 980px; margin: 0 auto; padding: 45px; }
  @media (max-width: 767px) { body { padding: 15px; } }
  .markdown-body { background: transparent !important; }
  .markdown-body img { max-width: 100%; height: auto; }
  .markdown-body svg { max-width: 100%; height: auto; }
</style>
</head><body class="markdown-body" id="root">Loading…</body>
<script type="module">
  import { marked } from "https://cdn.jsdelivr.net/npm/marked@15/+esm";
  marked.use({ gfm: true });
  const text = await fetch("README.md").then((r) => r.text());
  document.getElementById("root").innerHTML = marked.parse(text);
</script></html>`;

async function dismissGitHubNoise(page) {
  const agree = page.getByRole("button", { name: /accept|agree|allow all/i });
  if (await agree.isVisible({ timeout: 2000 }).catch(() => false)) await agree.click();
}

async function shotGitHub(browser, theme, file) {
  const page = await browser.newPage({
    viewport: { width: 1280, height: 900 },
    deviceScaleFactor: 2,
    colorScheme: theme,
  });
  await page.goto(GITHUB, { waitUntil: "networkidle", timeout: 90_000 });
  await dismissGitHubNoise(page);
  await page.locator("#readme").waitFor({ timeout: 60_000 });
  await page.waitForTimeout(1500);
  await page.locator("#readme").screenshot({ path: file });
  await page.close();
}

async function shotLocal(browser, theme, cssTheme, file) {
  const page = await browser.newPage({
    viewport: { width: 1010, height: 800 },
    deviceScaleFactor: 2,
    colorScheme: theme,
  });
  await page.setContent(localShell(cssTheme), { waitUntil: "load" });
  await page.waitForFunction(() => !document.body.textContent.includes("Loading"), undefined, {
    timeout: 30_000,
  });
  await page.waitForTimeout(800);
  await page.locator("body").evaluate(async () => {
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