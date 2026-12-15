(function () {
  // Listen on the document because live.js replaces the table when tasks change.
  function taskBoxes() {
    return Array.from(document.querySelectorAll('input[form="bulk-archive"][name="tasks"]:not(:disabled)'));
  }

  document.addEventListener("change", function (event) {
    var selectAll = document.getElementById("select-all-tasks");
    if (!selectAll) return;
    var boxes = taskBoxes();

    if (event.target === selectAll) {
      boxes.forEach(function (box) { box.checked = selectAll.checked; });
    } else if (event.target.name === "tasks") {
      var count = boxes.filter(function (box) { return box.checked; }).length;
      selectAll.checked = count > 0 && count === boxes.length;
      selectAll.indeterminate = count > 0 && count < boxes.length;
    }
  });

  document.addEventListener("submit", function (event) {
    if (event.target.id !== "bulk-archive") return;
    var count = taskBoxes().filter(function (box) { return box.checked; }).length;
    var question = "Archive " + count + (count === 1 ? " task?" : " tasks?") +
      " You can restore them from Task History.";
    // With nothing selected, the server shows a message explaining what to do.
    if (count > 0 && !window.confirm(question)) event.preventDefault();
  });
})();