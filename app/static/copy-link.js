(function () {
  function copyFromInput(input) {
    var area = document.createElement("textarea");
    area.value = input.value;
    area.setAttribute("aria-hidden", "true");
    area.style.position = "fixed";
    area.style.top = "0";
    area.style.left = "0";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.focus();
    area.select();
    var copied = false;
    try {
      copied = document.execCommand("copy");
    } catch (error) {
      copied = false;
    }
    document.body.removeChild(area);
    if (!copied) {
      input.focus();
      input.select();
    }
    return copied;
  }

  document.querySelectorAll("[data-copy]").forEach(function (button) {
    button.addEventListener("click", function () {
      var input = document.getElementById(button.getAttribute("data-copy"));
      if (!input) {
        return;
      }
      var done = function () {
        button.textContent = "Скопировано";
      };
      var hint = function () {
        input.focus();
        input.select();
        button.textContent = "Выделите ссылку и скопируйте";
      };
      if (window.isSecureContext && navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(input.value).then(done).catch(function () {
          if (copyFromInput(input)) {
            done();
          } else {
            hint();
          }
        });
        return;
      }
      if (copyFromInput(input)) {
        done();
      } else {
        hint();
      }
    });
  });
})();
