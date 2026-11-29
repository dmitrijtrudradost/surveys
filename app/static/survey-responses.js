(function () {
  document.querySelectorAll(".recent-submissions").forEach(function (root) {
  var cards = root.querySelector("[data-response-cards]");
  var table = root.querySelector("[data-response-table]");
  var tools = root.querySelector("[data-expand-tools]");
  var group = root.querySelector("[data-response-switch]");

  function setView(mode) {
    var tableMode = mode === "table";
    if (cards) {
      cards.hidden = tableMode;
    }
    if (table) {
      table.hidden = !tableMode;
    }
    if (tools) {
      tools.hidden = tableMode;
    }
    if (!group) {
      return;
    }
    group.querySelectorAll("[data-response-view]").forEach(function (button) {
      var selected = button.getAttribute("data-response-view") === mode;
      button.setAttribute("aria-checked", selected ? "true" : "false");
      button.tabIndex = selected ? 0 : -1;
    });
  }

  if (group) {
    group.querySelectorAll("[data-response-view]").forEach(function (button) {
      button.tabIndex = button.getAttribute("aria-checked") === "true" ? 0 : -1;
    });
    group.addEventListener("click", function (event) {
      var button = event.target.closest("[data-response-view]");
      if (!button || !group.contains(button)) {
        return;
      }
      setView(button.getAttribute("data-response-view"));
    });
    group.addEventListener("keydown", function (event) {
      var forward = event.key === "ArrowRight" || event.key === "ArrowDown";
      var backward = event.key === "ArrowLeft" || event.key === "ArrowUp";
      if (!forward && !backward) {
        return;
      }
      var buttons = Array.prototype.slice.call(group.querySelectorAll("[data-response-view]"));
      var current = buttons.indexOf(document.activeElement);
      if (current < 0) {
        return;
      }
      event.preventDefault();
      var next = buttons[(current + (forward ? 1 : buttons.length - 1)) % buttons.length];
      next.focus();
      setView(next.getAttribute("data-response-view"));
    });
  }

  var expand = root.querySelector("[data-expand-all]");
  var collapse = root.querySelector("[data-collapse-all]");
  if (expand) {
    expand.addEventListener("click", function () {
      root.querySelectorAll(".response-card").forEach(function (card) {
        card.open = true;
      });
    });
  }
  if (collapse) {
    collapse.addEventListener("click", function () {
      root.querySelectorAll(".response-card").forEach(function (card) {
        card.open = false;
      });
    });
  }
  });
})();
