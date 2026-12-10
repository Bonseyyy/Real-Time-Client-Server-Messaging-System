/*
 * app.js: mobile web UI (Member 4).
 *
 * Talks to the three server layers only through their published interfaces:
 *   - Member 3 REST API     /register /login /logout /users /groups /history   (accounts, groups, persistence)
 *   - Member 2 transport    ChatTransport (/protocol-js/chat-transport.js)    (WebSocket or REST+SSE,
 *                           ACK, dedup, outbox retry, offline replay)
 *   - Member 1 server       ping/pong latency reports feed /stats
 *
 * Addressing: a direct chat sends recipient "<username>", a group chat sends "group:<id>".
 * Every piece of user text is rendered with textContent (never innerHTML).
 */
"use strict";

const $ = (id) => document.getElementById(id);
const HISTORY_PAGE = 1000;

const state = {
  token: null, me: null, storage: true,
  protocol: lsGet("proto") || "ws",
  transport: null,
  users: [], groups: [],
  active: null,                 // "u:<name>" | "g:<id>"
  messages: new Map(),          // conversation key -> [message]
  unread: new Map(), presence: new Map(),
  historySeq: 0,                // /history cursor (messages.seq)
  directoryTimer: null,
};

// ---- small helpers ------------------------------------------------------------
function lsGet(k) { try { return localStorage.getItem(k); } catch (_) { return null; } }
function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (_) { /* full / disabled */ } }
function errorText(err) { return (err && err.message) || "Request failed"; }

async function api(path, { method = "GET", body } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (state.token) headers.Authorization = "Bearer " + state.token;
  const res = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    let msg = data.detail || data.error || res.statusText || "Request failed";
    if (Array.isArray(msg)) msg = msg.map((d) => d.msg).join(", ");   // FastAPI validation errors
    const err = new Error(msg); err.status = res.status; throw err;
  }
  return data;
}

/** Is Member 3's storage wired into the server? (/stats/protocols tells which store is active) */
async function detectStorage() {
  try {
    const s = await api("/stats/protocols");
    return !!(s.store && s.store.store === "sqlite");
  } catch (_) { return true; }
}

// ---- local cache (instant UI on reload; the server stays the source of truth) ---
function cacheKey() { return `chat-ui.v2:${state.me}`; }
function saveLocal() {
  if (!state.me) return;
  const data = [...state.messages.entries()].map(([k, list]) => [k, list.slice(-500)]);
  lsSet(cacheKey(), JSON.stringify({ historySeq: state.historySeq, data }));
}
function loadLocal() {
  try {
    const raw = JSON.parse(lsGet(cacheKey()) || "null");
    state.messages = new Map(raw ? raw.data : []);
    state.historySeq = raw ? raw.historySeq || 0 : 0;
  } catch (_) { state.messages = new Map(); state.historySeq = 0; }
}

// ---- messages ------------------------------------------------------------------
function groupIdOf(m) {
  if (m.group == null || m.group === "") return null;
  const id = Number(String(m.group).replace(/^group:/, ""));
  return Number.isFinite(id) ? id : null;
}
function keyForMessage(m) {
  if (m.group != null) return "g:" + m.group;
  return "u:" + (m.sender === state.me ? m.recipient : m.sender);
}
function normalize(m) {
  return { id: m.id, seq: m.seq, sender: m.sender || state.me, recipient: m.recipient || null,
           group: groupIdOf(m), body: String(m.body ?? ""), ts: Number(m.ts || Date.now()) };
}

function addMessage(raw, { silent = false, pending = false } = {}) {
  const m = normalize(raw);
  if (!m.id) return;
  const key = keyForMessage(m);
  const list = state.messages.get(key) || [];
  const i = list.findIndex((x) => x.id === m.id && x.sender === m.sender);
  if (i >= 0) {
    // same message seen again (history + live push): merge, never duplicate
    const old = list[i];
    list[i] = { ...old, seq: m.seq ?? old.seq, ts: old.pending ? m.ts : old.ts,
                pending: pending && old.pending, acked: old.acked || (!pending && m.sender === state.me) };
  } else {
    list.push({ ...m, pending, acked: !pending && m.sender === state.me });
    list.sort((a, b) => a.ts - b.ts || (a.seq || 0) - (b.seq || 0));
    if (!silent && m.sender !== state.me && key !== state.active)
      state.unread.set(key, (state.unread.get(key) || 0) + 1);
  }
  state.messages.set(key, list);
  if (!state.users.some((u) => "u:" + u.username === key) && key.startsWith("u:"))
    state.users.push({ username: key.slice(2), online: null });
  saveLocal();
  if (!silent) { renderDirectory(); if (key === state.active) renderMessages(); }
}

