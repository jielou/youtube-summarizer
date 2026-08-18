(() => {
  if (window.__youtubeSummarySyncLoaded) return;
  window.__youtubeSummarySyncLoaded = true;

  const VIDEO_ID_RE = /^[A-Za-z0-9_-]{11}$/;
  const FONT_SCALE_KEY = "youtubeSummaryFontScale";
  const state = { videoId: null, summary: null, activeSection: -1, activePoint: -1, host: null, app: null, fontScale: 1 };

  function currentVideoId() {
    const url = new URL(window.location.href);
    let candidate = url.searchParams.get("v") || "";
    const path = url.pathname.split("/").filter(Boolean);
    if (!candidate && ["shorts", "embed", "live"].includes(path[0])) candidate = path[1] || "";
    return VIDEO_ID_RE.test(candidate) ? candidate : null;
  }

  function toSeconds(value) {
    if (typeof value !== "string") return 0;
    const parts = value.trim().split(":").map(Number);
    if (!parts.length || parts.some((part) => !Number.isFinite(part))) return 0;
    return parts.reduce((total, part) => total * 60 + part, 0);
  }

  function displayTime(seconds) {
    seconds = Math.max(0, Math.floor(seconds || 0));
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const secs = seconds % 60;
    return hours ? `${hours}:${String(minutes).padStart(2, "0")}:${String(secs).padStart(2, "0")}` : `${minutes}:${String(secs).padStart(2, "0")}`;
  }

  function escapeHtml(value) {
    return String(value || "").replace(/[&<>'"]/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#039;", '"': "&quot;" })[character]);
  }

  function applyFontScale() {
    const card = state.app?.querySelector(".card");
    if (card) card.style.setProperty("--font-scale", String(state.fontScale));
  }

  function adjustFontScale(change) {
    state.fontScale = Math.round(Math.min(1.5, Math.max(0.9, state.fontScale + change)) * 10) / 10;
    applyFontScale();
    chrome.storage.local.set({ [FONT_SCALE_KEY]: state.fontScale }).catch(() => {});
  }

  function headerTools(refreshTitle) {
    return `<div class="header-tools"><button class="font-control" data-action="font-decrease" title="Decrease summary text size" aria-label="Decrease summary text size">A−</button><button class="font-control" data-action="font-increase" title="Increase summary text size" aria-label="Increase summary text size">A+</button><button class="icon" data-action="refresh" title="${refreshTitle}">↻</button></div>`;
  }

  function ensurePanel() {
    const target = document.querySelector("#secondary-inner");
    if (!state.host) {
      state.host = document.createElement("div");
      state.host.id = "youtube-summary-sync-host";
      state.host.attachShadow({ mode: "open" });
      state.app = document.createElement("div");
      state.host.shadowRoot.append(state.app);
      state.app.addEventListener("click", onPanelClick);
    }
    if (target && state.host.parentElement !== target) target.prepend(state.host);
    return Boolean(target);
  }

  function shell(content) {
    return `<style>
      :host { all: initial; }
      * { box-sizing: border-box; }
      .card { --font-scale:1; --ink:#182033; --muted:#69738a; --line:#e4e8f0; --accent:#5548e8; color:var(--ink); background:#fff; border:1px solid var(--line); border-radius:16px; margin:0 0 16px; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; box-shadow:0 6px 20px rgba(29,39,70,.09); overflow:hidden; position:sticky; top:12px; display:flex; flex-direction:column; max-height:calc(100vh - 24px); }
      .head { padding:14px 15px 12px; background:linear-gradient(135deg,#f6f5ff,#eef3ff); border-bottom:1px solid var(--line); flex:0 0 auto; }
      .eyebrow { display:flex; align-items:center; justify-content:space-between; gap:8px; color:#6558d8; font-size:calc(12px * var(--font-scale)); font-weight:800; letter-spacing:.08em; text-transform:uppercase; } .header-tools { display:flex; align-items:center; gap:4px; } .font-control { min-width:31px; color:#5d52c8; background:#fff; border:1px solid #d9d5fc; border-radius:7px; padding:4px 5px; font-size:calc(11px * var(--font-scale)); font-weight:800; line-height:1; }
      h1 { margin:7px 0 0; font-size:calc(19px * var(--font-scale)); line-height:1.35; letter-spacing:-.015em; color:var(--ink); }
      button { font:inherit; cursor:pointer; } button:focus-visible { outline:2px solid #5548e8; outline-offset:2px; } .icon { color:var(--muted); background:transparent; border:0; padding:3px 0 3px 6px; font-size:calc(18px * var(--font-scale)); }
      .body { padding:15px; min-height:0; flex:1 1 auto; display:flex; flex-direction:column; overflow:hidden; } .status { padding:9px 3px; color:var(--muted); font-size:calc(15px * var(--font-scale)); line-height:1.55; } .status strong { color:var(--ink); }
      .refresh { margin-top:11px; border:1px solid #cfcaff; color:#4c40d2; background:#f4f2ff; border-radius:9px; padding:8px 11px; font-size:calc(13px * var(--font-scale)); font-weight:700; }
      .now { padding:12px; border:1px solid #dedaff; border-radius:11px; background:#f8f7ff; margin-bottom:12px; flex:0 0 auto; } .now-label { color:#675bd4; font-size:calc(11px * var(--font-scale)); font-weight:800; letter-spacing:.08em; text-transform:uppercase; } .now-title { margin-top:4px; font-size:calc(15px * var(--font-scale)); font-weight:750; line-height:1.4; } .now-summary { margin-top:6px; color:#566176; font-size:calc(14px * var(--font-scale)); line-height:1.5; }
      .timeline-scroll { min-height:0; flex:1 1 auto; overflow-y:auto; overscroll-behavior:contain; margin:0 -5px; padding:0 5px; scrollbar-color:#c5c1ed transparent; scrollbar-width:thin; } .timeline-scroll::-webkit-scrollbar { width:7px; } .timeline-scroll::-webkit-scrollbar-thumb { background:#c5c1ed; border-radius:999px; } .timeline { display:flex; flex-direction:column; gap:3px; padding-right:3px; } .section, .point { width:100%; display:flex; text-align:left; gap:9px; border:0; color:#4d586c; background:transparent; border-radius:9px; padding:11px 10px; line-height:1.5; } .section:hover, .point:hover { background:#f3f2ff; color:var(--ink); } .section.active { background:#f0efff; color:#362ab3; } .time { flex:0 0 auto; padding-top:2px; color:#7b75ba; font:650 calc(12px * var(--font-scale)) ui-monospace,SFMono-Regular,Menlo,monospace; } .section.active .time { color:#4f42dc; } .section-title { font-size:calc(15px * var(--font-scale)); font-weight:700; } .points { display:none; margin:0 0 6px 28px; border-left:2px solid #e4e1ff; padding-left:5px; } .points.active { display:block; } .point { padding:8px 9px; font-size:calc(14px * var(--font-scale)); } .point.active { color:#372ab6; font-weight:700; } .point .time { font-size:calc(11px * var(--font-scale)); }
      .foot { display:flex; justify-content:space-between; gap:8px; padding:12px 15px; border-top:1px solid var(--line); color:var(--muted); font-size:calc(11px * var(--font-scale)); flex:0 0 auto; } .tag { display:inline-block; margin-right:5px; color:#5d52c8; }
      @media (max-width: 1000px) { .card { margin-top:10px; } }
    </style><section class="card" style="--font-scale:${state.fontScale}">${content}</section>`;
  }

  function renderLoading() {
    state.app.innerHTML = shell(`<div class="head"><div class="eyebrow"><span>YouTube Summary</span>${headerTools("Reload summary")}</div><h1>Looking up your local summary…</h1></div><div class="body"><p class="status">Matching this video with your local <strong>summary.json</strong>.</p></div>`);
  }

  function renderEmpty(status) {
    const offline = status === "offline";
    const title = offline ? "Local Summary Bridge is not running" : "No local summary for this video";
    const copy = offline
      ? "Start the read-only Bridge, then refresh this panel. Its command is in the extension setup guide."
      : "Use the existing Summarize Video workflow first. When it creates summary.json, refresh this panel.";
    state.app.innerHTML = shell(`<div class="head"><div class="eyebrow"><span>YouTube Summary</span>${headerTools("Try again")}</div><h1>${title}</h1></div><div class="body"><p class="status">${copy}</p><button class="refresh" data-action="refresh">Refresh</button></div>`);
  }

  function renderReady() {
    const summary = state.summary;
    const sections = summary.sections || [];
    const sectionRows = sections.map((section, index) => {
      const pointRows = (section.key_points || []).map((point, pointIndex) => `<button class="point" data-point="${index}:${pointIndex}" data-seek="${toSeconds(point.time)}"><span class="time">${escapeHtml(point.time)}</span><span>${escapeHtml(point.text)}</span></button>`).join("");
      return `<div><button class="section" data-section="${index}" data-seek="${toSeconds(section.time)}"><span class="time">${escapeHtml(section.time)}</span><span class="section-title">${escapeHtml(section.title)}</span></button><div class="points" data-points="${index}">${pointRows}</div></div>`;
    }).join("");
    const tags = (summary.tags || []).slice(0, 4).map((tag) => `<span class="tag">#${escapeHtml(tag)}</span>`).join("");
    state.app.innerHTML = shell(`<div class="head"><div class="eyebrow"><span>YouTube Summary · synced</span>${headerTools("Reload from local files")}</div><h1>${escapeHtml(summary.title)}</h1></div><div class="body"><div class="now"><div class="now-label">Watching <span data-current-time>0:00</span></div><div class="now-title" data-now-title></div><div class="now-summary" data-now-summary></div></div><div class="timeline-scroll"><div class="timeline">${sectionRows || '<p class="status">This summary has no timestamped sections yet.</p>'}</div></div></div><div class="foot"><span>${tags}</span><span>${escapeHtml(summary.duration || "")}</span></div>`);
    updateSync(true);
  }

  function videoElement() {
    return document.querySelector("video.html5-main-video") || document.querySelector("video");
  }

  function updateSync(force = false) {
    if (!state.summary || !state.app) return;
    const video = videoElement();
    const seconds = video?.currentTime || 0;
    const sections = state.summary.sections || [];
    let sectionIndex = -1;
    sections.forEach((section, index) => { if (toSeconds(section.time) <= seconds) sectionIndex = index; });
    const points = sectionIndex >= 0 ? (sections[sectionIndex].key_points || []) : [];
    let pointIndex = -1;
    points.forEach((point, index) => { if (toSeconds(point.time) <= seconds) pointIndex = index; });
    if (!force && sectionIndex === state.activeSection && pointIndex === state.activePoint) {
      const label = state.app.querySelector("[data-current-time]");
      if (label) label.textContent = displayTime(seconds);
      return;
    }
    state.activeSection = sectionIndex;
    state.activePoint = pointIndex;
    state.app.querySelectorAll(".section").forEach((node) => node.classList.toggle("active", Number(node.dataset.section) === sectionIndex));
    state.app.querySelectorAll(".points").forEach((node) => node.classList.toggle("active", Number(node.dataset.points) === sectionIndex));
    state.app.querySelectorAll(".point").forEach((node) => node.classList.toggle("active", node.dataset.point === `${sectionIndex}:${pointIndex}`));
    const active = sections[sectionIndex];
    const title = state.app.querySelector("[data-now-title]");
    const summary = state.app.querySelector("[data-now-summary]");
    const label = state.app.querySelector("[data-current-time]");
    if (title) title.textContent = active ? active.title : "Introduction";
    if (summary) summary.textContent = active ? active.summary : "Press play to follow the summary along the video.";
    if (label) label.textContent = displayTime(seconds);
  }

  function onPanelClick(event) {
    const target = event.target.closest("button");
    if (!target) return;
    event.preventDefault();
    event.stopPropagation();
    if (target.dataset.action === "font-decrease") {
      adjustFontScale(-0.1);
      return;
    }
    if (target.dataset.action === "font-increase") {
      adjustFontScale(0.1);
      return;
    }
    if (target.dataset.action === "refresh") {
      loadSummary();
      return;
    }
    if (target.dataset.seek !== undefined) {
      const video = videoElement();
      if (video) {
        video.currentTime = Number(target.dataset.seek);
        video.play().catch(() => {});
        updateSync(true);
      }
    }
  }

  async function loadSummary() {
    const videoId = currentVideoId();
    if (!videoId || !ensurePanel()) return;
    state.videoId = videoId;
    state.summary = null;
    state.activeSection = -1;
    state.activePoint = -1;
    renderLoading();
    try {
      const response = await chrome.runtime.sendMessage({ type: "youtube-summary:load", videoId });
      if (state.videoId !== videoId) return;
      if (response?.status === "ready") {
        state.summary = response.summary;
        renderReady();
      } else {
        renderEmpty(response?.status === "offline" ? "offline" : "not_found");
      }
    } catch {
      if (state.videoId === videoId) renderEmpty("offline");
    }
  }

  function handleNavigation() {
    const videoId = currentVideoId();
    if (!videoId) return;
    if (videoId !== state.videoId || !state.host?.isConnected) loadSummary();
    else ensurePanel();
  }

  window.addEventListener("yt-navigate-finish", () => setTimeout(handleNavigation, 250));
  document.addEventListener("timeupdate", updateSync, true);
  chrome.storage.local.get(FONT_SCALE_KEY).then(({ [FONT_SCALE_KEY]: savedScale }) => {
    if (typeof savedScale === "number" && savedScale >= 0.9 && savedScale <= 1.5) {
      state.fontScale = savedScale;
      applyFontScale();
    }
  }).catch(() => {});
  setInterval(handleNavigation, 1000);
  setInterval(updateSync, 1000);
  setTimeout(handleNavigation, 700);
})();
