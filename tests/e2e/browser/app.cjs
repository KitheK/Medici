// Drives the real app in Chromium for tests/e2e/test_browser_app.py: node app.cjs ORIGIN KEY PERSON WRITING_KEY
// Prints one JSON line with what it saw. It never opens anything but ORIGIN.
const { chromium } = require("playwright");

const [origin, key, person, writingKey] = process.argv.slice(2);
const seen = { problems: [], outside: [], scrolled: {}, screens: 0 };
const jobOpen = (page) => page.locator(".jobs li .job-open, .jobs li h2 a");

async function waitMainReady(page) {
  await page.waitForFunction(() => {
    const main = document.getElementById("main");
    if (!main || /Loading roles|Loading this role|Counting/.test(main.innerText)) return false;
    if (main.querySelector("h1")) return true;
    const board = main.querySelector(".job-board");
    if (board) return Boolean(document.querySelector(".jobs li") || main.querySelector(".detail-empty"));
    return false;
  });
}

async function open(browser, width, height, colorScheme = "light") {
  const page = await browser.newPage({ viewport: { width, height }, colorScheme });
  page.setDefaultTimeout(15_000);
  page.on("console", (message) => {
    if (["error", "warning"].includes(message.type())) seen.problems.push(message.text());
  });
  page.on("pageerror", (error) => seen.problems.push(error.message));
  await page.route("**/*", (route) => {
    const url = route.request().url();
    if (url.startsWith(origin) || url.startsWith("blob:")) return route.continue();
    seen.outside.push(url);
    return route.abort();
  });
  return page;
}

const tops = (page) =>
  page.evaluate(() => [window.scrollY, document.getElementById("rail").scrollTop]);

/** Turn the wheel with the pointer at one place, from the top, and say what moved. */
async function wheel(page, name, x, y) {
  await page.evaluate(() => {
    window.scrollTo(0, 0);
    document.getElementById("rail").scrollTop = 0;
  });
  await page.mouse.move(x, y);
  await page.mouse.wheel(0, 400);
  await page.waitForFunction(
    () => window.scrollY > 0 || document.getElementById("rail").scrollTop > 0,
    undefined,
    { timeout: 3000 },
  ).catch(() => {});
  await page.waitForTimeout(150);
  const [window_, list] = await tops(page);
  seen.scrolled[name] = { page: window_ > 0, list: list > 0 };
}

/** What is wider than the window. The page clips it, so its scroll width would not show it. */
const sideways = (page) =>
  page.evaluate(() => {
    const wide = document.documentElement.clientWidth + 1;
    const cut = (el) => {
      for (let up = el.parentElement; up && up !== document.body; up = up.parentElement) {
        if (getComputedStyle(up).overflowX !== "visible") return true;
      }
      return false;
    };
    return [...document.body.querySelectorAll("*")]
      .filter((el) => el.checkVisibility() && el.getBoundingClientRect().right > wide && !cut(el))
      .map((el) => `${el.tagName}.${el.getAttribute("class") ?? ""}`);
  });

const SCREENS = [
  "", "listing/1", "applications", "saved", "add", "privacy", "opt-out", "profile",
  ...["about", "education", "experience", "projects", "skills", "import", "preferences", "keys", "data"]
    .map((name) => `profile/${name}`),
];

/** The Resume tab of a role that has drafts: the longest screen, and the narrowest boxes. */
async function resumeOnAPhone(browser) {
  const page = await open(browser, 375, 760);
  await page.goto(`${origin}/#/listing/1`);
  await page.getByRole("tab", { name: "Drafts & resume" }).click();
  await page.locator(".resume-form").waitFor();
  const wide = await sideways(page);
  if (wide.length) seen.problems.push(`Resume on a phone is too wide: ${wide}`);
  seen.resume = await page.locator(".resume-form").getByLabel("Awards").inputValue();
  await page.close();
}