function updateMine(id, patch) {
  for (const list of state.messages.values()) {
    const m = list.find((x) => x.id === id && x.sender === state.me);
    if (m) { Object.assign(m, patch); break; }
  }
  saveLocal(); renderMessages(); renderOutbox();
}

/** Pull everything newer than our cursor from the database (paged). Fills gaps
 *  after a reload, on a new device, and our own messages sent from other devices. */
async function loadHistory() {
  if (!state.storage || !state.token) return;
  try {
    for (;;) {
      const page = await api(`/history?since=${state.historySeq}&limit=${HISTORY_PAGE}`);
      for (const m of page.messages || []) addMessage(m, { silent: true });
      state.historySeq = Math.max(state.historySeq, page.last_seq || 0);
      if (!page.messages || page.messages.length < HISTORY_PAGE) break;
    }
    saveLocal(); renderDirectory(); renderMessages();
  } catch (err) {
    if (err.status === 401) return sessionExpired();
  }
}

// ---- login ---------------------------------------------------------------------
async function authenticate(register) {
  const username = $("username").value.trim();
  const password = $("password").value;
  $("login-error").textContent = "";
  if (!username || !password) { $("login-error").textContent = "Enter a username and password."; return; }
  try {
    const path = register ? "/register" : "/login";
    const result = await api(path, { method: "POST", body: { username, password } });
    await enterApp(result.token, result.username || username);
  } catch (err) {
    $("login-error").textContent = err.status === 409 ? "That username is taken. Log in instead." : errorText(err);
  }
}

async function enterApp(token, username) {
  state.token = token || null;
  state.me = username;
  try { sessionStorage.setItem("session", JSON.stringify({ token: state.token, username })); } catch (_) {}
  loadLocal();
  $("me-label").textContent = username;
  $("login-screen").classList.add("hidden");
  $("chat-screen").classList.remove("hidden", "in-chat");
  $("protocol").value = state.protocol;
  renderDirectory();
  await refreshDirectory();
  connectTransport();
  loadHistory();
  clearInterval(state.directoryTimer);
  state.directoryTimer = setInterval(refreshDirectory, 15000);
}

function sessionExpired() {
  toast("Session expired. Please log in again.");
  logout();
}

async function logout() {
  const token = state.token;
  if (state.transport) state.transport.close();
  clearInterval(state.directoryTimer);
  if (token) api("/logout", { method: "POST" }).catch(() => {});
  try { sessionStorage.removeItem("session"); } catch (_) {}
  Object.assign(state, { token: null, me: null, active: null, transport: null, messages: new Map(),
    users: [], groups: [], unread: new Map(), presence: new Map(), historySeq: 0 });
  $("chat-screen").classList.add("hidden");
  $("login-screen").classList.remove("hidden");
  $("password").value = "";
  setActiveHeader(null);
}

// ---- transport (Member 2) ---------------------------------------------------------
function connectTransport() {
  if (state.transport) state.transport.close();
  const chat = new ChatTransport({ user: state.me, token: state.token, protocol: state.protocol });
  state.transport = chat;

  chat.on("status", (s) => {
    $("status").textContent = s;
    $("status").className = "status " + s;
    if (s === "online" && state.protocol === "ws") chat.startLatencyReports(5000);
    if (s !== "online") $("rtt").textContent = state.protocol === "ws" ? "RTT –" : "RTT n/a (SSE)";
  });
  chat.on("welcome", () => { loadHistory(); renderOutbox(); });
  chat.on("message", (m) => addMessage(m));
  chat.on("ack", (a) => updateMine(a.id, { pending: false, acked: true, seq: a.seq }));
  chat.on("receipt", (r) => updateMine(r.id, { delivered: true }));
  chat.on("presence", (p) => {
    state.presence.set(p.user, p.online);
    if (!state.users.some((u) => u.username === p.user)) state.users.push({ username: p.user });
    renderDirectory();
    if (state.active) setActiveHeader(state.active);
  });
  chat.on("latency", (ms) => { $("rtt").textContent = `RTT ${ms} ms`; });
  chat.on("sendFailed", (f) => { updateMine(f.id, { pending: false, failed: true, error: f.error }); toast(f.error || "Message could not be sent"); });
  chat.on("error", (e) => { if (!e.id) toast(e.error || "Server error"); });
  chat.connect();
  if (state.protocol === "sse") $("rtt").textContent = "RTT n/a (SSE)";
}

