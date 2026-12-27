(function () {
  const HTMX_RETRY = { 1006: 1, 1012: 1, 1013: 1 };
  const PING_MS = 5000;
  const STALE_MS = 16000;
  let down = false;
  let awaitingSnapshot = false;
  let retries = 0;
  let reconnectTimer = 0;
  let lastBeat = Date.now();
  let pingTimer = 0;

  function socketElt() {
    const elt = document.querySelector("[ws-connect]");
    return elt && document.body.contains(elt) ? elt : null;
  }

  function live() {
    const elt = socketElt();
    return elt && elt["htmx-internal-data"] && elt["htmx-internal-data"].webSocket;
  }

  function splash() {
    let el = document.getElementById("mg-connection-splash");
    if (el) return el;
    el = document.createElement("div");
    el.id = "mg-connection-splash";
    el.className = "mg-connection-splash";
    el.hidden = true;
    el.innerHTML = '<div class="mg-connection-card" role="alertdialog" aria-live="assertive" aria-modal="true">' +
      '<p class="mg-connection-title">Connection lost</p>' +
      '<p class="mg-connection-text">Trying to reconnect…</p></div>';
    document.body.appendChild(el);
    return el;
  }

  function showSplash() {
    if (!socketElt()) return;
    splash().hidden = false;
    document.documentElement.dataset.socket = "down";
  }

  function hideSplash() {
    const el = document.getElementById("mg-connection-splash");
    if (el) el.hidden = true;
    delete document.documentElement.dataset.socket;
  }

  function markAlive() {
    lastBeat = Date.now();
    if (!down && !awaitingSnapshot) return;
    down = false;
    awaitingSnapshot = false;
    retries = 0;
    clearTimeout(reconnectTimer);
    reconnectTimer = 0;
    hideSplash();
  }

  function markDown() {
    if (!socketElt()) return;
    down = true;
    awaitingSnapshot = false;
    showSplash();
  }

  function scheduleReconnect() {
    const api = live() && live().publicInterface;
    if (!api || typeof api.reconnect !== "function" || reconnectTimer) return;
    const delay = Math.min(8000, 400 * 2 ** Math.min(retries, 4));
    retries += 1;
    reconnectTimer = setTimeout(() => {
      reconnectTimer = 0;
      if (!socketElt() || !down) return;
      const sock = live() && live().socket;
      if (sock && (sock.readyState === WebSocket.OPEN || sock.readyState === WebSocket.CONNECTING)) return;
      api.reconnect();
    }, delay);
  }

  function dropSocket() {
    const sock = live() && live().socket;
    if (sock && sock.readyState === WebSocket.OPEN) sock.close();
    else scheduleReconnect();
  }

  function ping() {
    const api = live() && live().publicInterface;
    const sock = live() && live().socket;
    if (!api || !sock || down || sock.readyState !== WebSocket.OPEN) return;
    try { api.send(JSON.stringify({ type: "ping" })); }
    catch (e) { dropSocket(); }
  }

  function watch() {
    if (pingTimer) return;
    pingTimer = setInterval(() => {
      if (!socketElt()) {
        hideSplash();
        return;
      }
      ping();
      if (!down && Date.now() - lastBeat > STALE_MS) {
        markDown();
        dropSocket();
      }
      if (down && navigator.onLine) scheduleReconnect();
    }, PING_MS);
  }

  document.addEventListener("htmx:wsBeforeMessage", (event) => {
    const raw = event.detail && event.detail.message;
    if (typeof raw !== "string" || raw[0] !== "{") return;
    try {
      if (JSON.parse(raw).type !== "pong") return;
    } catch (e) { return; }
    lastBeat = Date.now();
    event.preventDefault();
  });

  document.addEventListener("htmx:wsAfterMessage", () => {
    if (awaitingSnapshot) markAlive();
    else lastBeat = Date.now();
  });

  document.addEventListener("htmx:wsClose", (event) => {
    const elt = event.target;
    if (!elt || elt.nodeType !== 1 || !elt.hasAttribute("ws-connect")) return;
    if (!document.body.contains(elt)) return;
    markDown();
    const code = event.detail && event.detail.event && event.detail.event.code;
    if (HTMX_RETRY[code]) return;
    scheduleReconnect();
  });

  document.addEventListener("htmx:wsOpen", (event) => {
    const elt = event.target;
    if (!elt || elt.nodeType !== 1 || !elt.hasAttribute("ws-connect")) return;
    lastBeat = Date.now();
    clearTimeout(reconnectTimer);
    reconnectTimer = 0;
    watch();
    if (!down) return;
    awaitingSnapshot = true;
  });

  window.addEventListener("offline", () => {
    if (!socketElt()) return;
    markDown();
    dropSocket();
  });

  window.addEventListener("online", () => {
    if (!socketElt() || !down) return;
    retries = 0;
    clearTimeout(reconnectTimer);
    reconnectTimer = 0;
    scheduleReconnect();
  });

  document.addEventListener("htmx:load", () => {
    if (!socketElt()) hideSplash();
    else watch();
  });

  if (document.readyState !== "loading") watch();
  else document.addEventListener("DOMContentLoaded", watch);
})();
