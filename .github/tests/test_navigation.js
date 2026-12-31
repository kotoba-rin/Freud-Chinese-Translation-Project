"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const core = require("../../theme/nav-search-core.js");
const root = path.resolve(process.argv[2] || "book");
const index = JSON.parse(fs.readFileSync(path.join(root, "navigation-index.json"), "utf8"));
const search = query => core.searchEntries(index, query);
const directTargets = query => search(query).filter(entry => entry.direct);

const uncanny = search("诡异");
assert.deepEqual(uncanny.slice(0, 2).map(entry => entry.kind), ["translation", "original"]);
assert(uncanny.some(entry => entry.kind === "card"));
assert.equal(search("Das Unheimliche")[0].kind, "original");
assert.equal(search("Traumdeutung")[0].prefix, "freud-02-01");
assert.equal(search("摩西与一神教")[0].prefix, "freud-16-07");
assert.equal(search("全集术语表")[0].href, "术语表/index.html");
assert.equal(search("GW XII 第 7 篇")[0].title, "诡异");
assert.equal(search("第十二卷")[0].href, "texts/gw-12.html");
assert.equal(search("GW III")[0].href, "texts/gw-02.html");
assert(search("GW I").every(entry => entry.volume === "01"));
assert.deepEqual(search("补遗卷 44").map(entry => entry.kind), ["translation", "original"]);
assert(search("补遗卷 44").every(entry => entry.prefix === "freud-nb-44"));
assert.equal(search("Studienreise nach Paris")[0].prefix, "freud-nb-01");
assert.equal(search("Studienreise nach Paris")[0].kind, "original");
assert.equal(core.normalize("Ätiologie · Unbewußte"), "atiologieunbewusste");
assert.equal(search("GW XII Uber die Psychogenese")[0].prefix, "freud-12-08");
const direct = directTargets("Freud–12–7–3");
assert.deepEqual(direct.map(entry => entry.kind), ["translation", "original"]);
assert(direct[0].href.endsWith("/translation/07-Das-Unheimliche-1919.html#freud-12-07-0003"));
assert.deepEqual(directTargets("freud-nb-1-1").map(entry => entry.kind), ["translation", "original"]);
assert.equal(directTargets("gw-ed-1-1").length, 2);
assert.equal(directTargets("gw-bib-1-1").length, 2);
assert.deepEqual(search("freud-12-07-9999"), []);
const sparse = { entries: [{ prefix: "freud-nb-01", ranges: [[1, 2], [4, 5]] }] };
assert.deepEqual(core.searchEntries(sparse, "freud-nb-01-0003"), []);
assert.deepEqual(search(""), []);

assert.equal(search("知识库")[0].href, "知识库/index.html");
const denial = search("否定怎样让人知悉被压抑物")[0];
assert.equal(denial.kind, "card");
assert(search("Verneinung").includes(denial));
assert.equal(search("Verneinung")[0].kind, "original");
assert(search("概念/判断").includes(denial));
assert(search("无意识与压抑").includes(denial));
assert(search("GW XIV 否定").includes(denial));
assert(!search("GW XII 否定").includes(denial));
assert(search("GW III Bahnung").some(entry => entry.kind === "card"));
assert(search("Sachvorstellung")[0].title.includes("物表象"));
const cited = search("freud-14-2-3");
assert.deepEqual(cited.filter(entry => entry.direct).map(entry => entry.kind), ["translation", "original"]);
assert(cited.slice(2).includes(denial));
assert(!denial.direct && !denial.href.includes("#"));
const manuscript = search("freud-nb-33-0026");
assert.deepEqual(manuscript.slice(0, 2).map(entry => entry.kind), ["translation", "original"]);
assert(manuscript.slice(2).some(entry => entry.kind === "card"));
assert(search("gw-bib-08-0286").some(entry => entry.kind === "card"));

// Match the index against rendered anchors, not just the min/max of each chapter.
const paths = new Set();
let count = 0;
for (const entry of index.entries) {
  assert(!paths.has(entry.href), "Duplicate target " + entry.href);
  paths.add(entry.href);
  const html = fs.readFileSync(path.join(root, entry.href), "utf8");
  if (entry.kind === "card") {
    assert(entry.sources.length > 0, "No citations in " + entry.href);
    for (const source of entry.sources) {
      const matches = core.searchEntries(index, source, Infinity);
      assert(matches[0].direct && matches.includes(entry), "Missing reference to " + source);
    }
  }
  if (!entry.prefix) continue;
  const ids = new Set([...html.matchAll(/\sid="([^"]+)"/g)].map(match => match[1]));
  for (const [start, end] of entry.ranges) {
    for (let n = start; n <= end; ++n) {
      const id = entry.prefix + "-" + String(n).padStart(4, "0");
      assert(ids.has(id), "Missing " + entry.href + "#" + id);
      count++;
    }
  }
}
console.log("Navigation verified for " + paths.size + " pages and " + count + " paragraph targets");
