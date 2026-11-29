(function () {
  const list = document.getElementById("question-list");
  const addQuestion = document.getElementById("add-question");
  const form = document.getElementById("survey-form");
  if (!list || !form) return;
  const maxQuestions = 20;
  const maxOptions = 10;

  function questionCount() {
    return list.querySelectorAll("[data-question]").length;
  }

  function bind(block) {
    const add = block.querySelector("[data-add-option]");
    const remove = block.querySelector("[data-remove-question]");
    add.addEventListener("click", function () {
      const options = block.querySelector("[data-options]");
      if (options.querySelectorAll("[data-option-row]").length >= maxOptions) return;
      options.appendChild(optionRow(""));
    });
    remove.addEventListener("click", function () {
      if (questionCount() <= 1) return;
      block.remove();
    });
    block.querySelectorAll("[data-remove-option]").forEach(bindRemove);
  }

  function bindRemove(button) {
    button.addEventListener("click", function () {
      const options = button.closest("[data-options]");
      if (options.querySelectorAll("[data-option-row]").length <= 2) return;
      button.closest("[data-option-row]").remove();
    });
  }

  function optionRow(value) {
    const row = document.createElement("div");
    row.className = "option-row";
    row.setAttribute("data-option-row", "");
    const label = document.createElement("label");
    label.className = "stack";
    label.textContent = "Вариант";
    const input = document.createElement("input");
    input.type = "text";
    input.maxLength = 200;
    input.required = true;
    input.setAttribute("data-field", "option");
    input.value = value;
    label.appendChild(input);
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "secondary";
    remove.setAttribute("data-remove-option", "");
    remove.textContent = "Удалить вариант";
    bindRemove(remove);
    row.appendChild(label);
    row.appendChild(remove);
    return row;
  }

  addQuestion.addEventListener("click", function () {
    if (questionCount() >= maxQuestions) return;
    const block = document.createElement("fieldset");
    block.setAttribute("data-question", "");
    block.innerHTML = '<legend>Вопрос</legend><label class="stack">Текст вопроса<textarea data-field="text" maxlength="500" required></textarea></label><input type="hidden" data-option-count value="2"><div data-options></div><label class="toggle"><input type="checkbox" data-field="allow-custom" value="1"><span><strong>Свой ответ.</strong> Включите, если респондент захочет вписать свой ответ.</span></label><button type="button" data-add-option>Добавить вариант</button><button type="button" class="secondary" data-remove-question>Удалить вопрос</button>';
    const options = block.querySelector("[data-options]");
    options.appendChild(optionRow(""));
    options.appendChild(optionRow(""));
    list.appendChild(block);
    bind(block);
  });

  list.querySelectorAll("[data-question]").forEach(bind);
  list.querySelectorAll("[data-remove-option]").forEach(bindRemove);

  form.addEventListener("submit", function () {
    const blocks = list.querySelectorAll("[data-question]");
    document.getElementById("question_count").value = String(blocks.length);
    blocks.forEach(function (block, index) {
      block.querySelector("[data-field=text]").name = "question_text_" + index;
      block.querySelector("[data-field=allow-custom]").name = "allow_custom_" + index;
      const options = block.querySelectorAll("[data-field=option]");
      const counter = block.querySelector("[data-option-count]");
      counter.name = "option_count_" + index;
      counter.value = String(options.length);
      options.forEach(function (input, optionIndex) {
        input.name = "option_text_" + index + "_" + optionIndex;
      });
    });
  });
})();