async function everyScreen(browser, width, height, theme) {
  const page = await open(browser, width, height, theme);
  for (const screen of SCREENS) {
    await page.goto(`${origin}/#/${screen}`);
    await waitMainReady(page).catch(() =>
      seen.problems.push(`${screen} did not finish loading at ${width} ${theme}`),
    );
    const wide = await sideways(page);
    const now = await page.evaluate(() => document.documentElement.dataset.theme);
    const place = `${screen || "home"} ${width} ${theme}`;
    if (wide.length) seen.problems.push(`${place} is too wide: ${wide}`);
    if (now !== theme) seen.problems.push(`${place} is ${now}`);
    seen.screens += 1;
  }
  await page.close();
}

async function scrolling(browser, width, height) {
  const page = await open(browser, width, height);
  await page.goto(`${origin}/#/`);
  await page.locator(".jobs li").first().waitFor();
  if (width < 600) await wheel(page, `${width} list`, width / 2, height / 2);
  await jobOpen(page).first().click();
  await page.locator(".listing-head").waitFor();
  await page.locator(".editor").waitFor({ state: "attached" });
  const box = await page.locator("#main").boundingBox();
  await wheel(page, `${width} page`, box.x + box.width / 2, height / 2);
  await wheel(page, `${width} margin`, 2, height / 2);
  if (width > 600) {
    const rail = await page.locator("#rail").boundingBox();
    await wheel(page, `${width} list`, rail.x + rail.width / 2, height / 2);
    // At its end the list hands the wheel on to the page. The wheel is turned all the way: a jump
    // to the end by script leaves part of a pixel, and that swallows the next turn.
    const left = () =>
      page.evaluate(() => {
        const rail = document.getElementById("rail");
        return rail.scrollHeight - rail.clientHeight - rail.scrollTop;
      });
    for (let turn = 0; turn < 60 && (await left()) > 1; turn += 1) {
      await page.mouse.wheel(0, 120);
      await page.waitForTimeout(40);
    }
    await page.waitForTimeout(500); // A new turn, not the rest of the last one.
    for (let turn = 0; turn < 3; turn += 1) {
      await page.mouse.wheel(0, 120);
      await page.waitForTimeout(40);
    }
    await page.waitForTimeout(300);
    seen.scrolled[`${width} list at its end`] = { page: (await tops(page))[0] > 0 };
  }
  await page.close();
}

/** Add keys in the page, then find people for a role. The page and the server stay as they are. */
async function keyThenResearch(browser) {
  const page = await open(browser, 1440, 900);
  await page.goto(`${origin}/#/`);
  await page.evaluate(() => (window.sameVisit = true));
  await jobOpen(page).first().click();
  await page.getByRole("button", { name: "Find contacts" }).click();
  const refused = page.locator(".notice.problem").filter({ hasText: "Anthropic key" });
  await refused.waitFor();
  seen.withoutKeys = await refused.innerText();
  // The browser notes the refusal itself. Anything else noted so far is a problem.
  seen.problems = seen.problems.filter((text) => !/status of 503/.test(text));
  await page.getByRole("link", { name: "Open Keys" }).click();
  const card = page.locator(".key-card").filter({ hasText: "Anthropic key" });
  await card.getByLabel("Key", { exact: true }).fill(key);
  await card.getByRole("button", { name: "Add key" }).click();
  await card.getByText("Set here").waitFor();
  await page.getByRole("button", { name: "Create key" }).click();
  await page.getByText("Key created.").waitFor();
  seen.keyLeftInPage = (await page.content()).includes(key);
  await page.goto(`${origin}/#/`);
  await page.locator(".jobs li").first().waitFor();
  await jobOpen(page).first().click();
  await page.getByRole("button", { name: "Find contacts" }).click();
  await page.getByRole("heading", { name: person }).first().waitFor();
  seen.found = true;
  seen.row = await page.locator(".jobs li").first().innerText();
  seen.sameVisit = await page.evaluate(() => window.sameVisit === true);
  await page.close();
}

