"use strict";

// With Playwright and Chromium installed, serve book/ and run:
// node .github/tests/test_ebook.js http://127.0.0.1:8000/
// Append --webkit-cards to run navigation and settings checks in WebKit instead.
const assert = require("node:assert/strict");
const { chromium, webkit } = require("playwright");

const root = new URL(process.argv[2] || "http://127.0.0.1:8000/");
const work = new URL("texts/12_GW-XII_1917-1920/translation/07-Das-Unheimliche-1919.html", root);
const supplement = new URL("supplement/19_GW-Nachtragsband_1885-1938/translation/" +
  "01-Bericht-über-die-Studienreise-nach-Paris-und-Berlin-1886.html", root);

function inView(page, anchor) {
  return page.waitForFunction(anchor => {
    const node = document.getElementById(anchor);
    const box = document.querySelector("main").getBoundingClientRect();
    // Empty continuation anchors sit immediately before the text of the note.
    const target = node.matches("a:empty") ? node.parentElement : node;
    return Array.from(target.getClientRects()).some(r =>
      r.left < box.right && r.right > box.left && r.bottom > 0 && r.top < innerHeight);
  }, anchor);
}

async function test(page) {
  const button = name => page.getByRole("button", { name, exact: true });
  const settings = button("设置");
  const display = page.getByRole("group", { name: "阅读设置" }).getByRole("group", { name: "显示选项" });
  const original = display.getByRole("checkbox", { name: "原文" });
  const translation = display.getByRole("checkbox", { name: "译文" });
  const notes = display.getByRole("checkbox", { name: "注释" });
  const main = page.locator("main");
  const footer = page.locator(".freud-ebook-pages");
  const number = footer.locator("input");
  const summary = main.locator(".original-block summary").first();
  const id = main.locator(".paragraph-id").first();
  const background = () => page.evaluate(() => getComputedStyle(document.documentElement).backgroundColor);
  const clickText = async fraction => {
    const point = await main.evaluate((el, fraction) => {
      const box = el.getBoundingClientRect();
      const x = box.left + box.width * fraction;
      for (let y = innerHeight / 2; y < innerHeight - 50; y += 16) {
        const node = document.elementFromPoint(x, y);
        if (el.contains(node) && !node.closest("a, button, label, summary, input, img")) return { x, y };
      }
    }, fraction);
    assert(point, "Expected a non-interactive reading area");
    await page.mouse.click(point.x, point.y);
  };

  await page.goto(work.href.replace("/translation/", "/original/"));
  assert(await main.locator(".original-block").first().isVisible());
  assert(await main.locator(".translation-block").first().isHidden());
  await page.goto(work.href);
  const originalBackground = await background();
  const white = "rgb(255, 255, 255)";
  assert.notEqual(originalBackground, white);
  assert.match(await summary.innerText(), /freud-12-07-0001/);
  await button("电子书模式").click();
  assert.equal(await background(), white);
  assert(await id.isHidden());
  assert.equal(await summary.innerText(), "原文");
  assert.equal(await summary.getAttribute("data-language"), "DE");
  const citation = page.locator("#freud-12-07-0003 .gw-pages");
  assert(await citation.isVisible());
  assert.equal(await citation.innerText(), "GW XII, 229–230");
  assert(await footer.isHidden());
  await clickText(0.5);
  assert(await footer.isVisible());
  const exit = await button("退出电子书模式").boundingBox();
  assert(exit.x + exit.width <= page.viewportSize().width);
  await clickText(0.5);
  assert(await footer.isHidden());
  await clickText(0.9);
  assert.equal(await number.inputValue(), "2");
  await page.keyboard.press("Escape");
  await button("展开阅读工具").click();
  assert.equal(await page.locator(".freud-tool-panel-content [data-freud-toggle]").count(), 0);
  assert(await button("分享").isVisible());
  await settings.click();
  assert(await button("分享").isHidden());
  assert(await original.isChecked() && await translation.isChecked() && await notes.isChecked());
  await button("增大字号").click();
  await page.getByRole("radio", { name: "上下滑动" }).check();
  assert(await number.isHidden());
  assert.match(await footer.innerText(), /\d+%/);
  await original.uncheck();
  assert(await main.locator(".original-block").first().isHidden());
  await translation.uncheck();
  assert(await original.isChecked() && await main.locator(".translation-block").first().isHidden());
  await translation.check();
  assert.equal(await page.evaluate(() => localStorage.getItem("freud-ebook-flow")), "scroll");
  await page.getByRole("radio", { name: "左右换页" }).check();
  assert(await number.isVisible());

  // The first pages precede many hidden note sections. A bookmark must not
  // skip to a distant visible paragraph when a midpoint is a hidden note.
  await notes.uncheck();
  await page.keyboard.press("Escape");
  await number.fill("3");
  await number.press("Enter");
  assert.equal(await number.inputValue(), "3");
  await page.reload();
  assert(await footer.isHidden());
  assert.equal(await number.inputValue(), "3");
  assert.equal(await main.evaluate(el => getComputedStyle(el).fontSize), "22px");
  assert(await page.locator("#freud-12-07-0092").isHidden());

  await page.goto(work.href + "#freud-12-07-0092");
  await inView(page, "freud-12-07-0004");
  assert(await page.locator("#freud-12-07-0092").isHidden());
  await page.keyboard.press("Escape");
  await settings.click();
  assert(!await notes.isChecked());
  await notes.check();
  await settings.click();
  await inView(page, "freud-12-07-0092");
  // Hiding the note we landed on should leave us at the following paragraph.
  await settings.click();
  await notes.uncheck();
  await settings.click();
  await inView(page, "freud-12-07-0004");
  await page.goto(work.href + "#freud-12-07-0098");
  await inView(page, "freud-12-07-0049");
  assert(await page.locator("#freud-12-07-0098").isHidden());
  await page.goto(work.href.replace("/translation/", "/original/"));
  assert(await main.locator(".original-block").first().isVisible());
  assert(await main.locator(".translation-block").first().isVisible());
  assert(await page.locator("#freud-12-07-0092").isHidden(), "Links must not change saved preferences");
  await page.keyboard.press("Escape");
  await button("退出电子书模式").click();
  assert.equal(await background(), originalBackground);
  assert(await id.isVisible());
  assert.match(await summary.innerText(), /freud-12-07-0001/);
  await settings.click();
  assert(await original.isChecked() && await translation.isChecked() && !await notes.isChecked());
  await settings.click();

  await button("电子书模式").click();
  await page.goto(supplement.href + "#freud-nb-01-0002");
  await inView(page, "freud-nb-01-0002");
  assert(await id.isHidden());
  const report = main.locator("#freud-nb-01-0002");
  assert(await report.locator('.original-paragraph[lang="de"]').isVisible());
  assert(await report.locator(".translation-block").isVisible());
  assert(await main.locator(".witness-source").isVisible(), "Hiding notes must not hide provenance");
  assert.equal(await report.locator(".gw-pages").count(), 0);
  await page.goto(supplement.href.replace("/translation/", "/original/") + "#freud-nb-01-0002");
  await inView(page, "freud-nb-01-0002");
  assert(await report.locator('.original-paragraph[lang="de"]').isVisible());
  assert(await report.locator(".translation-block").isVisible());
  assert(await main.locator(".witness-source").isVisible());
  assert.equal(await page.evaluate(() => localStorage.getItem("lacan-ebook")), null);
}

