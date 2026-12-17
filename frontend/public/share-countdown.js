(function () {
  const el = document.getElementById("share-countdown");
  if (!el) return;
  const expires = Number(el.dataset.expires) * 1000;
  const pad = (n) => String(n).padStart(2, "0");
  function fmt(total) {
    const days = Math.floor(total / 86400);
    const hours = Math.floor((total % 86400) / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const seconds = total % 60;
    if (days > 0) return `${days}天 ${pad(hours)}:${pad(minutes)}:${pad(seconds)}`;
    if (hours > 0) return `${hours}:${pad(minutes)}:${pad(seconds)}`;
    return `${minutes}:${pad(seconds)}`;
  }
  function tick() {
    const left = Math.max(0, expires - Date.now());
    if (left <= 0) {
      el.textContent = "已过期";
      return;
    }
    el.textContent = fmt(Math.floor(left / 1000));
    setTimeout(tick, 1000);
  }
  tick();
})();
