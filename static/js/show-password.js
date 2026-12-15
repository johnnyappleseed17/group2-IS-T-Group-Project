(function () {
  var box = document.getElementById("show-password");
  if (!box) return;

  var form = box.closest("form");
  var fields = form.querySelectorAll('input[type="password"]');

  // The checkbox only works with JavaScript, so it stays hidden without it.
  document.getElementById("show-password-row").hidden = false;

  function setVisible(visible) {
    fields.forEach(function (field) { field.type = visible ? "text" : "password"; });
  }

  box.addEventListener("change", function () { setVisible(box.checked); });

  // Hide them again before sending, so the browser doesn't save a password as plain text.
  form.addEventListener("submit", function () {
    box.checked = false;
    setVisible(false);
  });
})();