// Adapted from Lacan's test_lacan_reading_progress.js (CC BY 4.0, see NOTICE.md).
async function testProgress(page) {
  const button = name => page.getByRole("button", { name, exact: true });
  const settings = button("设置");
  const clear = button("清除全书阅读进度");
  const paragraph = "freud-12-07-0025";
  const second = "freud-nb-01-0007";
  const goTo = id => page.locator("#" + id).evaluate(block => {
    window.scrollBy(0, block.getBoundingClientRect().top - 70);
  });
  const at = (tab, id) => tab.waitForFunction(id => {
    const rect = document.getElementById(id).getBoundingClientRect();
    return rect.top < 120 && rect.bottom > 55;
  }, id);
  const savedAt = id => page.waitForFunction(id => {
    const mark = localStorage.getItem("freud-ebook-position:" + location.pathname);
    return mark && JSON.parse(mark).id === id;
  }, id);
  const noProgress = () => page.evaluate(path => {
    return !Object.keys(localStorage).some(key => key.startsWith("freud-ebook-position:" + path));
  }, root.pathname);

  await page.goto(work.href);
  const toggle = await button("电子书模式").boundingBox();
  assert(toggle.x + toggle.width <= page.viewportSize().width);
  await settings.click();
  assert(await clear.isVisible());
  assert(await button("增大字号").isHidden());
  await page.keyboard.press("Escape");
  assert(await clear.isHidden());

  await goTo(paragraph);
  await savedAt(paragraph);
  await page.goto(supplement.href);
  assert.equal(await page.evaluate(() => scrollY), 0);
  await goTo(second);
  // Leave before the scroll timer fires. Both articles should resume independently.
  await page.goto(work.href + "?from=index");
  await at(page, paragraph);
  const other = await page.context().newPage();
  await other.goto(supplement.href);
  await at(other, second);

  // Follow a link, then read on. New text above the bookmark invalidates both
  // the old pixel offset and the fragment in the address bar.
  const revision = work.href + "?rev=1";
  await page.goto(revision + "#freud-12-07-0064");
  await at(page, "freud-12-07-0064");
  await goTo(paragraph);
  await savedAt(paragraph);
  await page.route(revision, async route => {
    const response = await route.fetch();
    const body = (await response.text()).replace("<main>", '<main><div id="revision" style="height:1200px"></div>');
    await route.fulfill({ response, body });
  }, { times: 1 });
  await settings.click();
  await Promise.all([page.waitForEvent("load"), button("更新本页内容").click()]);
  assert.equal(page.url(), revision);
  assert.equal(await page.locator("#revision").count(), 1);
  await at(page, paragraph);
  await savedAt(paragraph);
  assert(await other.evaluate(() => !!localStorage.getItem("freud-ebook-position:" + location.pathname)));

  const keep = {
    "freud-ebook-size": "22",
    "freud-toggle-notes": "false",
    ["lacan-ebook-position:" + work.pathname]: "other book",
  };
  if (root.pathname !== "/") {
    keep["freud-ebook-position:" + root.pathname.slice(0, -1) + "-other/index.html"] = "other site";
  }
  await page.evaluate(async keep => {
    for (const [key, value] of Object.entries(keep)) localStorage.setItem(key, value);
    if (window.caches) {
      const cache = await caches.open("page-content");
      await cache.put(location.href, new Response("cached article"));
    }
  }, keep);
  await settings.click();
  await clear.click();
  assert(await page.getByRole("status").filter({ hasText: "已清除" }).isVisible());
  assert(await noProgress());
  await at(page, paragraph);
  // Simulate a late image or MathJax reflow above the visible paragraph.
  // Chrome adjusts scrollY in both tabs without anyone reading on.
  const shifts = await Promise.all([page, other].map(tab => tab.evaluate(async () => {
    const before = scrollY;
    const spacer = document.createElement("div");
    spacer.style.height = "300px";
    document.querySelector("main").prepend(spacer);
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    return scrollY - before;
  })));
  assert(shifts.some(shift => shift > 0), "Expected scroll anchoring after the late layout change");
  await other.close();
  await page.reload();
  assert(await noProgress(), "An idle tab must not restore cleared progress");
  assert.equal(await page.evaluate(() => scrollY), 0);
  assert(await page.evaluate(keep => Object.entries(keep).every(([key, value]) =>
    localStorage.getItem(key) === value), keep));
  assert(await page.evaluate(async () => {
    if (!window.caches) return true;
    const response = await caches.match(location.href);
    return response && await response.text() === "cached article";
  }));

  await goTo(paragraph);
  await savedAt(paragraph);
  await settings.click();
  await clear.click();
  await page.keyboard.press("Escape");
  await page.mouse.wheel(0, 40);
  await savedAt(paragraph);
  await button("电子书模式").click();
  await page.reload();
  const number = page.getByLabel("跳至页码");
  await inView(page, paragraph);
  await page.keyboard.press("Escape");
  await settings.click();
  await clear.click();
  await button("增大字号").click();
  await page.reload();
  assert(await noProgress(), "Repagination must not restore cleared progress");
  assert.equal(await number.inputValue(), "1");
  await page.keyboard.press("PageDown");
  assert(!await noProgress(), "Turning a page should start saving again");
  await page.keyboard.press("Escape");
  await settings.click();
  await page.getByRole("radio", { name: "上下滑动" }).check();
  await clear.click();
  await button("增大字号").click();
  await page.reload();
  assert(await noProgress(), "Changing font size must not restore cleared progress");
  assert.equal(await page.evaluate(() => scrollY), 0);
}

