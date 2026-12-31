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

  var edition = {
    wordmark: "FREUD",
    brandTitle: "全集汉译计划",
    search: "搜索篇名、知识卡与段号",
    searchLabel: "搜索篇名、知识卡、卷号或段号",
    caption: "正卷 / 补遗卷 / 编者序与书目 / 知识库",

    prepare: function (main) {
      if (!location.pathname.endsWith("/print.html")) linkSourceNotes(main);
      var print = document.querySelector('#mdbook-menu-bar a[href$="print.html"]');
      if (print) {
        print.title = "打印全书";
        print.setAttribute("aria-label", print.title);
      }
    },

    context: function (active, parents) {
      // Prefer the volume or supplement heading, including on original-language pages.
      var volume = parents.find(function (link) { return /^GW /.test(link.textContent); });
      return { link: volume || parents[parents.length - 1], label: "SIGMUND FREUD · GESAMMELTE WERKE" };
    },

    home: function (heading) {
      return {
        introduction: heading.nextElementSibling,
        links: [
          ["texts/index.html", "浏览正卷目录"],
          ["supplement/index.html", "阅读补遗卷"],
          ["知识库/index.html", "浏览知识库"],
        ],
      };
    },
  };
