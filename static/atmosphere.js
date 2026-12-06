const snowToggle = document.querySelector("[data-snow]");
const snowKey = "konvert.snow";
let snowLayer;
function displaySnow(on) {
  snowToggle.setAttribute("aria-pressed", String(on));
  if (!on) {
    snowLayer?.remove();
    snowLayer = null;
    return;
  }
  if (snowLayer) return;
  snowLayer = document.createElement("div");
  snowLayer.className = "snow-layer";
  snowLayer.setAttribute("aria-hidden","true");
  for (let i = 0; i < 32; i++) {
    const flake = document.createElement("i");
    const seconds = 8 + Math.random() * 9;
    flake.style.left = Math.random() * 100 + "%";
    flake.style.setProperty("--size", (3 + Math.random() * 4) + "px");
    flake.style.setProperty("--rest", Math.random() * 100 + "%");
    flake.style.animationDuration = seconds + "s";
    flake.style.animationDelay = -Math.random() * seconds + "s";
    snowLayer.append(flake);
  }
  document.body.append(snowLayer);
}
if (snowToggle) {
  snowToggle.hidden = false;
  let enabled = false;
  try { enabled = localStorage.getItem(snowKey) === "on"; } catch {}
  displaySnow(enabled);
  snowToggle.addEventListener("click", () => {
    enabled = snowToggle.getAttribute("aria-pressed") !== "true";
    displaySnow(enabled);
    try { localStorage.setItem(snowKey, enabled ? "on" : "off"); } catch {}
  });
}
for (const link of document.querySelectorAll("[data-language]")) {
  link.addEventListener("click", () => { link.hash = location.hash; });
}
