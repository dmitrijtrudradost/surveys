(function () {
  if (!window.Chart) {
    return;
  }

  var PALETTE = [
    "#6d5bd0",
    "#3d8bfd",
    "#2f9e8f",
    "#d4a017",
    "#d4654a",
    "#8b5e9b",
    "#3f7d4e",
    "#c26b8a",
    "#4c6e8a",
    "#b06a2b"
  ];
  var CUSTOM = "#8d879c";
  var motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  var reduced = motion.matches;

  function narrow() {
    return window.matchMedia("(max-width: 720px)").matches;
  }

  function answersWord(count) {
    var n = Math.abs(count) % 100;
    var last = n % 10;
    if (n > 10 && n < 20) {
      return "ответов";
    }
    if (last === 1) {
      return "ответ";
    }
    if (last >= 2 && last <= 4) {
      return "ответа";
    }
    return "ответов";
  }

  function valueLabel(row) {
    return row.count + " " + answersWord(row.count) + " · " + row.display;
  }

  function readRows(card) {
    return Array.prototype.map.call(card.querySelectorAll("tbody tr"), function (row) {
      var cells = row.cells;
      return {
        text: cells[0].textContent.trim(),
        count: Number(cells[1].getAttribute("data-count")),
        percent: Number(cells[2].getAttribute("data-percent")),
        display: cells[2].textContent.trim(),
        custom: row.getAttribute("data-custom") === "1"
      };
    });
  }

  function colorsFor(rows) {
    var index = 0;
    return rows.map(function (row) {
      if (row.custom) {
        return CUSTOM;
      }
      var color = PALETTE[index % PALETTE.length];
      index += 1;
      return color;
    });
  }

  function axisLabel(row, index) {
    if (narrow() || row.text.length > 28) {
      return String(index + 1);
    }
    return row.text;
  }

  function renderLegend(list, rows, colors) {
    list.replaceChildren();
    rows.forEach(function (row, index) {
      var item = document.createElement("li");
      var swatch = document.createElement("span");
      swatch.className = "swatch";
      swatch.style.background = colors[index];
      var name = document.createElement("span");
      name.className = "legend-name";
      name.textContent = row.text;
      var value = document.createElement("span");
      value.className = "legend-value";
      value.textContent = valueLabel(row);
      item.append(swatch, name, value);
      list.appendChild(item);
    });
    list.hidden = false;
  }

  function tooltipLabel(rows) {
    return function (item) {
      var row = rows[item.dataIndex];
      return row.text + " — " + valueLabel(row);
    };
  }

  function chartConfig(mode, rows, colors) {
    var compact = narrow();
    var horizontal = mode === "bars";
    var labels = rows.map(axisLabel);
    var values = rows.map(function (row) { return row.percent; });
    var shared = {
      responsive: true,
      maintainAspectRatio: false,
      animation: reduced ? false : { duration: 400 },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: tooltipLabel(rows) } }
      }
    };
    if (mode === "bars" || mode === "columns") {
      shared.indexAxis = horizontal ? "y" : "x";
      shared.layout = {
        padding: {
          right: horizontal && !compact ? 176 : 12,
          top: 8,
          left: 4,
          bottom: 4
        }
      };
      shared.scales = horizontal
        ? {
            x: { min: 0, max: 100, ticks: { color: "#6d6780", callback: function (value) { return value + "%"; } }, grid: { color: "#e3dcf2" } },
            y: { ticks: { color: "#2a2440", autoSkip: false }, grid: { display: false } }
          }
        : {
            y: { min: 0, max: 100, ticks: { color: "#6d6780", callback: function (value) { return value + "%"; } }, grid: { color: "#e3dcf2" } },
            x: { ticks: { color: "#2a2440", autoSkip: false }, grid: { display: false } }
          };
      return {
        type: "bar",
        data: {
          labels: labels,
          datasets: [{
            data: values,
            backgroundColor: colors,
            borderWidth: 0,
            borderRadius: 6,
            barThickness: 18
          }]
        },
        options: shared,
        plugins: horizontal && !compact ? [barValuePlugin(rows, true)] : []
      };
    }
    var dataset = { data: values, backgroundColor: colors, borderWidth: 0 };
    if (mode === "polar") {
      shared.scales = {
        r: {
          min: 0,
          max: 100,
          ticks: { display: false },
          grid: { color: "#e3dcf2" },
          angleLines: { color: "#e3dcf2" }
        }
      };
      return { type: "polarArea", data: { labels: labels, datasets: [dataset] }, options: shared };
    }
    return { type: "doughnut", data: { labels: labels, datasets: [dataset] }, options: shared };
  }

  function barValuePlugin(rows, horizontal) {
    return {
      id: "barValues",
      afterDatasetsDraw: function (chart) {
        var ctx = chart.ctx;
        var meta = chart.getDatasetMeta(0);
        ctx.save();
        ctx.fillStyle = "#2a2440";
        ctx.font = "12px Segoe UI, Helvetica Neue, sans-serif";
        meta.data.forEach(function (element, index) {
          var text = valueLabel(rows[index]);
          var point = element.tooltipPosition();
          if (horizontal) {
            ctx.textAlign = "left";
            ctx.textBaseline = "middle";
            ctx.fillText(text, point.x + 8, point.y);
          } else {
            ctx.textAlign = "center";
            ctx.textBaseline = "bottom";
            ctx.fillText(text, point.x, point.y - 6);
          }
        });
        ctx.restore();
      }
    };
  }

  function draw(card) {
    var rows = readRows(card);
    var colors = colorsFor(rows);
    var total = rows.reduce(function (sum, row) { return sum + row.count; }, 0);
    var mode = card.dataset.mode;
    var frame = card.querySelector("[data-chart-frame]");
    var canvas = card.querySelector("[data-chart]");
    var empty = card.querySelector("[data-empty]");
    renderLegend(card.querySelector("[data-legend]"), rows, colors);
    if (card._chart) {
      card._chart.destroy();
      card._chart = null;
    }
    if (total === 0) {
      canvas.hidden = true;
      empty.hidden = false;
      frame.style.height = "auto";
      card.classList.add("charts-ready");
      return;
    }
    canvas.hidden = false;
    empty.hidden = true;
    frame.style.height = (mode === "bars" ? Math.max(180, rows.length * 44 + 48) : 300) + "px";
    card._chart = new window.Chart(canvas, chartConfig(mode, rows, colors));
    canvas.setAttribute("role", "img");
    card.classList.add("charts-ready");
  }

  function selectMode(card, mode) {
    Array.prototype.forEach.call(card.querySelectorAll("[data-mode]"), function (button) {
      button.setAttribute("aria-checked", button.getAttribute("data-mode") === mode ? "true" : "false");
    });
    var hint = card.querySelector("[data-polar-hint]");
    if (hint) {
      hint.hidden = mode !== "polar";
    }
    card.dataset.mode = mode;
    try {
      draw(card);
    } catch (error) {
      if (card._chart) {
        card._chart.destroy();
        card._chart = null;
      }
      card.classList.remove("charts-ready");
    }
  }

  function setup(card) {
    var group = card.querySelector("[role=radiogroup]");
    card.dataset.mode = card.getAttribute("data-default") || "bars";
    group.addEventListener("click", function (event) {
      var button = event.target.closest("[data-mode]");
      if (!button || !group.contains(button)) {
        return;
      }
      selectMode(card, button.getAttribute("data-mode"));
    });
    group.addEventListener("keydown", function (event) {
      var forward = event.key === "ArrowRight" || event.key === "ArrowDown";
      var backward = event.key === "ArrowLeft" || event.key === "ArrowUp";
      if (!forward && !backward) {
        return;
      }
      var buttons = Array.prototype.slice.call(group.querySelectorAll("[data-mode]"));
      var current = buttons.indexOf(document.activeElement);
      if (current < 0) {
        current = 0;
      }
      var next = forward ? current + 1 : current - 1;
      if (next < 0) {
        next = buttons.length - 1;
      }
      if (next >= buttons.length) {
        next = 0;
      }
      event.preventDefault();
      buttons[next].focus();
      selectMode(card, buttons[next].getAttribute("data-mode"));
    });
    selectMode(card, card.dataset.mode);
  }

  var cards = Array.prototype.slice.call(document.querySelectorAll("[data-chart-card]"));
  cards.forEach(function (card) {
    try {
      setup(card);
    } catch (error) {
      card.classList.remove("charts-ready");
    }
  });

  var lastNarrow = narrow();
  window.addEventListener("resize", function () {
    var now = narrow();
    cards.forEach(function (card) {
      if (!card.classList.contains("charts-ready")) {
        return;
      }
      if (now !== lastNarrow) {
        try {
          draw(card);
        } catch (error) {
          card.classList.remove("charts-ready");
        }
      } else if (card._chart) {
        card._chart.resize();
      }
    });
    lastNarrow = now;
  });

  if (motion.addEventListener) {
    motion.addEventListener("change", function () {
      reduced = motion.matches;
      cards.forEach(function (card) {
        if (!card.classList.contains("charts-ready")) {
          return;
        }
        try {
          draw(card);
        } catch (error) {
          card.classList.remove("charts-ready");
        }
      });
    });
  }
})();
