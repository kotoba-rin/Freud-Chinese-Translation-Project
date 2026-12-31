  var toolbar = {
    searchPlaceholder: "搜索篇名、知识卡、卷号或段号",
    waitForComposition: true,
    light: "浅色",
    navy: "暗色",
  };
  toggles.translation = "hide-translation";
  var originalPage = !location.pathname.includes("/translation/");

  function isEnabled(name, restoring) {
    var stored;
    try {
      stored = localStorage.getItem(key(name));
      // Older readers saved the two entry points separately. Keep their
      // defaults until the reader explicitly chooses a language combination.
      if (stored === null && (name === "original" || name === "translation")) {
        stored = localStorage.getItem(key((originalPage ? "source-" : "bilingual-") + name));
      }
    } catch (_) {
      if (restoring) return !root.classList.contains(toggles[name]);
    }
    if (stored != null) return stored === "true";
    return name !== "translation" || !originalPage;
  }

  function setupToggles(panel) {
    var group = document.createElement("div");
    group.className = "freud-toggle-group";
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", "显示选项");
    panel.append(group);

    function add(name, title) {
      var label = document.createElement("label");
      var input = document.createElement("input");
      input.type = "checkbox";
      input.dataset.freudToggle = name;
      label.append(input, title);
      group.append(label);
      input.addEventListener("change", function () {
        // Keep the paragraph under the toolbar in place on long works.
        var section = document.elementsFromPoint(innerWidth / 2, 100).find(function (node) {
          return node.classList.contains("parallel-paragraph");
        });
        var before = section && section.getBoundingClientRect().top;
        applyToggle(name, input.checked);
        if (root.classList.contains("hide-original") && root.classList.contains("hide-translation")) {
          applyToggle(name === "original" ? "translation" : "original", true);
        }
        // Save both sides of the language pair as one preference.
        rememberToggles(name === "original" || name === "translation" ? ["original", "translation"] : [name]);
        if (section && section.getClientRects().length) {
          window.scrollBy(0, section.getBoundingClientRect().top - before);
        }
        updateShareControls();
      });
    }

    if (document.querySelector(".original-block") && document.querySelector(".translation-block")) {
      add("original", "原文");
      add("translation", "译文");
    }
    if (document.querySelector(".note-block")) add("notes", "注释");
    if (document.querySelector(".commentary-block")) add("commentary", "笔记");
    if (!group.childElementCount) group.remove();

    function restoreDisplay(restoring) {
      group.querySelectorAll("input").forEach(function (input) {
        var name = input.dataset.freudToggle;
        applyToggle(name, isEnabled(name, restoring));
      });
      if (root.classList.contains("hide-original") && root.classList.contains("hide-translation")) {
        applyToggle(originalPage ? "original" : "translation", true);
      }
    }
    restoreDisplay();
    window.addEventListener("pageshow", function (event) {
      if (event.persisted) restoreDisplay(true);
    });
  }

  function mountControls() {
    if (location.pathname.endsWith("/print.html")) return;
    var first = document.querySelector(".parallel-paragraph");
    if (!first) return;
    var controls = document.createElement("div");
    controls.className = "reading-controls";
    controls.setAttribute("role", "group");
    first.before(controls);
    setupToggles(controls);
    ensureToolPanel(controls);
  }
