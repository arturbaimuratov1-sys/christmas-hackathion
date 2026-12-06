const statusLine = document.querySelector("[data-delivery]");
if (statusLine) {
  async function checkDelivery() {
    try {
      if (!document.hidden) {
        const response = await fetch(statusLine.dataset.delivery);
        if (response.status === 403) return;
        if (response.ok && (await response.json()).received) {
          statusLine.textContent = statusLine.dataset.done;
          return;
        }
      }
    } catch {
      // Retry after a temporary network interruption.
    }
    window.setTimeout(checkDelivery, 3500);
  }
  checkDelivery();
}
