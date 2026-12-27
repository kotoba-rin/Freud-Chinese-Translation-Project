"use strict";

// With Playwright and Chromium installed, serve book/ and run:
// node .github/tests/test_ebook.js http://127.0.0.1:8000/
const assert = require("node:assert/strict");
const { chromium } = require("playwright");

const root = new URL(process.argv[2] || "http://127.0.0.1:8000/");
const work = new URL("texts/12_GW-XII_1917-1920/translation/07-Das-Unheimliche-1919.html", root);
const supplement = new URL("supplement/19_GW-Nachtragsband_1885-1938/translation/" +
  "01-Bericht-über-die-Studienreise-nach-Paris-und-Berlin-1886.html", root);

async function test(page) {
  const button = name => page.getByRole("button", { name, exact: true });
  const main = page.locator("main");
  const footer = page.locator(".freud-ebook-pages");
  const number = footer.locator("input");
  const summary = main.locator(".original-block summary").first();
  const id = main.locator(".paragraph-id").first();
  const background = () => page.evaluate(() => getComputedStyle(document.documentElement).backgroundColor);
  const at = anchor => page.waitForFunction(anchor => {
    const node = document.getElementById(anchor);
    const box = document.querySelector("main").getBoundingClientRect();
    // Empty continuation anchors sit immediately before the text of the note.
    const target = node.matches("a:empty") ? node.parentElement : node;
    return Array.from(target.getClientRects()).some(r =>
      r.left < box.right && r.right > box.left && r.bottom > 0 && r.top < innerHeight);
  }, anchor);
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
  await button("设置").click();
  await button("增大字号").click();
  await page.getByRole("radio", { name: "上下滑动" }).check();
  assert(await number.isHidden());
  assert.match(await footer.innerText(), /\d+%/);
  await page.getByRole("radio", { name: "左右换页" }).check();
  assert(await number.isVisible());
  await page.keyboard.press("Escape");

  // The first pages precede many hidden note sections. A bookmark must not
  // skip to a distant visible paragraph when a midpoint is a hidden note.
  await button("展开阅读工具").click();
  await page.locator('[data-freud-toggle="notes"]').uncheck();
  await button("收起阅读工具").click();
  await number.fill("3");
  await number.press("Enter");
  assert.equal(await number.inputValue(), "3");
  await page.reload();
  assert(await footer.isHidden());
  assert.equal(await number.inputValue(), "3");
  assert.equal(await main.evaluate(el => getComputedStyle(el).fontSize), "22px");
  assert(await page.locator("#freud-12-07-0092").isHidden());

  await page.goto(work.href + "#freud-12-07-0092");
  await at("freud-12-07-0092");
  // Hiding the note we landed on should leave us at the following paragraph.
  await page.keyboard.press("Escape");
  await button("展开阅读工具").click();
  await page.locator('[data-freud-toggle="notes"]').uncheck();
  await button("收起阅读工具").click();
  await at("freud-12-07-0004");
  await page.goto(work.href + "#freud-12-07-0098");
  await at("freud-12-07-0098");
  await page.goto(work.href.replace("/translation/", "/original/"));
  assert(await main.locator(".original-block").first().isVisible());
  assert(await main.locator(".translation-block").first().isHidden());
  assert(await page.locator("#freud-12-07-0092").isHidden(), "Links must not change saved preferences");
  await page.keyboard.press("Escape");
  await button("退出电子书模式").click();
  assert.equal(await background(), originalBackground);
  assert(await id.isVisible());
  assert.match(await summary.innerText(), /freud-12-07-0001/);

  await button("电子书模式").click();
  await page.goto(supplement.href + "#freud-nb-01-0002");
  await at("freud-nb-01-0002");
  assert(await id.isHidden());
  assert.equal(await main.locator(".original-block").count(), 0);
  assert.equal(await page.locator('[data-freud-toggle="original"], [data-freud-toggle="translation"]').count(), 0);
  assert.equal(await page.evaluate(() => localStorage.getItem("lacan-ebook")), null);
}

async function run() {
  const browser = await chromium.launch({ headless: process.env.HEADED !== "1" });
  try {
    const page = await browser.newPage({ colorScheme: "dark", viewport: { width: 320, height: 568 } });
    page.setDefaultTimeout(10000);
    await test(page);
    console.log("Freud e-book browser checks passed");
  } finally {
    await browser.close();
  }
}

run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
