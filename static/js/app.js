// Mise à jour en direct des comptes à rebours SLA (sans recharger la page).
(function () {
  function format(ms) {
    var neg = ms < 0, s = Math.abs(Math.floor(ms / 1000));
    var d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
    var txt = d ? d + " j " + h + " h" : h ? h + " h " + String(m).padStart(2, "0") : m + " min";
    return neg ? "Dépassé de " + txt : "Reste " + txt;
  }
  function tick() {
    document.querySelectorAll("[data-due]").forEach(function (el) {
      el.textContent = format(new Date(el.dataset.due) - new Date());
    });
  }
  tick();
  setInterval(tick, 30000);

  // Les messages de confirmation disparaissent après quelques secondes.
  setTimeout(function () {
    document.querySelectorAll(".flash-success").forEach(function (el) { el.remove(); });
  }, 5000);
})();
