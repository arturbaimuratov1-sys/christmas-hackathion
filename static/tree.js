const scene = document.querySelector(".tree-screen");
const lamps = [...scene.querySelectorAll("[data-lamp]")];
async function updateTree() {
  try {
    if (!document.hidden) {
      const response = await fetch(scene.dataset.counts);
      if (response.status === 403) return;
      if (response.ok) {
        const {lit, total} = await response.json();
        lamps.forEach((lamp, i) => lamp.classList.toggle("on", i < lit));
        const counter = document.querySelector("#received-count");
        const text = `${scene.dataset.label} ${lit} ${scene.dataset.of} ${total}`;
        if (counter.textContent !== text) counter.textContent = text;
        if (lit === total) {
          document.querySelector("#treetop").classList.add("on");
          document.querySelector("#tree-caption").textContent = scene.dataset.done;
          return;
        }
      }
    }
  } catch {
    // A projector can reconnect after a Wi-Fi interruption.
  }
  window.setTimeout(updateTree, 2500);
}
updateTree();
