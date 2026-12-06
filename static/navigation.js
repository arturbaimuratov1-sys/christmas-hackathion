const panels = [...document.querySelectorAll("[data-panel]")];
const nav = document.querySelector(".game-nav");

function showSection() {
  const target = document.getElementById(location.hash.slice(1));
  if (target?.id === "account") target.open = true;
  if (!nav) return;
  const selected = target?.closest("[data-panel]") || panels[0];
  for (const panel of panels) panel.hidden = panel !== selected;
  for (const link of nav.querySelectorAll("a")) {
    if (link.hash === "#" + selected.id) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
  if (target && !target.getClientRects().length) return;
  if (target) target.scrollIntoView({block: "start"});
}
showSection();
window.addEventListener("hashchange", showSection);

const copyButton = document.querySelector("[data-copy]");
if (copyButton) {
  copyButton.hidden = false;
  copyButton.addEventListener("click", async () => {
    const input = document.getElementById(copyButton.dataset.copy);
    const status = document.querySelector(".copy-status");
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(input.value);
      } else {
        input.select();
        if (!document.execCommand("copy")) throw new Error("manual copy");
      }
      status.textContent = copyButton.dataset.copied;
    } catch {
      input.focus();
      input.select();
      status.textContent = copyButton.dataset.manual;
    }
  });
}