function renderOutbox() {
  const n = state.transport ? state.transport.pendingOutbox().length : 0;
  $("outbox-info").textContent = n ? `${n} waiting to send` : "";
}

// ---- directory (Member 3) ---------------------------------------------------------
async function refreshDirectory() {
  if (!state.me) return;
  if (!state.storage) {
    // Stand-alone server: no accounts table, so list who is connected right now
    // (Member 1's GET /online) plus everyone we already chatted with.
    try {
      const { online = [] } = await api("/online");
      const known = new Map(state.users.map((u) => [u.username, u]));
      for (const name of online) known.set(name, { username: name });
      for (const key of state.messages.keys())
        if (key.startsWith("u:") && !known.has(key.slice(2))) known.set(key.slice(2), { username: key.slice(2) });
      for (const name of known.keys()) state.presence.set(name, online.includes(name));
      // keep people who are online, who we talked to, or whose chat is open; forget the rest
      state.users = [...known.values()].filter((u) => online.includes(u.username) ||
        state.messages.has("u:" + u.username) || state.active === "u:" + u.username);
      $("directory-error").textContent = "";
    } catch (err) { $("directory-error").textContent = "Directory unavailable: " + errorText(err); }
    renderDirectory();
    if (state.active) setActiveHeader(state.active);
    return;
  }
  try {
    const [users, groups] = await Promise.all([api("/users"), api("/groups")]);
    const known = new Map(state.users.map((u) => [u.username, u]));
    for (const u of users.users || []) known.set(u.username, u);
    state.users = [...known.values()];
    for (const u of users.users || []) state.presence.set(u.username, u.online);
    state.groups = groups.groups || [];
    $("directory-error").textContent = "";
    renderDirectory();
    if (state.active) setActiveHeader(state.active);
  } catch (err) {
    if (err.status === 401) return sessionExpired();
    $("directory-error").textContent = "Directory unavailable: " + errorText(err);
  }
}

function lastMessage(key) {
  const list = state.messages.get(key);
  return list && list.length ? list[list.length - 1] : null;
}

function renderDirectory() {
  const item = (key, title, online) => {
    const li = document.createElement("li");
    li.className = state.active === key ? "active" : "";
    li.dataset.key = key;
    const main = document.createElement("div"); main.className = "conv-main";
    const name = document.createElement("span"); name.className = "conv-name"; name.textContent = title;
    const last = lastMessage(key);
    const preview = document.createElement("small"); preview.className = "conv-preview";
    preview.textContent = last ? (last.sender === state.me ? "You: " : (key.startsWith("g:") ? last.sender + ": " : "")) + last.body : "";
    main.append(name, preview); li.appendChild(main);
    const count = state.unread.get(key) || 0;
    if (count) { const b = document.createElement("span"); b.className = "badge"; b.textContent = String(count); li.appendChild(b); }
    if (online !== undefined) {
      const dot = document.createElement("span");
      dot.className = "presence-dot" + (online ? " online" : "");
      dot.title = online ? "Online" : "Offline"; li.appendChild(dot);
    }
    li.addEventListener("click", () => openConversation(key));
    return li;
  };
  const byRecent = (a, b) => ((lastMessage(b.key) || {}).ts || 0) - ((lastMessage(a.key) || {}).ts || 0) || a.title.localeCompare(b.title);

  const users = state.users.filter((u) => u.username !== state.me)
    .map((u) => ({ key: "u:" + u.username, title: u.username, online: !!state.presence.get(u.username) }))
    .sort(byRecent);
  $("user-list").replaceChildren(...users.map((u) => item(u.key, u.title, u.online)));

  const groups = state.groups.map((g) => ({ key: "g:" + g.id, title: g.name })).sort(byRecent);
  $("group-list").replaceChildren(...groups.map((g) => item(g.key, g.title)));
}