// Adapted from Lacan's test_lacan_card_navigation.js (CC BY 4.0, see NOTICE.md).
async function openReader(page, entry, mode) {
  await page.evaluate(mode => {
    localStorage.setItem("freud-ebook", String(mode !== "ordinary"));
    localStorage.setItem("freud-ebook-flow", mode === "scroll" ? "scroll" : "pages");
  }, mode);
  await page.goto(entry);
  const active = await page.evaluate(() => {
    const classes = document.documentElement.classList;
    if (!classes.contains("freud-ink")) return "ordinary";
    return classes.contains("freud-ebook") ? "pages" : "scroll";
  });
  assert.equal(active, mode);
}

async function linkPosition(link) {
  return link.evaluate(async el => {
    // MathJax used to scroll to the old fragment after the reader restored the card.
    await document.fonts.ready;
    await window.MathJax?.startup?.promise;
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const box = document.querySelector("main").getBoundingClientRect();
    const rect = Array.from(el.getClientRects()).find(r =>
      r.right > box.left && r.left < box.right && r.bottom > 0 && r.top < innerHeight);
    return rect && { top: rect.top, page: document.querySelector(".freud-ebook-pages input").value };
  });
}

async function testCardNavigation(page) {
  const link = page.locator("#freud-12-07-0063 .knowledge-links a").first();
  const center = locator => locator.evaluate(el => el.scrollIntoView({ block: "center", inline: "center" }));

  await page.goto(work.href);
  for (const mode of ["ordinary", "scroll", "pages"]) {
    const entry = work.href + "?mode=" + mode + "#freud-12-07-0004";
    await openReader(page, entry, mode);
    await center(link);
    const before = await linkPosition(link);
    assert(before, mode + ": reach the card link");
    const card = await link.evaluate(el => el.href);
    await link.click();
    await page.waitForURL(card);

    // This tab's history and another tab's latest bookmark must remain independent.
    const other = await page.context().newPage();
    await other.goto(work.href + "#freud-12-07-0025");
    await inView(other, "freud-12-07-0025");
    await other.close();
    await page.goBack();
    assert.equal(page.url(), entry);
    const after = await linkPosition(link);
    assert(after && Math.abs(before.top - after.top) < 2, mode + ": restore the departure position");
    assert.equal(after.page, before.page);
    await page.waitForTimeout(250); // Past the scroll debounce.
    assert.equal(await page.evaluate(() =>
      JSON.parse(localStorage.getItem("freud-ebook-position:" + location.pathname)).id), "freud-12-07-0025");
    await page.goForward();
    await page.waitForURL(card);
    await page.goBack();
    assert(await linkPosition(link), mode + ": restore on repeated Back/Forward");

    // Clicking a source explicitly must follow that link, not the return position.
    await link.click();
    await page.waitForURL(card);
    const source = page.locator('main a[href*="/translation/"][href$="#freud-12-07-0020"]').first();
    await center(source);
    await source.click();
    await page.waitForURL(work.href + "#freud-12-07-0020");
    await inView(page, "freud-12-07-0020");
  }
}

