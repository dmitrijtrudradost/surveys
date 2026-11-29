(function () {
  document.querySelectorAll("fieldset").forEach(function (fieldset) {
    var custom = fieldset.querySelector('input[type="radio"][value="custom"]');
    var text = fieldset.querySelector('input[type="text"]');
    if (!custom || !text) {
      return;
    }
    var apply = function (focus) {
      var on = custom.checked;
      text.disabled = !on;
      if (on && focus) {
        text.focus();
      }
    };
    fieldset.addEventListener("change", function (event) {
      if (event.target && event.target.type === "radio") {
        apply(true);
      }
    });
    apply(false);
  });
})();
