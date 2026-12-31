  var reader = {
    cardSelector: ".knowledge-links a[href], .seminar-links[open] a[href]",
    afterMath: function (reflow) {
      window.MathJax?.startup?.promise?.then(reflow);
    },
    restoreLinks: function (mark) {
      // Open only the list we left, once per return. A later reflow must
      // respect a reader who has since closed it.
      var section = document.getElementById(mark.id);
      var list = section && section.querySelector("details.seminar-links:not([open])");
      if (list && Array.from(list.querySelectorAll("a[href]")).some(function (link) {
        return link.getAttribute("href") === mark.cardHref;
      })) list.open = true;
    },
  };