async function testMobileCardNavigation(page) {
  // In Das Unheimliche the same card appears before and after a long dictionary entry.
  await page.goto(work.href);
  await page.evaluate(() => localStorage.setItem("freud-toggle-bilingual-original", "false"));
  for (const [mode, paragraph] of [
    ["ordinary", "0016"], ["scroll", "0016"], ["scroll", "0017"], ["pages", "0017"],
  ]) {
    const label = mode + " freud-12-07-" + paragraph;
    await page.setViewportSize({ width: 402, height: 780 });
    const entry = mode === "ordinary" ? work.href.replace("/translation/", "/original/") : work.href;
    await openReader(page, entry, mode);
    const link = page.locator("#freud-12-07-" + paragraph + " .knowledge-links a")
      .filter({ hasText: "经文出自谁的词条" });
    await link.evaluate((el, nearBottom) => {
      el.scrollIntoView({ block: "center", inline: "center" });
      if (nearBottom) window.scrollBy(0, el.getBoundingClientRect().bottom - innerHeight + 12);
    }, mode === "scroll" && paragraph === "0017");
    const before = await linkPosition(link);
    assert(before, label + ": reach the link");
    const card = await link.evaluate(el => el.href);
    await link.tap();
    await page.waitForURL(card);
    // Opening the card can expand the browser bars and shrink the reading area.
    await page.setViewportSize({ width: 402, height: 687 });
    await page.goBack();
    assert.equal(page.url(), entry);
    assert(await linkPosition(link), label + ": return to the tapped link after resize");

    // Back may load a new document under automation. Exercise cached Back too.
    const progress = await page.evaluate(() => {
      const saved = localStorage.getItem("freud-ebook-position:" + location.pathname);
      window.scrollTo(0, 0);
      document.querySelector("main").scrollLeft = 0;
      window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
      return saved;
    });
    await page.waitForTimeout(250); // Past the scroll debounce.
    const after = await linkPosition(link);
    assert(after, label + ": cached Back should restore the tapped link");
    if (paragraph === "0016") assert(Math.abs(before.top - after.top) <= 2, label + ": keep vertical position");
    if (mode === "scroll" && paragraph === "0017") {
      assert(before.top > 687, label + ": original position should fall outside the smaller viewport");
      assert(await link.evaluate(el => el.getBoundingClientRect().bottom <= innerHeight),
        label + ": fit the entire link above the browser bar");
    }
    assert.equal(await page.evaluate(() =>
      localStorage.getItem("freud-ebook-position:" + location.pathname)), progress, label + ": keep progress");
  }
}

