(function () {
  const el = document.getElementById("share-countdown");
  if (!el) return;
  const expires = Number(el.dataset.expires) * 1000;
  function tick() {
    const left = Math.max(0, expires - Date.now());
    if (left <= 0) {
      el.textContent = "已过期";
      return;
    }
    const total = Math.floor(left / 1000);
    const minutes = Math.floor(total / 60);
    const seconds = total % 60;
    el.textContent = `${minutes}:${String(seconds).padStart(2, "0")}`;
    setTimeout(tick, 1000);
  }
  tick();
})();
