(function () {
  if (!document.querySelector("[data-live]")) return;

  var INTERVAL = 15000;
  var busy = false;

  // Django makes a new CSRF token on every render, so ignore it when comparing.
  function normalize(html) {
    return html.replace(/name="csrfmiddlewaretoken" value="[^"]*"/g, "");
  }

  function refresh() {
    if (document.hidden || busy) return;
    busy = true;
    fetch(window.location.href, { credentials: "same-origin" })
      .then(function (response) { return response.ok ? response.text() : null; })
      .then(function (html) {
        if (!html) return;
        var fresh = new DOMParser().parseFromString(html, "text/html");
        document.querySelectorAll("[data-live]").forEach(function (current) {
          var incoming = fresh.querySelector('[data-live="' + current.dataset.live + '"]');
          if (!incoming) return;
          if (current.contains(document.activeElement)) return;
          // Don't lose the tasks someone is selecting.
          if (current.querySelector('input[type="checkbox"]:checked')) return;
          if (normalize(current.innerHTML) !== normalize(incoming.innerHTML)) {
            current.innerHTML = incoming.innerHTML;
          }
        });
      })
      .catch(function () {})
      .finally(function () { busy = false; });
  }

  setInterval(refresh, INTERVAL);
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden) refresh();
  });
})();