// Matchboard: accounts, device registration and the live dashboard. Same-origin API (/api/...).
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const L = 105, W = 68;
  const HOME = "#e5484d", AWAY = "#3e8ef7", BALL = "#f5c542";
  let token = localStorage.getItem("mb_token");
  let sess = null, deviceId = null, timers = [], momentumHistory = [], lastSummaryAt = 0, mode = "login";

  // ---- helpers ---------------------------------------------------------------------------------
  async function api(path, opts = {}) {
    const res = await fetch(path, {
      ...opts,
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: "Bearer " + token } : {}) },
    });
    if (res.status === 401 && !path.startsWith("/api/login") && !path.startsWith("/api/signup")) {
      signOut("Please sign in again."); throw new Error("401");
    }
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.detail || res.statusText);
    return body;
  }
  const fmtNum = (v, d = 1) => (v === null || v === undefined || Number.isNaN(v) ? "–" : Number(v).toFixed(d));
  const teamName = (t) => (t === "home" ? "Home" : t === "away" ? "Away" : "–");
  const zoneName = { defensive_third: "own third", middle_third: "middle third", final_third: "final third" };
  const periodName = { first_half: "1st half", second_half: "2nd half",
    extra_time_first_half: "Extra time 1", extra_time_second_half: "Extra time 2" };
  function setConn(text, cls) { $("conn").textContent = text; $("dot").className = "dot " + (cls || ""); }
  function el(tag, text, cls) { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; }
  function clearTimers() { timers.forEach(clearTimeout); timers = []; }
  function show(view) {
    for (const v of ["auth-view", "devices-view", "live-view"]) $(v).hidden = v !== view;
    $("topbar").hidden = view === "auth-view";
    $("back").hidden = view !== "live-view";
  }

  // ---- sign in / create account ----------------------------------------------------------------
  function setMode(m) {
    mode = m;
    $("tab-login").className = m === "login" ? "on" : "";
    $("tab-signup").className = m === "signup" ? "on" : "";
    $("auth-btn").textContent = m === "login" ? "Sign in" : "Create account";
    $("password").autocomplete = m === "login" ? "current-password" : "new-password";
    $("auth-error").textContent = "";
  }
  $("tab-login").onclick = () => setMode("login");
  $("tab-signup").onclick = () => setMode("signup");
  $("auth-form").onsubmit = async (e) => {
    e.preventDefault();
    $("auth-btn").disabled = true; $("auth-error").textContent = "";
    try {
      const r = await api("/api/" + (mode === "login" ? "login" : "signup"), { method: "POST",
        body: JSON.stringify({ email: $("email").value.trim(), password: $("password").value }) });
      token = r.token; localStorage.setItem("mb_token", token); localStorage.setItem("mb_email", r.email);
      $("password").value = "";
      route();
    } catch (err) { $("auth-error").textContent = err.message === "Failed to fetch" ? "Cannot reach the server." : err.message; }
    finally { $("auth-btn").disabled = false; }
  };
  function signOut(msg) {
    token = null; sess = null; localStorage.removeItem("mb_token");
    clearTimers(); $("video").removeAttribute("src");
    if (location.hash) history.replaceState(null, "", location.pathname);
    show("auth-view"); setMode("login"); $("auth-error").textContent = msg || "";
  }
  $("logout").onclick = () => signOut();
  $("back").onclick = () => { location.hash = ""; };

  // ---- routing ---------------------------------------------------------------------------------
  function route() {
    clearTimers(); sess = null; $("video").removeAttribute("src");
    if (!token) { show("auth-view"); return; }
    $("who").textContent = localStorage.getItem("mb_email") || "";
    const m = location.hash.match(/^#\/device\/([A-Za-z0-9_-]+)$/);
    if (m) openDevice(m[1]); else openDevices();
  }
  window.addEventListener("hashchange", route);

  // ---- my devices ------------------------------------------------------------------------------
  async function openDevices() {
    show("devices-view"); setConn("", "");
    let me;
    try { me = await api("/api/me"); } catch (e) { return; }
    const box = $("devices"); box.textContent = "";
    if (!me.devices.length) box.append(el("p", "No devices yet. Register the one from your box below.", "muted"));
    for (const d of me.devices) {
      const row = el("div", undefined, "device-row");
      const left = el("div"); left.append(el("div", d.name || d.id, "name"), el("div", d.id, "id"));
      const badge = el("span", "checking…", "badge");
      const open = el("button", "Open"); open.onclick = () => { location.hash = "#/device/" + d.id; };
      const remove = el("button", "Remove", "ghost");
      remove.onclick = async () => {
        if (remove.dataset.confirm !== "1") { remove.dataset.confirm = "1"; remove.textContent = "Click again to remove"; return; }
        await api("/api/devices/" + encodeURIComponent(d.id), { method: "DELETE" }); openDevices();
      };
      const actions = el("div", undefined, "actions"); actions.append(badge, open, remove);
      row.append(left, actions); box.append(row);
      api("/api/devices/" + encodeURIComponent(d.id) + "/session").then((s) => {
        badge.textContent = s.status === "ready" ? "live" : s.status === "starting" ? "starting" : "offline";
        badge.className = "badge" + (s.status === "ready" ? " live" : "");
      }).catch(() => { badge.textContent = "unknown"; });
    }
  }
  $("claim-form").onsubmit = async (e) => {
    e.preventDefault();
    const msg = $("claim-msg"); msg.className = "error"; msg.textContent = "";
    try {
      await api("/api/devices/claim", { method: "POST", body: JSON.stringify({
        device_id: $("claim-id").value.trim(), secret: $("claim-secret").value.trim(), name: $("claim-name").value.trim() }) });
      msg.className = "ok"; msg.textContent = "Device registered.";
      $("claim-id").value = ""; $("claim-secret").value = ""; $("claim-name").value = "";
      openDevices();
    } catch (err) { if (err.message !== "401") msg.textContent = err.message; }
  };

  // ---- live dashboard for one device -----------------------------------------------------------
  function openDevice(id) {
    deviceId = id; show("live-view"); momentumHistory = []; lastSummaryAt = 0; eventsKey = "";
    $("totals").textContent = ""; $("events").textContent = "";
    setConn("Connecting…", "wait");
    loadHistory(); refreshSession();
  }

  async function refreshSession() {
    const id = deviceId;
    try { sess = await api("/api/devices/" + encodeURIComponent(id) + "/session"); }
    catch (e) {
      if (e.message === "401") return;
      const notMine = e.message === "no such device on your account";
      setConn(notMine ? "This device is not on your account" : "Server unreachable, retrying…", "wait");
      if (!notMine) timers.push(setTimeout(refreshSession, 5000));
      return;
    }
    if (id !== deviceId) return;
    if (sess.status !== "ready") {
      const offline = "Offline · plug in the box and switch on the console";
      setConn({ none: offline, stopped: offline, starting: "Analysis server starting… (1–3 min)" }[sess.status] || sess.status, "wait");
      timers.push(setTimeout(refreshSession, 5000));
      return;
    }
    if ($("video-on").checked) setVideo(sess.stream_url);
    timers.push(setTimeout(refreshSession, Math.max(30000, sess.view_expires * 1000 - Date.now() - 60000)));
    if (!pollState.running) pollState();
  }

  function setVideo(url) {
    const img = $("video");
    if (!url) { img.removeAttribute("src"); $("video-empty").hidden = false; return; }
    if (img.dataset.base !== url.split("?")[0] || !img.getAttribute("src")) { img.dataset.base = url.split("?")[0]; img.src = url; }
  }
  $("video").onload = () => { $("video-empty").hidden = true; };
  $("video").onerror = () => { $("video-empty").hidden = false; $("video").removeAttribute("src"); };
  $("video-on").onchange = () => setVideo($("video-on").checked && sess ? sess.stream_url : null);

  async function pollState() {
    pollState.running = true;
    if (!token || !sess || sess.status !== "ready" || $("live-view").hidden) { pollState.running = false; return; }
    try {
      const r = await fetch(sess.state_url);
      if (r.status === 401) { pollState.running = false; return refreshSession(); }
      render(await r.json());
      if (Date.now() - lastSummaryAt > 10000) { lastSummaryAt = Date.now(); loadSummary(); }
      if ($("video-on").checked && !$("video").getAttribute("src")) setVideo(sess.stream_url);
    } catch (e) {
      setConn("Analysis server not answering, retrying…", "wait");
      pollState.running = false; timers.push(setTimeout(refreshSession, 4000)); return;
    }
    timers.push(setTimeout(pollState, 1000));
  }

  // ---- render live state -----------------------------------------------------------------------
  function render(st) {
    const live = st.stream_live;
    setConn(live ? (st.analysis_active ? "Live · play on" : "Live · " + (st.phase || "").replace("_", " ")) : "Device connected, no picture right now", live ? "on" : "wait");
    $("score").textContent = st.score ? `${st.score[0]} : ${st.score[1]}` : "– : –";
    $("minute").textContent = st.minute || st.clock || "–";
    $("period").textContent = periodName[st.period_name] || "";
    $("phase").textContent = (st.phase || "").replace(/_/g, " ");

    const s = st.stats || {};
    const active = st.analysis_active;
    $("poss").textContent = active ? teamName(st.possession) : "–";
    $("poss").style.color = st.possession === "home" ? HOME : st.possession === "away" ? AWAY : "";
    $("zone").textContent = active && s.ball_zone ? zoneName[s.ball_zone] : "–";
    $("pressure").textContent = active ? fmtNum(st.pressure, 2) : "–";
    $("pressure-bar").style.width = active ? Math.min(100, (st.pressure || 0) / 2.5 * 100) + "%" : "0";
    $("nearest").textContent = active && s.nearest_defender_m != null ? fmtNum(s.nearest_defender_m) + " m" : "–";
    $("shot").textContent = active && st.shot_likelihood != null ? Math.round(st.shot_likelihood * 100) + "%" : "–";
    const pr = s.pressing || {};
    $("pressing").textContent = pr.home ? `${pr.home.within_15m} / ${pr.away.within_15m}` : "–";

    const m = typeof s.momentum === "number" ? s.momentum : null;
    const bar = $("mom-bar");
    if (m !== null) {
      bar.style.left = m >= 0 ? "50%" : 50 + m * 50 + "%";
      bar.style.width = Math.abs(m) * 50 + "%";
      bar.style.background = m >= 0 ? HOME : AWAY;
      const now = Date.now() / 1000;
      momentumHistory.push([now, m]);
      momentumHistory = momentumHistory.filter(([t]) => now - t < 600);
    }
    drawMomentum();
    renderShape(s.shape);
    drawPitch(st.minimap, st.possession, s.carrier_id, st.home_attacks_right, s.shape, active);
    $("attack-dir").textContent = st.home_attacks_right == null ? "" : `Home attacks ${st.home_attacks_right ? "→" : "←"}`;
    renderEvents(st.events || []);
  }

  function renderShape(shape) {
    const rows = [["Defensive line height", "line_height"], ["Block height", "block_height"], ["Length", "length"], ["Width", "width"], ["Compactness", "compactness"]];
    const body = $("shape-body"); body.textContent = "";
    for (const [label, k] of rows) {
      const tr = el("tr");
      tr.append(el("td", label), el("td", shape && shape.home ? fmtNum(shape.home[k]) : "–"), el("td", shape && shape.away ? fmtNum(shape.away[k]) : "–"));
      body.append(tr);
    }
  }

  // ---- pitch -----------------------------------------------------------------------------------
  function drawPitch(mm, poss, carrier, har, shape, active) {
    const c = $("pitch"), g = c.getContext("2d");
    const sx = c.width / L, sy = c.height / W;
    g.clearRect(0, 0, c.width, c.height);
    g.fillStyle = "#1b4d2e"; g.fillRect(0, 0, c.width, c.height);
    for (let i = 0; i < 10; i++) if (i % 2) { g.fillStyle = "rgba(255,255,255,0.025)"; g.fillRect(i * c.width / 10, 0, c.width / 10, c.height); }
    g.strokeStyle = "#7fae8d"; g.lineWidth = 2;
    g.strokeRect(1, 1, c.width - 2, c.height - 2);
    g.beginPath(); g.moveTo(c.width / 2, 0); g.lineTo(c.width / 2, c.height); g.stroke();
    g.beginPath(); g.arc(c.width / 2, c.height / 2, 9.15 * sx, 0, Math.PI * 2); g.stroke();
    for (const side of [0, 1]) {
      const x0 = side ? c.width : 0, dir = side ? -1 : 1;
      g.strokeRect(Math.min(x0, x0 + dir * 16.5 * sx), (W / 2 - 20.16) * sy, 16.5 * sx, 40.32 * sy);
      g.strokeRect(Math.min(x0, x0 + dir * 5.5 * sx), (W / 2 - 9.16) * sy, 5.5 * sx, 18.32 * sy);
    }
    if (!mm || !active) {
      g.fillStyle = "rgba(0,0,0,.35)"; g.fillRect(0, 0, c.width, c.height);
      g.fillStyle = "#cfd6e4"; g.font = "28px system-ui"; g.textAlign = "center";
      g.fillText("Positions show while the ball is in play", c.width / 2, c.height / 2);
      return;
    }
    // defensive lines
    if (har != null && shape) {
      g.setLineDash([10, 8]); g.lineWidth = 2;
      for (const team of ["home", "away"]) {
        const sh = shape[team]; if (!sh || sh.line_height == null) continue;
        const attacksRight = team === "home" ? har : !har;
        const x = (attacksRight ? sh.line_height : L - sh.line_height) * sx;
        g.strokeStyle = team === "home" ? HOME : AWAY;
        g.beginPath(); g.moveTo(x, 0); g.lineTo(x, c.height); g.stroke();
      }
      g.setLineDash([]);
    }
    for (const team of ["home", "away"]) {
      for (const p of mm[team] || []) {
        const x = p.x * sx, y = p.y * sy, col = team === "home" ? HOME : AWAY;
        g.strokeStyle = col; g.lineWidth = 2;
        g.beginPath(); g.moveTo(x, y); g.lineTo(x + p.vx * sx * 0.8, y + p.vy * sy * 0.8); g.stroke();
        g.fillStyle = col;
        g.beginPath();
        if (team === "home") g.arc(x, y, 13, 0, Math.PI * 2);
        else { g.moveTo(x, y - 15); g.lineTo(x + 14, y + 11); g.lineTo(x - 14, y + 11); g.closePath(); }
        g.fill();
        if (team === poss && p.id === carrier) { g.strokeStyle = "#fff"; g.lineWidth = 4; g.beginPath(); g.arc(x, y, 21, 0, Math.PI * 2); g.stroke(); }
      }
    }
    if (mm.ball) {
      g.fillStyle = BALL; g.strokeStyle = "#000"; g.lineWidth = 2;
      g.beginPath(); g.arc(mm.ball[0] * sx, mm.ball[1] * sy, 9, 0, Math.PI * 2); g.fill(); g.stroke();
    }
  }

  function drawMomentum() {
    const c = $("mom-chart"), g = c.getContext("2d");
    g.clearRect(0, 0, c.width, c.height);
    g.strokeStyle = "#2a3140"; g.lineWidth = 1;
    g.beginPath(); g.moveTo(0, c.height / 2); g.lineTo(c.width, c.height / 2); g.stroke();
    if (momentumHistory.length < 2) return;
    const t0 = momentumHistory[momentumHistory.length - 1][0] - 600;
    const pts = momentumHistory.map(([t, v]) => [(t - t0) / 600 * c.width, c.height / 2 - v * (c.height / 2 - 4)]);
    for (const [sign, col] of [[1, HOME], [-1, AWAY]]) {
      g.save(); g.beginPath();
      if (sign > 0) g.rect(0, 0, c.width, c.height / 2); else g.rect(0, c.height / 2, c.width, c.height / 2);
      g.clip();
      g.fillStyle = col + "55"; g.strokeStyle = col; g.lineWidth = 2;
      g.beginPath(); g.moveTo(pts[0][0], c.height / 2);
      for (const [x, y] of pts) g.lineTo(x, y);
      g.lineTo(pts[pts.length - 1][0], c.height / 2); g.closePath(); g.fill();
      g.beginPath(); pts.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.stroke();
      g.restore();
    }
    g.fillStyle = "#8a93a6"; g.font = "11px system-ui"; g.fillText("last 10 min", 4, 12);
  }

  // ---- events ----------------------------------------------------------------------------------
  let eventsKey = "";
  function eventLabel(e) {
    switch (e.event) {
      case "goal": return [`⚽ Goal ${teamName(e.team)}${e.score ? " · " + e.score : ""}${e.unseen ? " (missed live)" : ""}`, "goal"];
      case "match_start": return ["▶ Match start" + (e.joined_late ? " (joined late)" : ""), ""];
      case "period_end": return ["⏸ " + (e.name || "").replace(/_/g, " ") + (e.score ? " · " + e.score : ""), ""];
      case "period_start": return ["▶ " + (periodName[e.name] || e.name), ""];
      case "full_time": return ["⏹ Full time · " + (e.score || ""), "goal"];
      case "dangerous_attack": return [`↗ ${teamName(e.team)} attack in the final third`, ""];
      case "score_correction": return [`Score corrected ${e.from} → ${e.to}`, ""];
      default: return [e.event, ""];
    }
  }
  function renderEvents(evts) {
    const key = evts.length + ":" + (evts.length ? JSON.stringify(evts[evts.length - 1]) : "");
    if (key === eventsKey) return;
    eventsKey = key;
    const ul = $("events"); ul.textContent = "";
    for (const e of evts.slice().reverse().slice(0, 150)) {
      const [label, cls] = eventLabel(e);
      const li = el("li", undefined, cls);
      li.append(el("span", e.minute || e.timestamp || "", "t"), el("span", label));
      ul.append(li);
    }
    if (!evts.length) ul.append(el("li", "Nothing yet", "muted"));
  }

  // ---- totals ----------------------------------------------------------------------------------
  async function loadSummary() {
    try {
      const r = await fetch(sess.summary_url);
      if (!r.ok) return;
      renderTotals((await r.json()).stats, $("totals"), $("totals-note"));
    } catch (e) { /* next round */ }
  }

  function renderTotals(t, box, note) {
    box.textContent = "";
    if (!t) { box.append(el("p", "No live play analysed yet.", "muted")); return; }
    if (note) note.textContent = t.per_minute_note || "";
    const pair = (label, h, a, fmt = (v) => v, share = true) => {
      const row = el("div", undefined, "stat-row");
      const top = el("div", undefined, "top");
      top.append(el("b", h == null ? "–" : fmt(h)), el("span", label), el("b", a == null ? "–" : fmt(a)));
      row.append(top);
      if (share && h != null && a != null && h + a > 0) {
        const b = el("div", undefined, "bar2"), i1 = el("i"), i2 = el("i");
        i1.style.width = (100 * h / (h + a)) + "%"; i2.style.width = (100 * a / (h + a)) + "%";
        b.append(i1, i2); row.append(b);
      }
      box.append(row);
    };
    const pct = (v) => v.toFixed(0) + "%";
    const P = t.possession_pct || {}, F = t.field_tilt_pct || {}, pa = t.passes || {};
    pair("Possession", P.home, P.away, pct);
    pair("Field tilt (final-third possession)", F.home, F.away, pct);
    pair("Passes", pa.home && pa.home.attempted, pa.away && pa.away.attempted);
    pair("Pass completion", pa.home && pa.home.completion_pct, pa.away && pa.away.completion_pct, pct, false);
    pair("Dangerous attacks", t.dangerous_attacks && t.dangerous_attacks.home, t.dangerous_attacks && t.dangerous_attacks.away);
    pair("Balls won high up the pitch", t.balls_won_high && t.balls_won_high.home, t.balls_won_high && t.balls_won_high.away);
    pair("Turnovers (lost the ball)", t.turnovers && t.turnovers.home, t.turnovers && t.turnovers.away);
    pair("PPDA (lower = more pressing)", t.ppda && t.ppda.home, t.ppda && t.ppda.away, (v) => v.toFixed(1), false);
    pair("Average pressure applied", t.avg_pressure_applied && t.avg_pressure_applied.home, t.avg_pressure_applied && t.avg_pressure_applied.away, (v) => v.toFixed(2), false);
    const sh = t.avg_shape || {};
    pair("Avg defensive line (m)", sh.home && sh.home.line_height_m, sh.away && sh.away.line_height_m, (v) => v.toFixed(1), false);
    pair("Minimap distance (km)", t.distance_km_minimap && t.distance_km_minimap.home, t.distance_km_minimap && t.distance_km_minimap.away, (v) => v.toFixed(1), false);
    const best = (t.best_shots || []).slice(0, 3).map((b) => `${teamName(b.team)} ${Math.round(b.likelihood * 100)}%`).join(" · ");
    if (best) box.append(el("p", "Best chances: " + best, "muted"));
  }

  // ---- history ---------------------------------------------------------------------------------
  async function loadHistory() {
    const ul = $("history"); ul.textContent = "";
    try {
      const list = await api("/api/devices/" + encodeURIComponent(deviceId) + "/matches");
      if (!list.length) { ul.append(el("li", "No finished matches saved yet", "muted")); return; }
      for (const m of list) {
        const li = el("li");
        li.append(el("span", new Date(m.created * 1000).toLocaleString()), el("b", m.score ? m.score.replace("-", " : ") : "–"));
        li.onclick = () => openMatch(m.id);
        ul.append(li);
      }
    } catch (e) { if (e.message !== "401") ul.append(el("li", "Could not load past matches", "muted")); }
  }
  $("refresh-history").onclick = loadHistory;

  async function openMatch(id) {
    const m = await api("/api/matches/" + encodeURIComponent(id));
    const box = $("match-detail"); box.textContent = "";
    box.append(el("h2", `Final score ${m.score ? m.score[0] + " : " + m.score[1] : "–"}`));
    const goals = (m.events || []).filter((e) => e.event === "goal");
    box.append(el("p", goals.length ? goals.map((g) => `${g.minute || "?"} ${teamName(g.team)}`).join(" · ") : "No goals recorded", "muted"));
    const t = el("div"); box.append(t);
    renderTotals(m.stats, t, null);
    $("match-dialog").showModal();
  }

  route();
})();