async function testSeminarNavigation(page) {
  // The other book is deployed separately. Exercise the real outgoing links
  // even when this preview serves only Freud.
  await page.route("**/seminars/**", route => route.fulfill({ contentType: "text/html", body: "<main>课文</main>" }));
  await page.goto(work.href);
  if (!await page.locator(".seminar-links").count()) {
    console.log("No seminar index in this edition, skipping seminar navigation checks");
    return;
  }
  // Exercise a collapsed list even if the set of citing lessons changes.
  const list = page.locator("details.seminar-links:has(li:nth-child(4))").last();
  const summary = list.locator("summary");
  const link = list.locator("a").nth(1);
  const tappable = () => link.evaluate(el => {
    const r = el.getClientRects()[0];
    return !!r && el.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2));
  });
  for (const mode of ["ordinary", "scroll", "pages"]) {
    const entry = work.href + "?seminar=" + mode + "#freud-12-07-0004";
    await openReader(page, entry, mode);
    await linkPosition(summary);
    assert(!await list.evaluate(el => el.open));
    await summary.evaluate(el => el.scrollIntoView({ block: "center", inline: "center" }));
    assert(await linkPosition(summary));
    await summary.tap();
    await linkPosition(summary);
    await link.evaluate(el => el.scrollIntoView({ block: "center", inline: "center" }));
    const before = await linkPosition(link);
    assert(before && await tappable(), mode + ": reach the seminar link");
    const lesson = await link.evaluate(el => el.href);
    await link.tap();
    await page.waitForURL(lesson);
    await page.goBack();
    assert.equal(page.url(), entry);
    const after = await linkPosition(link);
    assert(after && await tappable(), mode + ": return to the chosen seminar link");
    assert.equal(after.page, before.page, mode + ": keep the same page on Back");
    assert(Math.abs(after.top - before.top) <= 2, mode + ": preserve the seminar link's position");

    // Simulate a cached return with the list closed. Reflow alone should
    // never reopen a list the reader subsequently closes.
    await list.evaluate(el => {
      el.open = false;
      window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
    });
    assert(await linkPosition(link) && await tappable(), mode + ": restore cached citation");
    await summary.evaluate(el => el.click());
    await page.evaluate(() => window.dispatchEvent(new Event("resize")));
    await linkPosition(summary);
    assert(!await list.evaluate(el => el.open), mode + ": keep a manually closed list closed");
  }
}