/** Choose a second service for writing, add its key where the page says, and write with it. */
async function writeWithAnother(browser) {
  const page = await open(browser, 1440, 900);
  await page.goto(`${origin}/#/profile/keys`);
  await page.getByLabel("For writing and reading").selectOption({ label: "OpenAI" });
  await page.getByRole("button", { name: "Save choice" }).click();
  await page.getByText("Saved. It is used").waitFor();
  const warned = await page.locator(".service-notes").innerText();
  await page.getByRole("button", { name: "Add the OpenAI key" }).click();
  const keyField = await page.evaluate(() => document.activeElement.type);
  await page.keyboard.type(writingKey);
  await page.keyboard.press("Enter");
  const card = page.locator(".key-card").filter({ hasText: "OpenAI key" });
  await card.getByText("Set here").waitFor();
  const keyLeftInPage = (await page.content()).includes(writingKey);
  await page.goto(`${origin}/#/listing/1`);
  await page.getByRole("button", { name: `Draft an email to ${person}` }).click();
  const subject = await page.getByLabel("Subject").inputValue();
  const body = await page.getByRole("textbox", { name: "Email", exact: true }).inputValue();
  seen.written = { warned, keyField, keyLeftInPage, subject, body };
  await page.close();
}

/** The role page on a phone: the way to the stages, and the map inside its card. */
async function roleOnAPhone(browser) {
  const page = await open(browser, 375, 760);
  await page.goto(`${origin}/#/listing/1`);
  await page.getByRole("tab", { name: "People & proof" }).click();
  await page.getByRole("heading", { name: person }).first().waitFor();
  await page.getByRole("button", { name: "Stage: Not applied" }).click();
  const stage = await page.evaluate(() => {
    const box = document.activeElement.getBoundingClientRect();
    return [document.activeElement.getAttribute("role"), box.top >= 0 && box.bottom <= innerHeight];
  });
  await page.locator("details.map summary").click();
  const outside = await page.evaluate(() => {
    const edge = document.querySelector("details.map").getBoundingClientRect().right;
    return [...document.querySelectorAll(".mind-map *")]
      .filter((el) => el.getBoundingClientRect().right > edge)
      .map((el) => `${el.tagName}.${el.getAttribute("class")}`);
  });
  const quote = await page.locator(".cards blockquote").first().evaluate((el) => [
    getComputedStyle(el, "::before").content,
    el.textContent,
    getComputedStyle(el, "::after").content,
  ]);
  // The tabs stay in reach far down a part. The next part then starts at its top, below the tabs.
  await page.getByRole("tab", { name: "Overview & fit" }).click();
  await page.evaluate(() => scrollTo(0, document.body.scrollHeight));
  await page.getByRole("tab", { name: "People & proof" }).click();
  const below = (selector) => page.evaluate((part) => {
    const [bar, box] = [".role-tabs", part].map((s) => document.querySelector(s).getBoundingClientRect());
    return box.top >= bar.bottom - 1 && box.top < innerHeight / 2;
  }, selector);
  const nextPart = await below(".lane-people");
  await page.getByRole("button", { name: `Write to ${person}` }).first().click();
  await page.waitForTimeout(600);
  const low = await page.locator("main button").evaluateAll((all) =>
    all.filter((el) => el.checkVisibility() && el.getBoundingClientRect().height < 43.5).map((el) => el.textContent.trim()),
  );
  seen.role = { stage, outside, quote, nextPart, drafts: await below(".drafts"), low };
  await page.close();
}

/** On a phone, going back from a role returns to the same place in the list. */
async function backOnAPhone(browser) {
  const page = await open(browser, 375, 760);
  await page.goto(`${origin}/#/`);
  const role = jobOpen(page).nth(9);
  await role.scrollIntoViewIfNeeded();
  await page.evaluate(() => window.scrollBy(0, 120));
  const [before] = await tops(page);
  await role.click();
  await page.locator(".listing-head").waitFor();
  const [onRole] = await tops(page);
  await page.goBack();
  await page.locator(".jobs li").first().waitFor();
  const [back] = await tops(page);
  await role.click();
  await page.locator(".listing-head").waitFor();
  await page.getByRole("link", { name: "Back to jobs" }).click();
  await page.locator(".jobs li").first().waitFor();
  const [link] = await tops(page);
  seen.phone = { before, onRole, back, link };
  await page.close();
}

