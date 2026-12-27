// Adapted from kotoba-rin/Lacan-Chinese-Translation-Project (CC BY 4.0).
(function () {
  "use strict";

  var Core = window.FreudNavSearchCore;
  if (!Core) return;

  var state = {
    index: null,
    indexPromise: null,
    refs: null,
    previousFocus: null,
  };

  var kindLabels = {
    volume: "分卷",
    original: "原文",
    translation: "译文",
    page: "目录与说明",
  };

  function rootPath() {
    return typeof path_to_root === "string" ? path_to_root : "";
  }

  function element(tag, className, textContent) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (textContent !== undefined) node.textContent = textContent;
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function loadIndex() {
    if (state.index) return Promise.resolve(state.index);
    if (state.indexPromise) return state.indexPromise;

    state.indexPromise = fetch(rootPath() + "navigation-index.json")
      .then(function (response) {
        if (!response.ok) throw new Error("HTTP " + response.status);
        return response.json();
      })
      .then(function (index) {
        if (!index || !Array.isArray(index.entries) || !index.volumes) {
          throw new Error("导航索引格式无效");
        }
        state.index = index;
        return index;
      })
      .catch(function (error) {
        state.indexPromise = null;
        throw error;
      });
    return state.indexPromise;
  }

  function renderResults(results, query) {
    var refs = state.refs;
    clear(refs.results);

    if (!results.length) {
      refs.status.textContent = "没有找到匹配的目录项或段落。";
      return;
    }

    refs.status.textContent = results[0].direct
      ? "选择要定位的译文或原文。"
      : "显示 " + results.length + " 个匹配项。";

    results.forEach(function (entry) {
      var item = element("li", "freud-nav-result");
      var link = element("a", "freud-nav-result-link");
      link.href = rootPath() + entry.href;
      link.addEventListener("click", close);

      var title = element("span", "freud-nav-result-title", entry.title);
      var meta = element("span", "freud-nav-result-meta");
      var kind = element(
        "span",
        "freud-nav-result-kind",
        kindLabels[entry.kind] || kindLabels.page
      );
      meta.appendChild(kind);
      if (entry.context) {
        meta.appendChild(document.createTextNode(" · " + entry.context));
      }

      link.appendChild(title);
      link.appendChild(meta);
      item.appendChild(link);
      refs.results.appendChild(item);
    });

    refs.results.setAttribute("aria-label", "“" + query + "”的导航结果");
  }

  function runSearch() {
    var refs = state.refs;
    var query = refs.input.value.trim();
    clear(refs.results);

    if (!query) {
      refs.status.textContent = "例如“诡异”、GW XII 或 freud-12-07-0003。";
      return;
    }

    refs.status.textContent = "正在载入小型导航目录…";
    loadIndex()
      .then(function (index) {
        if (refs.input.value.trim() !== query) return;
        renderResults(Core.searchEntries(index, query, 20), query);
      })
      .catch(function () {
        if (refs.input.value.trim() !== query) return;
        refs.status.textContent = "导航目录载入失败，请刷新页面后重试。";
      });
  }

  function close() {
    if (!state.refs || state.refs.overlay.hidden) return;
    state.refs.overlay.hidden = true;
    document.documentElement.classList.remove("freud-nav-open");
    if (state.previousFocus && typeof state.previousFocus.focus === "function") {
      state.previousFocus.focus();
    }
  }

  function open(query) {
    ensureUi();
    state.previousFocus = document.activeElement;
    state.refs.overlay.hidden = false;
    document.documentElement.classList.add("freud-nav-open");
    state.refs.input.value = query === undefined || query === null ? "" : String(query);
    runSearch();
    window.setTimeout(function () {
      state.refs.input.focus();
      state.refs.input.select();
    }, 0);
  }

  function createMenuButton() {
    if (document.getElementById("freud-nav-search-toggle")) return;
    var leftButtons = document.querySelector("#mdbook-menu-bar .left-buttons");
    if (!leftButtons) return;

    var button = element("button", "icon-button freud-nav-menu-button");
    button.id = "freud-nav-search-toggle";
    button.type = "button";
    button.title = "导航搜索（/）";
    button.setAttribute("aria-label", "打开导航搜索");
    button.setAttribute("aria-keyshortcuts", "/");
    button.setAttribute("aria-haspopup", "dialog");
    var glyph = element("span", "freud-nav-menu-glyph", "搜");
    glyph.setAttribute("aria-hidden", "true");
    button.appendChild(glyph);
    button.addEventListener("click", function () { open(""); });
    leftButtons.appendChild(button);
  }

  function createDialog() {
    var overlay = element("div", "freud-nav-overlay");
    overlay.hidden = true;

    var dialog = element("section", "freud-nav-dialog");
    dialog.setAttribute("role", "dialog");
    dialog.setAttribute("aria-modal", "true");
    dialog.setAttribute("aria-labelledby", "freud-nav-title");

    var header = element("header", "freud-nav-header");
    var heading = element("h2", "", "导航搜索");
    heading.id = "freud-nav-title";
    var closeButton = element("button", "freud-nav-close", "×");
    closeButton.type = "button";
    closeButton.title = "关闭";
    closeButton.setAttribute("aria-label", "关闭导航搜索");
    header.appendChild(heading);
    header.appendChild(closeButton);

    var form = element("form", "freud-nav-form");
    form.setAttribute("role", "search");
    var input = element("input", "freud-nav-input");
    input.type = "search";
    input.autocomplete = "off";
    input.spellcheck = false;
    input.placeholder = "搜索中外文篇名、卷号或段落 ID";
    input.setAttribute("aria-label", "搜索中外文篇名、卷号或段落 ID");
    input.setAttribute("aria-describedby", "freud-nav-help freud-nav-status");
    var submit = element("button", "freud-nav-submit", "搜索");
    submit.type = "submit";
    form.appendChild(input);
    form.appendChild(submit);

    var help = element(
      "p",
      "freud-nav-help",
      "可检索目录、篇名和段落 ID，不含全文。"
    );
    help.id = "freud-nav-help";
    var status = element("p", "freud-nav-status");
    status.id = "freud-nav-status";
    status.setAttribute("aria-live", "polite");
    var results = element("ul", "freud-nav-results");

    dialog.appendChild(header);
    dialog.appendChild(form);
    dialog.appendChild(help);
    dialog.appendChild(status);
    dialog.appendChild(results);
    overlay.appendChild(dialog);
    document.body.appendChild(overlay);

    input.addEventListener("input", runSearch);
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var first = results.querySelector("a");
      if (first) first.click();
      else runSearch();
    });
    closeButton.addEventListener("click", close);
    overlay.addEventListener("click", function (event) {
      if (event.target === overlay) close();
    });

    return {
      overlay: overlay,
      dialog: dialog,
      input: input,
      status: status,
      results: results,
    };
  }

  function ensureUi() {
    if (!state.refs) state.refs = createDialog();
    createMenuButton();
  }

  function isEditableTarget(target) {
    if (!target || !target.tagName) return false;
    return /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName) || target.isContentEditable;
  }

  document.addEventListener("keydown", function (event) {
    if (event.isComposing) return;
    if (event.key === "Tab" && state.refs && !state.refs.overlay.hidden) {
      var focusable = state.refs.dialog.querySelectorAll("button,input,a");
      var first = focusable[0];
      var last = focusable[focusable.length - 1];
      if ((event.shiftKey && document.activeElement === first) ||
          (!event.shiftKey && document.activeElement === last)) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      }
    }
    if (event.key === "Escape" && state.refs && !state.refs.overlay.hidden) {
      event.preventDefault();
      close();
      return;
    }
    if (
      event.key === "/" &&
      !event.ctrlKey &&
      !event.metaKey &&
      !event.altKey &&
      !isEditableTarget(event.target)
    ) {
      event.preventDefault();
      open("");
    }
  });

  window.FreudNavigationSearch = {
    open: open,
    close: close,
  };

  function init() {
    ensureUi();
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

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
