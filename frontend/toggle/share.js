  var shareOptions = {
    visibleOnly: true,
    filenamePrefix: "",
    keepToolsOpen: true,
  };

  function collectSnippet(section, trailingNote) {
    var snippet = newSnippet(section);
    snippet.reference = section.querySelector(".gw-pages")?.textContent || "";

    function collect(node, kind, label) {
      if (!node) return;
      var copy = node.cloneNode(true);
      // Inline translator notes and personal notes are exported separately.
      copy.querySelectorAll("summary, .note-block, .commentary-block, .MathJax_Preview, .MJX_Assistive_MathML").forEach(function (item) {
        item.remove();
      });
      copy.querySelectorAll("script").forEach(function (item) { item.remove(); });
      var text = normalizeText(copy.textContent);
      if (text) snippet.blocks.push({ kind: kind, label: label, text: text });
    }

    function collectSide(side, label) {
      if (root.classList.contains(toggles[side])) return;
      var node = section.querySelector("." + side + "-block");
      if (!node) return;
      if (section.classList.contains("note-block")) {
        collect(node, "note", label + "注释");
      } else {
        collect(node, side, label);
      }
    }

    if (trailingNote) {
      collect(trailingNote, "note", "注释");
      return snippet;
    }
    collectSide("translation", "译文");
    collectSide("original", "原文");
    ["notes", "commentary"].forEach(function (name) {
      if (root.classList.contains(toggles[name])) return;
      var kind = name === "notes" ? "note" : "commentary";
      section.querySelectorAll("." + kind + "-block").forEach(function (node) {
        if (node.closest(".translation-block") && root.classList.contains("hide-translation")) return;
        if (node.closest(".original-block") && root.classList.contains("hide-original")) return;
        collect(node, kind, kind === "note" ? "注释" : "笔记");
      });
    });
    return snippet;
  }

  function selectedSnippets() {
    // A body annotation may come after a separately selectable source note.
    // Keep the visible order and cite the body even if both were selected.
    var sections = new Map();
    var snippets = [];
    document.querySelectorAll(".freud-share-selected, .note-block[data-note-for]").forEach(function (node) {
      if (!node.getClientRects().length) return;
      if (!node.dataset.noteFor) {
        sections.set(node.id, node);
        snippets.push(collectSnippet(node));
        return;
      }
      var owner = sections.get(node.dataset.noteFor);
      if (!owner) return;
      var note = collectSnippet(owner, node);
      var last = snippets[snippets.length - 1];
      if (last.anchor === note.anchor) last.blocks.push(...note.blocks);
      else snippets.push(note);
    });
    return snippets;
  }

  function buildParagraphUrl(section) {
    // The full percent-encoded GW filename may exceed the QR capacity.
    var base = typeof path_to_root === "string" ? path_to_root : "";
    var url = new URL(base + "index.html", location.href);
    url.searchParams.set("paragraph", getAnchorId(section));
    if (originalPage) url.searchParams.set("original", "1");
    return url.href;
  }