/** The logo of the first role, once Medici has it, and how many others got one. */
async function logos(browser) {
  const page = await open(browser, 1440, 900);
  await page.goto(`${origin}/#/`);
  const image = page.locator(".jobs li").first().locator(".company-logo img");
  await image.waitFor();
  seen.logo = {
    src: await image.getAttribute("src"),
    drawn: await image.evaluate((el) => el.complete && el.naturalWidth > 0),
    others: (await page.locator(".jobs li .company-logo img").count()) - 1,
  };
  await page.close();
}

/** A small logo keeps its size, in the middle of its badge: its sides, and whether it is centred on white. */
async function smallLogo(browser) {
  const measure = async (badge) => {
    await badge.locator("img").waitFor();
    return badge.evaluate((el) => {
      const [box, img] = [el, el.querySelector("img")].map((part) => part.getBoundingClientRect());
      const off = (a, b, c, d) => Math.abs((a + b) / 2 - (c + d) / 2) < 1;
      const middle = off(box.left, box.right, img.left, img.right) && off(box.top, box.bottom, img.top, img.bottom);
      const white = getComputedStyle(el).backgroundColor === "rgb(255, 255, 255)";
      return [Math.round(img.width), Math.round(img.height), middle && white];
    });
  };
  seen.small = {};
  for (const [name, width, theme] of [["list", 1440, "light"], ["phone", 375, "dark"]]) {
    const page = await open(browser, width, 800, theme);
    await page.goto(`${origin}/#/`);
    seen.small[name] = await measure(page.locator(".jobs li").nth(1).locator(".company-logo"));
    if (name === "list") {
      await jobOpen(page).nth(1).click();
      seen.small.role = await measure(page.locator(".listing-head .company-logo"));
    }
    await page.close();
  }
}

/** The phone layout: what is in reach, what shows only an icon, and what an open role hides. */
async function phoneLayout(browser) {
  seen.layout = {};
  for (const width of [320, 375, 430]) {
    const page = await open(browser, width, 760);
    await page.goto(`${origin}/#/`);
    await page.locator(".jobs li").first().waitFor();
    // A word may be there for a screen reader, but it must take no room.
    const words = () =>
      page.evaluate(() =>
        [...document.querySelectorAll(".nav-rail nav .word, #theme .word, #nav-paste .word, .feed-tabs .word, .role-tab .word, .bookmark-btn .word")]
          .filter((el) => el.checkVisibility() && el.getBoundingClientRect().width > 1)
          .map((el) => el.textContent),
      );
    const places = await page.evaluate(() =>
      [...document.querySelectorAll(".nav-rail nav a")].filter((el) => {
        const box = el.getBoundingClientRect();
        return box.left >= 0 && box.right <= innerWidth && box.bottom <= innerHeight && box.top > innerHeight / 2;
      }).length,
    );
    const overlapping = await page.evaluate(() => {
      const row = document.querySelector(".jobs li .job-fresh");
      const [left, tag] = [row.firstChild, row.querySelector(".tag")];
      if (!tag) return false;
      const range = document.createRange();
      range.selectNode(left);
      return range.getBoundingClientRect().right > tag.getBoundingClientRect().left - 2;
    });
    const listWords = await words();
    // Text beside the icon that is not in a .word, such as a count, would stay on the screen.
    await page.locator(".filters-button").click(); // Shows every field.
    // The fields too: a rem is 14px here, so 2.75rem is too low.
    const low = await page.locator("input:not([type=checkbox]), select").evaluateAll((fields) =>
      fields.filter((el) => el.checkVisibility() && el.getBoundingClientRect().height < 44).length,
    );
    await page.locator(".filters-button").click();
    const tabs = await page.locator(".feed-tabs .pill").evaluateAll((pills) =>
      pills.flatMap((pill) => [...pill.childNodes].filter((node) => node.nodeType === 3).map((node) => node.data)).join(""),
    );
    const named = [];
    for (const name of [/^Jobs/, /^Tracker/, "Saved people", "Profile", "Privacy"]) {
      named.push(await page.getByRole("link", { name }).first().isVisible());
    }
    const listWide = await sideways(page);
    const search = page.locator(".board-toolbar");
    const above = await search.isVisible();
    await jobOpen(page).first().click();
    await page.locator(".listing-head").waitFor();
    for (const name of ["Overview & fit", "People & proof", "Drafts & resume"]) {
      named.push(await page.getByRole("tab", { name }).isVisible());
    }
    seen.layout[width] = {
      places,
      tabs,
      low,
      words: [...listWords, ...(await words())],
      named: named.every(Boolean),
      search: [above, await search.isVisible()],
      overlapping,
      wide: [listWide, await sideways(page)],
      // Room in the role's header that nothing uses, in pixels: a stacked block was once measured as if it wrapped.
      save: Math.round((await page.locator(".listing-head .bookmark-btn").boundingBox()).width),
      empty: await page.locator(".listing-head .tally").evaluate((el) => {
        const boxes = [...el.children].map((child) => child.getBoundingClientRect());
        const used = Math.max(...boxes.map((box) => box.bottom)) - Math.min(...boxes.map((box) => box.top));
        return Math.round(el.getBoundingClientRect().height - used);
      }),
    };
    await page.close();
  }
}

