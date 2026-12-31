  const options = {
    indexKey: "volumes",
    kindLabels: {
      volume: "分卷",
      original: "原文",
      translation: "译文",
      card: "知识卡",
      page: "目录与说明",
    },
    placeholder: "搜索篇名、知识卡、卷号或段号",
    help: "知识卡可按标题、别名、标签或主题查找。输入段号还可查到引用它的卡片。",
    prompt: "例如“诡异”、GW XII 或 freud-12-07-0003。",
    noResults: "没有找到匹配的目录项、段落或知识卡。",
    status(results) {
      return "显示 " + results.length + " 个匹配项。";
    },
    closeOnSelect: true,
    openFirstOnSubmit: true,
    ignoreComposition: true,
    trapFocus: true,
    onReady: resolveShortLink,
  };

  function resolveShortLink() {
    // Short QR links are resolved exclusively against the generated catalogue.
    var params = new URLSearchParams(location.search);
    var paragraph = params.get("paragraph");
    if (!paragraph) return;
    loadIndex().then(function (index) {
      var matches = Core.searchEntries(index, paragraph);
      var original = params.get("original") === "1";
      var target = matches.find(function (entry) {
        return entry.direct && (!original || entry.kind === "original");
      });
      if (target) location.replace(rootPath() + target.href);
      else open(paragraph);
    }).catch(function () { open(paragraph); });
  }
