(function () {
  document.querySelectorAll('input[type="password"]').forEach(function (input, index) {
    if (!input.id) {
      input.id = "password-field-" + index;
    }
    var label = input.closest("label");
    var wrap = document.createElement("div");
    wrap.className = "password-field";
    if (label) {
      label.insertAdjacentElement("afterend", wrap);
      label.htmlFor = input.id;
    } else {
      input.parentNode.insertBefore(wrap, input);
    }
    wrap.appendChild(input);
    var button = document.createElement("button");
    button.type = "button";
    button.className = "password-toggle";
    button.textContent = "Показать";
    button.setAttribute("aria-controls", input.id);
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", function () {
      var visible = input.type === "password";
      input.type = visible ? "text" : "password";
      button.textContent = visible ? "Скрыть" : "Показать";
      button.setAttribute("aria-pressed", visible ? "true" : "false");
      input.focus();
    });
    wrap.appendChild(button);
  });
})();