// ---- conversation view ------------------------------------------------------------
function setActiveHeader(key) {
  if (!key) { $("chat-title").textContent = "Choose a conversation"; $("chat-sub").textContent = ""; return; }
  if (key.startsWith("g:")) {
    const g = state.groups.find((x) => "g:" + x.id === key);
    $("chat-title").textContent = g ? g.name : "Group " + key.slice(2);
    $("chat-sub").textContent = g ? g.members.join(", ") : "";
  } else {
    const name = key.slice(2);
    $("chat-title").textContent = name;
    $("chat-sub").textContent = state.presence.get(name) ? "online" : "offline";
  }
}

function openConversation(key) {
  state.active = key;
  state.unread.delete(key);
  setActiveHeader(key);
  $("chat-screen").classList.add("in-chat");
  $("message-input").disabled = false; $("send-button").disabled = false;
  renderDirectory(); renderMessages();
  $("message-input").focus();
}

function statusText(m) {
  if (m.sender !== state.me) return "";
  if (m.failed) return " · failed";
  if (m.delivered) return " · ✓✓ delivered";
  if (m.acked) return " · ✓ sent";
  return " · sending…";
}

function renderMessages() {
  const box = $("messages");
  const list = state.messages.get(state.active) || [];
  if (!state.active || !list.length) {
    const p = document.createElement("p"); p.className = "empty muted";
    p.textContent = state.active ? "No messages yet. Say hi!" : "Pick a chat on the left, or press + to start one.";
    box.replaceChildren(p); return;
  }
  const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
  box.replaceChildren(...list.map((m) => {
    const el = document.createElement("article");
    el.className = "msg" + (m.sender === state.me ? " mine" : "") + (m.pending ? " pending" : "") + (m.failed ? " failed" : "");
    el.dataset.id = m.id;
    if (m.group != null && m.sender !== state.me) {
      const who = document.createElement("div"); who.className = "who"; who.textContent = m.sender; el.appendChild(who);
    }
    const body = document.createElement("div"); body.className = "body"; body.textContent = m.body;
    const meta = document.createElement("div"); meta.className = "meta";
    meta.textContent = new Date(m.ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) + statusText(m);
    el.append(body, meta);
    return el;
  }));
  if (nearBottom || list[list.length - 1].sender === state.me) box.scrollTop = box.scrollHeight;
}

function sendMessage(text) {
  const body = text.trim();
  if (!body || !state.active || !state.transport) return;
  const isGroup = state.active.startsWith("g:");
  const target = isGroup ? "group:" + state.active.slice(2) : state.active.slice(2);
  const id = state.transport.send(target, body);
  if (!id) return;
  addMessage({ id, sender: state.me, recipient: isGroup ? null : target,
               group: isGroup ? Number(state.active.slice(2)) : null, body, ts: Date.now() }, { pending: true });
  renderOutbox();
}

// ---- new chat / new group dialog ----------------------------------------------------
let dialogMode = "chat";
function openDialog(mode) {
  dialogMode = mode;
  const isGroup = mode === "group";
  $("dialog-title").textContent = isGroup ? "New group" : "New chat";
  $("dialog-name").value = "";
  $("dialog-name").placeholder = isGroup ? "Group name" : "Or type a username";
  $("dialog-hint").textContent = isGroup ? "Choose members:" : "Choose who to chat with:";
  $("dialog-ok").textContent = isGroup ? "Create" : "Start";
  $("dialog-error").textContent = "";
  const others = state.users.filter((u) => u.username !== state.me);
  if (!others.length) {
    const li = document.createElement("li"); li.className = "muted";
    li.textContent = isGroup ? "No other users yet. Ask a friend to register on their phone."
                             : "Nobody else is online. Type a username above.";
    $("dialog-users").replaceChildren(li);
  } else {
    $("dialog-users").replaceChildren(...others.map((u, i) => {
      const li = document.createElement("li");
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.type = isGroup ? "checkbox" : "radio"; input.name = "pick"; input.value = u.username;
      const span = document.createElement("span"); span.textContent = u.username;
      label.append(input, span); li.appendChild(label); return li;
    }));
  }
  $("dialog").showModal();
  $("dialog-name").focus();
}

