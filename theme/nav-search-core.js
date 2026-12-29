// Adapted from kotoba-rin/Lacan-Chinese-Translation-Project (CC BY 4.0).
// Match GW volumes, paired titles and actual paragraph ranges in the Freud edition.
(function (root) {
  "use strict";

  function normalize(value) {
    return String(value || "").normalize("NFKD").toLowerCase().replace(/ß/g, "ss")
      .replace(/[\p{M}\s\p{P}\p{S}]+/gu, "");
  }

  function canonicalSegmentId(value) {
    const clean = String(value).normalize("NFKC").trim().toLowerCase()
      .replace(/[‐‑‒–—−]/g, "-").replace(/\s+/g, "").replace(/^#/, "");
    const match = /^(freud-(?:\d{1,2}|nb)|gw-(?:ed|bib))-(\d{1,2})-(\d{1,4})$/.exec(clean);
    if (!match) return "";
    const series = match[1].replace(/^freud-(\d)$/, "freud-0$1");
    return series + "-" + match[2].padStart(2, "0") + "-" + match[3].padStart(4, "0");
  }

  function segmentResults(index, id) {
    const prefix = id.slice(0, -5);
    const number = Number(id.slice(-4));
    const paragraphs = index.entries
      .filter(entry => entry.prefix === prefix && entry.ranges.some(([a, b]) => a <= number && number <= b))
      .sort((a, b) => Number(a.kind === "original") - Number(b.kind === "original"))
      .map(entry => ({
        title: "段落 " + id,
        href: entry.href + "#" + id,
        kind: entry.kind,
        context: entry.title,
        direct: true,
      }));
    // A citation belongs to a card, but the paragraph anchor belongs to the work.
    return paragraphs.concat(index.entries.filter(entry =>
      entry.kind === "card" && entry.sources.includes(id)));
  }

  // The second and third volumes share one printed book and one catalogue.
  function volumeNumber(index, value) {
    const name = normalize(value);
    if (/^\d+$/.test(name)) return Number(name) === 3 ? "02" : name.padStart(2, "0");
    const chinese = "一 二 三 四 五 六 七 八 九 十 十一 十二 十三 十四 十五 十六 十七".split(" ");
    if (chinese.includes(name)) return volumeNumber(index, chinese.indexOf(name) + 1);
    return Object.keys(index.volumes).find(number => {
      const roman = index.volumes[number].replace(/^GW\s+/, "");
      return [roman, ...roman.split("–")].some(part => normalize(part) === name);
    });
  }

  function score(entry, phrase, words) {
    if (!phrase) return entry.kind === "volume" ? 100 : 1;
    const title = normalize(entry.title);
    const aliases = (entry.aliases || []).map(normalize);
    const context = normalize(entry.context);
    const fields = [title, ...aliases, context, normalize(entry.prefix), ...(entry.tags || []).map(normalize)];
    if (!fields.some(field => words.every(word => field.includes(word)))
        && !words.every(word => word.length > 1 && fields.some(field => field.includes(word)))) return 0;
    // Keep paired works ahead of cards with the same term as a title or alias.
    const bonus = entry.kind === "original" || entry.kind === "translation" ? 20 : 0;
    if (title === phrase) return 100 + bonus;
    if (aliases.includes(phrase)) return 90 + bonus;
    // “Traumdeutung” should find “Die Traumdeutung” before related essays.
    const withoutArticle = name => normalize(name.replace(/^(?:der|das|die|le|la|les|the)\s+/i, ""));
    if (withoutArticle(entry.title) === phrase) return 88 + bonus;
    if ((entry.aliases || []).some(alias => withoutArticle(alias) === phrase)) return 85 + bonus;
    if (title.startsWith(phrase)) return 80;
    if (title.includes(phrase)) return 70;
    if (aliases.some(alias => alias.includes(phrase))) return 60;
    if (fields.includes(phrase)) return 50;
    return 10;
  }

  function searchEntries(index, query, limit = 20) {
    let text = String(query || "").normalize("NFKC").trim();
    const id = canonicalSegmentId(text);
    if (id) return segmentResults(index, id).slice(0, limit);

    const volume = /^(?:GW[\s-]*(\d{1,2}|[ivx]+(?:[–-][ivx]+)?)|第?\s*([一二三四五六七八九十\d]+|[ivx]+)\s*卷)(?!\d)/i.exec(text);
    let entries = index.entries;
    if (volume) {
      const number = volumeNumber(index, volume[1] || volume[2]);
      if (!number) return [];
      text = text.slice(volume[0].length).trim();
      const volumeTag = normalize(index.volumes[number]);
      entries = entries.filter(entry => entry.volume === number || (text && entry.kind === "card"
        && entry.tags.some(tag => normalize(tag) === volumeTag)));
      const work = /^[-·]?\s*第?\s*(\d{1,2})\s*篇?$/.exec(text);
      if (work) {
        const prefix = "freud-" + number + "-" + work[1].padStart(2, "0");
        return entries.filter(entry => entry.prefix === prefix).slice(0, limit);
      }
    }
    const supplement = /^(?:补遗卷?|nb)[\s-]*第?\s*(\d{1,2})\s*[项篇]?$/i.exec(text);
    if (supplement) return entries.filter(entry => entry.prefix === "freud-nb-" + supplement[1].padStart(2, "0"));
    const phrase = normalize(text);
    if (!volume && !phrase) return [];
    const words = text.split(/\s+/).map(normalize).filter(Boolean);
    return entries.map(entry => ({ entry, score: score(entry, phrase, words) }))
      .filter(result => result.score > 0)
      .sort((left, right) => right.score - left.score)
      .slice(0, limit)
      .map(result => result.entry);
  }

  const api = { normalize, canonicalSegmentId, searchEntries };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.FreudNavSearchCore = api;
})(globalThis);