async function testReaderAssets(page) {
  const failed = [];
  page.on("pageerror", error => failed.push(error.message));
  page.on("response", response => {
    if (response.status() >= 400) failed.push(response.url());
  });
  await page.route("**/*", route => {
    if (route.request().url().startsWith(root.href)) return route.continue();
    failed.push(route.request().url());
    return route.abort();
  });
  await page.goto(new URL("texts/10_GW-X_1913-1917/translation/11-Triebe-und-Triebschicksale-1915.html", root).href);
  const result = await page.evaluate(async () => {
    await MathJax.startup.promise;
    await document.fonts.ready;
    return { math: MathJax.version, highlight: hljs.versionString, copy: typeof ClipboardJS };
  });
  assert.equal(result.math, "4.1.3");
  assert.equal(result.highlight, "11.13.0");
  assert.equal(result.copy, "function");
  assert(await page.locator("main mjx-container[display]").count() >= 2);
  assert.equal(await page.locator("mjx-merror, [data-mjx-error]").count(), 0);
  assert.deepEqual(failed, []);
}

async function notePoint(page, id) {
  await page.waitForURL("**#" + id);
  // Wait through the native fragment jump and the reader's realignment.
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const point = await page.waitForFunction(id => {
    const link = document.getElementById(id);
    const rect = link.getClientRects()[0];
    if (!rect) return;
    const x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
    if (link.contains(document.elementFromPoint(x, y))) return { x, y };
  }, id);
  const result = await point.jsonValue();
  await point.dispose();
  return result;
}

// In WebKit a late column of this long chapter could be completely blank
// even when every bounding box looked correct. Tap the actual rendered text.
async function testLongNoteNavigation(page) {
  await page.setViewportSize({ width: 390, height: 710 });
  await page.addInitScript(() => {
    localStorage.setItem("freud-ebook", "true");
    localStorage.setItem("freud-ebook-flow", "pages");
    localStorage.setItem("freud-ebook-size", "24");
  });
  const url = new URL("texts/02_GW-II-III_1900-1901/translation/01-Die-Traumdeutung-1900.html", root);
  await page.goto(url.href, { timeout: 90000 });
  const tap = async id => {
    const { x, y } = await notePoint(page, id);
    await page.touchscreen.tap(x, y);
  };
  for (const number of ["1858", "1859", "1861"]) {
    const ref = "zh-ref-freud-02-01-" + number;
    await page.evaluate(id => { location.hash = id; }, ref);
    await tap(ref);
    await tap("zh-note-freud-02-01-" + number);
    await notePoint(page, ref);
  }
}