async function submitDialog() {
  const picked = [...document.querySelectorAll("#dialog-users input:checked")].map((i) => i.value);
  if (dialogMode === "chat") {
    const typed = $("dialog-name").value.trim();
    const peer = typed || picked[0];
    if (!peer) { $("dialog-error").textContent = "Pick or type a username."; return; }
    if (peer === state.me) { $("dialog-error").textContent = "That is you."; return; }
    $("dialog").close();
    if (!state.users.some((u) => u.username === peer)) state.users.push({ username: peer });
    openConversation("u:" + peer);
    return;
  }
  const name = $("dialog-name").value.trim();
  if (!name) { $("dialog-error").textContent = "Enter a group name."; return; }
  if (!picked.length) { $("dialog-error").textContent = "Pick at least one member."; return; }
  try {
    const g = await api("/groups", { method: "POST", body: { name, members: picked } });
    $("dialog").close();
    await refreshDirectory();
    openConversation("g:" + g.id);
  } catch (err) { $("dialog-error").textContent = errorText(err); }
}

function toast(message) {
  const box = $("notice"); box.textContent = message; box.classList.add("show");
  clearTimeout(toast.timer); toast.timer = setTimeout(() => box.classList.remove("show"), 3500);
}

// ---- wiring -------------------------------------------------------------------------
$("login-form").addEventListener("submit", (e) => {
  e.preventDefault();
  if (state.storage) authenticate(false); else $("demo-button").click();
});
$("register-button").addEventListener("click", () => authenticate(true));
$("demo-button").addEventListener("click", () => {
  const username = $("username").value.trim();
  if (!username) { $("login-error").textContent = "Enter a username."; return; }
  enterApp(null, username);
});
$("logout-button").addEventListener("click", logout);
$("new-group-button").addEventListener("click", () => openDialog("group"));
$("new-chat-button").addEventListener("click", () => openDialog("chat"));
$("dialog-cancel").addEventListener("click", () => $("dialog").close());
$("dialog-form").addEventListener("submit", (e) => { e.preventDefault(); submitDialog(); });
$("back-button").addEventListener("click", () => {
  state.active = null; $("chat-screen").classList.remove("in-chat"); renderDirectory();
});
$("send-form").addEventListener("submit", (e) => {
  e.preventDefault(); sendMessage($("message-input").value); $("message-input").value = "";
});
$("protocol").addEventListener("change", (e) => {
  state.protocol = e.target.value; lsSet("proto", state.protocol);
  if (state.transport) { state.transport.setProtocol(state.protocol); }
  $("rtt").textContent = state.protocol === "ws" ? "RTT –" : "RTT n/a (SSE)";
  toast("Switched to " + (state.protocol === "ws" ? "WebSocket" : "REST + SSE"));
});

(async function boot() {
  state.storage = await detectStorage();
  if (!state.storage) {
    // Server started with CHAT_STORAGE=0: no accounts, any name is accepted.
    // The server as shipped (storage not wired into main.py): name-only login.
    $("demo-button").classList.remove("hidden", "secondary");
    $("demo-button").textContent = "Join chat";
    for (const id of ["password", "login-button", "register-button"]) $(id).classList.add("hidden");
    $("password").required = false;
    $("login-sub").textContent = "Pick a name to start chatting on the local Wi-Fi.";
    $("new-group-button").classList.add("hidden");
    $("group-title").classList.add("hidden");
    $("mode-note").textContent = "Enter a name to join. Accounts and groups appear automatically once the database is connected on the server.";
  }
  try {
    const session = JSON.parse(sessionStorage.getItem("session") || "null");
    if (session && session.username) {
      if (state.storage && session.token) {
        state.token = session.token;
        await api("/me");                       // token still valid?
      }
      await enterApp(session.token, session.username);
    }
  } catch (_) { state.token = null; try { sessionStorage.removeItem("session"); } catch (e) {} }
})();
