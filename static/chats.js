const conversations = document.querySelector("[data-live-chats]");
if (conversations) {
  const latest = new Map();
  async function refresh() {
    try {
      if (!document.hidden) {
        const response = await fetch(conversations.dataset.liveChats);
        if (response.status === 403) return;
        if (response.ok) {
          const fragments = await response.json();
          for (const feed of conversations.querySelectorAll("[data-feed]")) {
            const side = feed.dataset.feed;
            if (latest.get(side) !== fragments[side] && !feed.contains(document.activeElement)) {
              // Only the server-rendered, autoescaped thread changes. Drafts stay in place.
              feed.innerHTML = fragments[side];
              latest.set(side, fragments[side]);
            }
          }
        }
      }
    } catch {
      // Reconnect automatically after a temporary loss of network.
    }
    window.setTimeout(refresh, 3000);
  }
  refresh();
}