/** A draft that could not be saved is not dropped by a click on another role. */
async function failedSave(browser) {
  const page = await open(browser, 1440, 900);
  const asked = [];
  let answer = false;
  let answered; // The page moves on before this is done, and must not be closed until it is.
  page.on("dialog", (dialog) => {
    asked.push(dialog.message());
    answered = answer ? dialog.accept() : dialog.dismiss();
    return answered;
  });
  await page.goto(`${origin}/#/listing/1`);
  const awards = page.locator(".resume-form").getByLabel("Awards");
  await awards.waitFor();
  await page.route("**/drafts/resume", (route) =>
    route.request().method() === "PUT"
      ? route.fulfill({ status: 500, json: { error: { code: "x", message: "Not now." } } })
      : route.continue(),
  );
  await awards.fill("Typed and not saved");
  await page.waitForResponse((response) => response.status() === 500);
  await page.waitForTimeout(100);
  const other = jobOpen(page).nth(1);
  const clickAndAnswer = async () => {
    const question = page.waitForEvent("dialog");
    await other.click();
    await question;
    await answered;
  };
  await clickAndAnswer();
  // The page puts the address back after the answer.
  await page.waitForFunction(() => location.hash === "#/listing/1", null, { timeout: 5000 }).catch(() => {});
  const stayed = { at: await page.evaluate(() => location.hash), text: await awards.inputValue().catch(() => null) };
  answer = true;
  await clickAndAnswer(); // The address changes before the question, so it is no sign of an answer.
  await page.waitForFunction(() => location.hash !== "#/listing/1");
  seen.failedSave = { asked, ...stayed };
  await page.close();
  // The browser notes the refusals made here itself, sometimes late: so after the page has closed.
  seen.problems = seen.problems.filter((text) => !/status of 500/.test(text));
}

/** The number of roles, the theme and a wrong address, as the frame shows them. */
async function frame(browser) {
  const page = await open(browser, 1440, 900);
  await page.goto(`${origin}/#/saved`);
  await page.getByRole("heading", { name: "Saved people" }).waitFor();
  await page.evaluate(() => (location.hash = "#/nowhere"));
  await page.locator(".listing-head").waitFor(); // The board opens its first role by itself.
  const wrong = await page.evaluate(() => location.hash);
  await page.goBack();
  const back = await page.evaluate(() => location.hash);
  await page.goto(`${origin}/#/`);
  await page.locator(".jobs li .bookmark-btn").first().click();
  const tracked = await page.locator("#applications-link").innerText();
  await page.goto(`${origin}/#/profile/preferences`);
  const theme = page.getByLabel("Theme", { exact: true });
  await theme.waitFor();
  await page.locator("#theme").click();
  const themes = [await theme.inputValue(), await page.evaluate(() => document.documentElement.dataset.theme)];
  const chip = {};
  for (const width of [375, 768, 1024, 1280, 1440]) {
    await page.setViewportSize({ width, height: 800 });
    chip[width] = [
      await page.locator(".local-chip").isVisible(),
      (await sideways(page)).length === 0,
    ];
  }
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto(`${origin}/#/`);
  await page.locator(".jobs li").first().waitFor();
  const small = await page.evaluate(() =>
    [...document.querySelectorAll(
      ".nav-rail a, .nav-rail button, .rail button, .rail summary, .rail select, .job-open, .job .bookmark-btn",
    )]
      .filter((el) => el.checkVisibility() && el.getBoundingClientRect().height < 40)
      .map((el) => `${el.tagName}.${el.className} ${el.textContent.trim()}`),
  );
  const thin = await page.evaluate(() =>
    [...document.querySelectorAll(".job-open")]
      .filter((el) => el.checkVisibility() && el.getBoundingClientRect().height < 24)
      .map((el) => el.textContent.trim()),
  );
  seen.frame = { wrong, back, tracked, themes, chip, small, thin };
  await page.close();
}

