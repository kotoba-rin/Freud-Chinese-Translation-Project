// Adapted from kotoba-rin/Lacan-Chinese-Translation-Project, CC BY 4.0. See NOTICE.md.
(function () {
  "use strict";

  function element(tag, className, text) {
    var node = document.createElement(tag);
    node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  // GW links name whole paragraphs. Use the reciprocal link in the same
  // language to identify the exact call, even if the owner is itself a note.
  function linkSourceNotes(main) {
    var links = main.querySelectorAll(':is(.original-paragraph, .translation-block) a[href^="#freud-"]');
    links.forEach(function (back) {
      if (!/^(?:注\d+|\d+\)?)$/.test(back.textContent)) return;
      var inline = back.closest("div.note-block");
      var note = (inline && inline.querySelector('a[id^="nb-"]')) || back.closest(".parallel-paragraph");
      var owner = document.getElementById(back.hash.slice(1));
      if (!note || !owner) return;
      var original = back.closest(".original-paragraph");
      var title = owner.id.endsWith("-title");
      var scope = title ? main.querySelector("h1") :
        owner.querySelector(original ? ".original-paragraph" : ".translation-block");
      // The title only occurs once, in the language of this entry.
      var prefix = original ? "orig-" : "zh-";
      var callId = (title ? "" : prefix) + "ref-" + note.id;
      var ref = scope && scope.querySelector('a[href="#' + CSS.escape(note.id) + '"]');
      if (title && !ref) ref = document.getElementById(callId);
      if (!ref) return;
      back.classList.add("note-backref");
      back.title = "返回正文注号";
      back.id = prefix + "note-" + note.id;
      back.href = "#" + callId;
      if (title && !!original !== location.pathname.includes("/original/")) return;
      ref.classList.add("note-ref");
      ref.title = "查看注释";
      ref.id = callId;
      ref.href = "#" + back.id;
    });
    // Some page-turn notices also point to a note. They are not its owner.
    links.forEach(function (link) {
      if (link.id) return;
      var prefix = link.closest(".original-paragraph") ? "orig-" : "zh-";
      var target = document.getElementById(prefix + "note-" + link.hash.slice(1));
      if (target) link.href = "#" + target.id;
    });
  }

  function enhanceReader() {
    var main = document.querySelector(".content main");
    var sidebar = document.getElementById("mdbook-sidebar");
    if (!main || !sidebar || document.querySelector(".freud-sidebar-brand")) return;
    if (!location.pathname.endsWith("/print.html")) linkSourceNotes(main);

    var root = typeof path_to_root === "string" ? path_to_root : "";
    var homeUrl = new URL(root + "index.html", window.location.href);
    var currentUrl = new URL(window.location.href);
    var isHome = currentUrl.pathname === homeUrl.pathname ||
      currentUrl.pathname === homeUrl.pathname.replace(/index\.html$/, "");
    var active = sidebar.querySelector("a.active");

    var brand = element("div", "freud-sidebar-brand");
    var home = element("a", "freud-brand-link");
    home.href = homeUrl.href;
    home.setAttribute("aria-label", "弗洛伊德全集汉译计划 · 首页");
    home.appendChild(element("span", "freud-brand-wordmark", "FREUD"));
    home.appendChild(element("span", "freud-brand-title", "全集汉译计划"));
    brand.appendChild(home);
    var search = element("button", "freud-sidebar-search", "搜索篇名、知识卡与段号");
    search.type = "button";
    search.setAttribute("aria-label", "搜索篇名、知识卡、卷号或段号");
    search.appendChild(element("kbd", "freud-search-key", "/"));
    search.addEventListener("click", function () {
      if (window.FreudNavigationSearch) window.FreudNavigationSearch.open("");
    });
    brand.appendChild(search);
    brand.appendChild(element("div", "freud-sidebar-caption", "正卷 / 补遗卷 / 编者序与书目 / 知识库"));
    sidebar.prepend(brand);
    sidebar.classList.add("freud-branded-sidebar");
    sidebar.setAttribute("aria-label", "全书目录");

    // Prefer the volume or supplement heading, including on original-language pages.
    var contextLink = null;
    var item = active && active.closest("li.chapter-item");
    while (item) {
      var parentItem = item.parentElement.closest("li.chapter-item");
      if (!parentItem) break;
      var parentLink = parentItem.querySelector(":scope > .chapter-link-wrapper > a[href]");
      if (parentLink) contextLink = parentLink;
      if (parentLink && /^GW /.test(parentLink.textContent)) break;
      item = parentItem;
    }

    var heading = main.querySelector("h1");
    if (heading) {
      var kicker = element("div", "freud-page-kicker");
      var context = element(contextLink ? "a" : "span", "freud-page-context",
        contextLink ? contextLink.textContent.trim() : "SIGMUND FREUD · GESAMMELTE WERKE");
      if (context.tagName === "A") context.href = contextLink.href;
      kicker.appendChild(context);
      heading.before(kicker);
      if (isHome) {
        main.classList.add("freud-home");
        var actions = element("nav", "freud-home-actions");
        actions.setAttribute("aria-label", "开始阅读");
        [["texts/index.html", "浏览正卷目录", "freud-home-primary"],
         ["supplement/index.html", "阅读补遗卷", "freud-home-secondary"],
         ["知识库/index.html", "浏览知识库", "freud-home-secondary"]].forEach(function (entry) {
          var link = element("a", entry[2], entry[1]);
          link.href = new URL(entry[0], homeUrl).href;
          actions.appendChild(link);
        });
        (heading.nextElementSibling || heading).after(actions);
      }
    }

    var print = document.querySelector('#mdbook-menu-bar a[href$="print.html"]');
    if (print) {
      print.title = "打印全书";
      print.setAttribute("aria-label", print.title);
    }

    var labels = {
      "mdbook-sidebar-toggle": "展开或收起目录",
      "mdbook-theme-toggle": "切换浅色或暗色主题",
      "mdbook-theme-list": "阅读主题",
    };
    Object.keys(labels).forEach(function (id) {
      var node = document.getElementById(id);
      if (node) {
        node.setAttribute("aria-label", labels[id]);
        node.title = labels[id];
      }
    });
    var controls = main.querySelector(".reading-controls");
    if (controls) controls.setAttribute("aria-label", "阅读设置");

    var scrollbox = sidebar.querySelector(".sidebar-scrollbox");
    if (active && scrollbox) {
      var activeBox = active.getBoundingClientRect();
      var scrollBox = scrollbox.getBoundingClientRect();
      if (activeBox.top < scrollBox.top || activeBox.bottom > scrollBox.bottom) {
        scrollbox.scrollTop += activeBox.top - scrollBox.top - scrollBox.height / 2;
      }
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", enhanceReader);
  } else {
    enhanceReader();
  }
})();