async function testNavigationSettings(page) {
  const settings = page.getByRole("button", { name: "设置", exact: true });
  const display = name => page.locator('[data-freud-toggle="' + name + '"]');
  const original = work.href.replace("/translation/", "/original/");
  const preferences = () => page.evaluate(() => ({
    settings: Array.from(document.querySelectorAll("#freud-ebook-options input"), el => el.checked),
    classes: Array.from(document.documentElement.classList).filter(c => /^(hide-|freud-ink|freud-ebook$)/.test(c)).sort(),
    size: getComputedStyle(document.querySelector("main")).fontSize,
    stored: Object.fromEntries(Object.entries(localStorage).filter(([k]) => /^freud-(toggle-|ebook($|-flow|-size))/.test(k))),
  }));
  await page.goto(work.href);
  for (const mode of ["scroll", "pages", "ordinary"]) {
    for (const hide of ["original", "translation"]) {
      const show = hide === "original" ? "translation" : "original";
      const entry = (hide === "original" ? original : work.href) + "?mode=" + mode;
      await openReader(page, entry, mode);
      if (mode !== "ordinary") await page.keyboard.press("Escape");
      await settings.click();
      await display(show).check();
      await display(hide).uncheck();
      await display("notes").check();
      if (mode === "scroll" && hide === "original") await page.getByRole("button", { name: "增大字号" }).click();
      await settings.click();
      if (mode !== "ordinary") await page.keyboard.press("Escape");

      const before = await preferences();
      const jump = async (from, to, paragraph) => {
        const link = page.locator("#" + from);
        assert.equal(await link.getAttribute("href"), "#" + to);
        // Chromium's automation bounds can point at a different column.
        const point = await link.evaluate(async el => {
          const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
          await frame();
          const main = document.querySelector("main");
          if (document.documentElement.classList.contains("freud-ebook")) {
            const step = main.getBoundingClientRect().width + parseFloat(getComputedStyle(main).columnGap);
            const left = el.getClientRects()[0].left - main.getBoundingClientRect().left;
            main.scrollLeft += Math.floor((left + 1) / step) * step;
          } else el.scrollIntoView({ block: "center" });
          await frame();
          await frame();
          const rect = el.getClientRects()[0];
          const x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
          return el.contains(document.elementFromPoint(x, y)) && { x, y };
        });
        assert(point, mode + ": note link must be tappable at " + from);
        await page.mouse.click(point.x, point.y);
        await notePoint(page, to);
        assert.deepEqual(await preferences(), before, mode + ": link changed preferences with " + hide + " hidden");
        assert(await page.locator("#freud-12-07-" + paragraph + " ." + hide + "-block").isHidden());
      };
      // The paragraph citing note 3 spans many columns. Its second translator's
      // note is displayed after the numbered note, outside its owner.
      if (show === "translation") {
        const pair = "freud-12-07-0017-n-2";
        assert(await page.locator('[data-note-for="freud-12-07-0017"] #note-' + pair).count());
        await jump("ref-" + pair, "note-" + pair, "0017");
        await jump("note-" + pair, "ref-" + pair, "0017");
      }
      const lang = show === "translation" ? "zh-" : "orig-";
      for (const [owner, number] of [["0091", "0092"], ["0017", "0094"]]) {
        const note = lang + "note-freud-12-07-" + number;
        const ref = lang + "ref-freud-12-07-" + number;
        await jump(ref, note, number);
        await jump(note, ref, owner);
      }
      const note = lang + "note-freud-12-07-0094";
      await page.goBack();
      await notePoint(page, note);
      assert.deepEqual(await preferences(), before, "Back must keep preferences");
      await page.reload();
      await notePoint(page, note);
      assert.deepEqual(await preferences(), before, "Loading a deep link must keep preferences");

      const alternate = page.locator(".alternate-title a");
      const url = await alternate.evaluate(el => el.href);
      await alternate.evaluate(el => el.click());
      await page.waitForURL(url);
      assert.deepEqual(await preferences(), before, "Changing entries must keep explicit language settings");
    }

    // In the original entry the continuation ID belongs to the folded German
    // text. Follow the real search result twice, then traverse its history.
    if (mode !== "ordinary") await page.keyboard.press("Escape");
    await settings.click();
    await display("translation").check();
    await settings.click();
    const source = page.locator("#freud-12-07-0097 details.original-block");
    await source.locator("summary").evaluate(el => el.click());
    await source.locator("#freud-12-07-0098").waitFor({ state: "detached" });
    await page.goto(original + "#freud-12-07-0004");
    await inView(page, "freud-12-07-0004");
    const before = await preferences();
    const verifyContinuation = async () => {
      await page.waitForURL(original + "#freud-12-07-0098");
      await inView(page, "zh-freud-12-07-0098");
      assert(!await source.evaluate(el => el.open), mode + ": keep the German note folded");
      assert.deepEqual(await preferences(), before);
    };
    for (let visit = 0; visit < 2; visit++) {
      if (visit) {
        if (mode === "pages") await page.keyboard.press("Home");
        else await page.evaluate(() => window.scrollTo(0, 0));
        await inView(page, "freud-12-07-0001");
      }
      await page.evaluate(() => window.FreudNavigationSearch.open("freud-12-07-0098"));
      await page.locator('.freud-nav-results a[href*="/original/"][href$="#freud-12-07-0098"]').click();
      await verifyContinuation();
    }
    await page.goBack();
    await inView(page, "freud-12-07-0004");
    await page.goForward();
    await verifyContinuation();
    await source.locator("summary").evaluate(el => el.click());
    await source.locator("#freud-12-07-0098").waitFor({ state: "attached" });
  }

  // Browsers may cache both the old chapter and its form controls.
  await page.goto(new URL("06-Ein-Kind-wird-geschlagen-1919.html", work).href);
  await page.getByRole("button", { name: "电子书模式", exact: true }).click();
  await page.keyboard.press("Escape");
  await settings.click();
  await display("original").uncheck();
  await display("notes").uncheck();
  await page.getByRole("radio", { name: "上下滑动" }).check();
  await page.getByRole("button", { name: "增大字号" }).click();
  const latest = await preferences();
  await page.goBack();
  assert.deepEqual(await preferences(), latest, "Back must apply the new chapter's settings");
  await page.goForward();
  assert.deepEqual(await preferences(), latest, "Forward must keep the latest settings");
  await page.evaluate(() => {
    localStorage.setItem("freud-toggle-original", "true");
    localStorage.setItem("freud-toggle-notes", "true");
    localStorage.setItem("freud-ebook-flow", "pages");
    localStorage.setItem("freud-ebook-size", "26");
    window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
  });
  assert(await display("original").isChecked() && await display("notes").isChecked());
  assert(await page.locator('input[value="pages"]').isChecked());
  assert(await page.locator(".parallel-paragraph.note-block .original-block").first().isVisible());
  const restored = await preferences();
  assert(restored.classes.includes("freud-ebook") && !restored.classes.some(c => c.startsWith("hide-")));
  assert.equal(restored.size, "26px");
}

async function run() {
  const webkitCards = process.argv.includes("--webkit-cards");
  const browser = await (webkitCards ? webkit : chromium).launch({
    headless: process.env.HEADED !== "1",
    executablePath: webkitCards ? undefined : process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH || undefined,
  });
  try {
    const navigation = [testNavigationSettings, testCardNavigation, testMobileCardNavigation, testSeminarNavigation, testLongNoteNavigation];
    for (const check of webkitCards ? navigation : [test, testProgress, ...navigation, testReaderAssets]) {
      const mobile = check === testMobileCardNavigation || check === testSeminarNavigation || check === testLongNoteNavigation;
      const context = await browser.newContext({
        colorScheme: "dark", viewport: { width: 320, height: 568 },
        hasTouch: mobile, isMobile: mobile,
      });
      context.setDefaultTimeout(10000);
      await check(await context.newPage());
      await context.close();
    }
    console.log(webkitCards ? "WebKit reader settings and knowledge card navigation checks passed" :
      "Freud e-book, reading progress and knowledge card navigation checks passed");
  } finally {
    await browser.close();
  }
}

run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