/** In dark, the edge of a role card before and under the pointer. */
async function darkHover(browser) {
  const page = await open(browser, 1440, 900, "dark");
  await page.goto(`${origin}/#/`);
  const card = page.locator(".jobs li.job").first();
  await card.waitFor();
  const edge = () => card.evaluate((el) => getComputedStyle(el).borderTopColor);
  await page.mouse.move(2, 2);
  const before = await edge();
  await card.hover();
  await page.waitForTimeout(400);
  const accent = await card.evaluate((el) => {
    const probe = document.createElement("i");
    probe.className = "tag accent";
    el.append(probe);
    const color = getComputedStyle(probe).color;
    probe.remove();
    return color;
  });
  seen.hover = { before, after: await edge(), accent };
  await page.close();
}

/** Add a job, then follow it on the board. */
async function board(browser) {
  const page = await open(browser, 1440, 900);
  const asked = [];
  page.on("dialog", (dialog) => {
    asked.push(dialog.message());
    dialog.dismiss();
  });
  await page.goto(`${origin}/#/add`);
  await page.getByLabel("Link to the posting").fill("https://jobs.example.test/added");
  await page.getByLabel("Company").fill("Oakmoss Labs");
  await page.getByLabel("Job title").fill("Added co-op");
  await page.getByRole("button", { name: "Add this job" }).click();
  await page.getByRole("heading", { name: "Added co-op" }).first().waitFor();
  await page.getByRole("radio", { name: "Applied", exact: true }).click();
  await page.goto(`${origin}/#/applications`);
  const picker = page.getByLabel("Stage for Added co-op");
  await picker.selectOption("interviewing");
  const focus = await page.evaluate(() => document.activeElement.getAttribute("aria-label"));
  const columns = {};
  for (const width of [1440, 1024, 375]) {
    await page.setViewportSize({ width, height: 900 });
    columns[width] = await page.evaluate(
      () => getComputedStyle(document.querySelector(".board")).gridTemplateColumns.split(" ").length,
    );
  }
  seen.board = { asked, focus, columns };
  await page.close();
}

async function oldLink(browser) {
  const page = await open(browser, 1440, 900);
  await page.goto(`${origin}/#/facts`);
  await page.getByRole("heading", { name: "Ready for" }).waitFor();
  const tab = () => page.locator('.nav-rail nav [aria-current="page"]').innerText();
  seen.oldLink = { title: await page.title(), tab: await tab(), at: new URL(page.url()).hash };
  await page.goto(`${origin}/#/profile/skills`);
  await page.getByRole("heading", { name: "Skills", exact: true }).waitFor();
  seen.section = { title: await page.title(), tab: await tab() };
  await page.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    await keyThenResearch(browser);
    await writeWithAnother(browser);
    await logos(browser);
    await smallLogo(browser);
    await phoneLayout(browser);
    await failedSave(browser);
    await frame(browser);
    await darkHover(browser);
    await board(browser);
    await oldLink(browser);
    for (const [width, height] of [[1440, 900], [1024, 768], [375, 760]]) {
      await scrolling(browser, width, height);
    }
    await roleOnAPhone(browser);
    await backOnAPhone(browser);
    await resumeOnAPhone(browser);
    for (const theme of ["light", "dark"]) {
      await everyScreen(browser, 1440, 900, theme);
      await everyScreen(browser, 375, 760, theme);
    }
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify(seen));
})().catch((error) => {
  console.error(`${error.message}\nseen so far: ${JSON.stringify(seen)}`);
  process.exit(1);
});
