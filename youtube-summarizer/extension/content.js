(() => {
  if (window.__youtubeSummarySyncLoaded) return;
  window.__youtubeSummarySyncLoaded = true;

  const VIDEO_ID_RE = /^[A-Za-z0-9_-]{11}$/;
  const FONT_SCALE_KEY = "youtubeSummaryFontScale";
  const state = {
    videoId: null,
    summary: null,
    progress: null,
    activeSection: -1,
    activePoint: -1,
    adActive: false,
    host: null,
    app: null,
    fontScale: 1,
    tracking: {
      videoId: null,
      pendingPlayed: 0,
      sessionPlayed: 0,
      lastMediaTime: null,
      lastSampleAt: null,
      lastPosition: 0,
      duration: 0,
      lastSeekAt: 0,
      completionSent: false,
      pendingCompletion: false,
      flushing: false
    }
  };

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

  function emptyProgress(videoId) {
    return {
      video_id: videoId,
      status: "not_started",
      watched_seconds: 0,
      last_position_seconds: 0,
      duration_seconds: 0,
      completed_at: null
    };
  }

  function progressView() {
    const progress = state.progress || emptyProgress(state.videoId);
    const status = ["not_started", "in_progress", "completed"].includes(progress.status) ? progress.status : "not_started";
    const watched = Math.max(0, Number(progress.watched_seconds) || 0);
    const position = Math.max(0, Number(progress.last_position_seconds) || 0);
    if (status === "completed") {
      return { status, label: "Watched", detail: "Completed" };
    }
    if (status === "in_progress") {
      return { status, label: "In progress", detail: `${displayTime(watched)} watched · resume at ${displayTime(position)}` };
    }
    return {
      status,
      label: "Not started",
      detail: watched > 0 ? `${displayTime(watched)} of 10:00 needed to start` : "Play 10 minutes to mark as started"
    };
  }

  function watchControls() {
    const view = progressView();
    return `<div class="watch-row"><div class="watch-copy"><span class="watch-badge ${view.status}" data-watch-badge>${view.label}</span><span class="watch-detail" data-watch-detail>${view.detail}</span></div><div class="watch-actions" role="group" aria-label="Watch status"><button class="watch-choice" data-action="watch-status" data-watch-status="not_started" aria-pressed="${view.status === "not_started"}">Not started</button><button class="watch-choice" data-action="watch-status" data-watch-status="in_progress" aria-pressed="${view.status === "in_progress"}">Started</button><button class="watch-choice" data-action="watch-status" data-watch-status="completed" aria-pressed="${view.status === "completed"}">Watched</button></div></div>`;
  }

  function updateWatchControls(errorMessage = "") {
    if (!state.app) return;
    const view = progressView();
    const badge = state.app.querySelector("[data-watch-badge]");
    const detail = state.app.querySelector("[data-watch-detail]");
    if (badge) {
      badge.className = `watch-badge ${view.status}`;
      badge.textContent = view.label;
    }
    if (detail) detail.textContent = errorMessage || view.detail;
    state.app.querySelectorAll('[data-action="watch-status"]').forEach((button) => {
      const active = button.dataset.watchStatus === view.status;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });
  }

  function escapeHtml(value) {
    return String(value || "").replace(/[&<>'"]/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#039;", '"': "&quot;" })[character]);
  }

  function summaryText(item, field) {
    const english = item?.[field];
    const chinese = item?.[`${field}_zh`];
    return (typeof english === "string" && english.trim())
      || (typeof chinese === "string" && chinese.trim())
      || "";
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
      .watch-row { display:flex; align-items:center; justify-content:space-between; gap:10px; padding:10px 12px; margin-bottom:10px; border:1px solid var(--line); border-radius:11px; background:#fbfcff; flex:0 0 auto; } .watch-copy { min-width:0; display:flex; align-items:center; gap:8px; flex-wrap:wrap; } .watch-badge { display:inline-flex; align-items:center; min-height:24px; padding:3px 8px; border-radius:999px; font-size:calc(11px * var(--font-scale)); font-weight:800; white-space:nowrap; } .watch-badge.not_started { color:#596276; background:#eef0f4; } .watch-badge.in_progress { color:#8b4f08; background:#fff0cd; } .watch-badge.completed { color:#147343; background:#dff6e8; } .watch-detail { color:var(--muted); font-size:calc(11px * var(--font-scale)); line-height:1.35; } .watch-actions { display:flex; align-items:center; gap:4px; flex:0 0 auto; } .watch-choice { border:1px solid #d9ddeb; border-radius:7px; padding:5px 7px; color:#667085; background:#fff; font-size:calc(10px * var(--font-scale)); font-weight:750; white-space:nowrap; } .watch-choice.active { color:#4c40d2; border-color:#bdb6ff; background:#f0efff; }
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
      const pointRows = (section.key_points || []).map((point, pointIndex) => `<button class="point" data-point="${index}:${pointIndex}" data-seek="${toSeconds(point.time)}"><span class="time">${escapeHtml(point.time)}</span><span>${escapeHtml(summaryText(point, "text"))}</span></button>`).join("");
      return `<div><button class="section" data-section="${index}" data-seek="${toSeconds(section.time)}"><span class="time">${escapeHtml(section.time)}</span><span class="section-title">${escapeHtml(summaryText(section, "title"))}</span></button><div class="points" data-points="${index}">${pointRows}</div></div>`;
    }).join("");
    const tags = (summary.tags || []).slice(0, 4).map((tag) => `<span class="tag">#${escapeHtml(tag)}</span>`).join("");
    state.app.innerHTML = shell(`<div class="head"><div class="eyebrow"><span>YouTube Summary · synced</span>${headerTools("Reload from local files")}</div><h1>${escapeHtml(summaryText(summary, "title"))}</h1></div><div class="body">${watchControls()}<div class="now"><div class="now-label" data-sync-label>Watching <span data-current-time>0:00</span></div><div class="now-title" data-now-title></div><div class="now-summary" data-now-summary></div></div><div class="timeline-scroll"><div class="timeline">${sectionRows || '<p class="status">This summary has no timestamped sections yet.</p>'}</div></div></div><div class="foot"><span>${tags}</span><span>${escapeHtml(summary.duration || "")}</span></div>`);
    updateSync(true);
  }

  function videoElement() {
    return document.querySelector("video.html5-main-video") || document.querySelector("video");
  }

  function isAdPlaying() {
    const player = document.querySelector("#movie_player");
    if (!player) return false;
    if (player.classList.contains("ad-showing") || player.classList.contains("ad-interrupting")) return true;
    return [...player.querySelectorAll(".ytp-ad-player-overlay, .ytp-ad-text, .ytp-ad-skip-button-slot")].some((node) => {
      const style = window.getComputedStyle(node);
      return style.display !== "none" && style.visibility !== "hidden" && node.getClientRects().length > 0;
    });
  }

  function resetPlaybackBaseline() {
    state.tracking.lastMediaTime = null;
    state.tracking.lastSampleAt = null;
    state.tracking.lastPosition = 0;
    state.tracking.duration = 0;
    state.tracking.lastSeekAt = Date.now();
  }

  function syncAdState() {
    const adPlaying = isAdPlaying();
    if (adPlaying === state.adActive) return adPlaying;
    if (adPlaying) {
      state.adActive = true;
      state.tracking.pendingCompletion = false;
      flushProgress();
      resetPlaybackBaseline();
      const label = state.app?.querySelector("[data-sync-label]");
      if (label) label.textContent = "Ad playing · sync paused";
    } else {
      state.adActive = false;
      resetPlaybackBaseline();
    }
    return adPlaying;
  }

  function showContentTime(seconds) {
    const label = state.app?.querySelector("[data-sync-label]");
    if (label) label.innerHTML = `Watching <span data-current-time>${displayTime(seconds)}</span>`;
  }

  function updateSync(force = false) {
    if (!state.summary || !state.app) return;
    if (syncAdState()) return;
    const video = videoElement();
    const seconds = video?.currentTime || 0;
    const sections = state.summary.sections || [];
    let sectionIndex = -1;
    sections.forEach((section, index) => { if (toSeconds(section.time) <= seconds) sectionIndex = index; });
    const points = sectionIndex >= 0 ? (sections[sectionIndex].key_points || []) : [];
    let pointIndex = -1;
    points.forEach((point, index) => { if (toSeconds(point.time) <= seconds) pointIndex = index; });
    if (!force && sectionIndex === state.activeSection && pointIndex === state.activePoint) {
      showContentTime(seconds);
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
    if (title) title.textContent = active ? summaryText(active, "title") : "Introduction";
    if (summary) summary.textContent = active ? summaryText(active, "summary") : "Press play to follow the summary along the video.";
    showContentTime(seconds);
  }

  function resetTracking(videoId) {
    state.tracking.videoId = videoId;
    state.tracking.pendingPlayed = 0;
    state.tracking.sessionPlayed = 0;
    state.tracking.lastMediaTime = null;
    state.tracking.lastSampleAt = null;
    state.tracking.lastPosition = 0;
    state.tracking.duration = 0;
    state.tracking.lastSeekAt = 0;
    state.tracking.completionSent = state.progress?.status === "completed";
    state.tracking.pendingCompletion = false;
    state.tracking.flushing = false;
  }

  function samplePlayback() {
    if (!state.summary || !state.videoId || state.tracking.videoId !== state.videoId) return;
    if (syncAdState()) return;
    const video = videoElement();
    if (!video || !Number.isFinite(video.currentTime)) return;

    const now = performance.now();
    const current = Math.max(0, video.currentTime);
    const duration = Number.isFinite(video.duration) ? Math.max(0, video.duration) : 0;
    const previousMedia = state.tracking.lastMediaTime;
    const previousSample = state.tracking.lastSampleAt;
    state.tracking.lastPosition = current;
    state.tracking.duration = duration;

    if (previousMedia !== null && previousSample !== null && !video.paused && !video.seeking) {
      const mediaDelta = current - previousMedia;
      const wallDelta = Math.max(0, (now - previousSample) / 1000);
      const playbackRate = Math.max(0.25, Number(video.playbackRate) || 1);
      const largestNaturalDelta = Math.max(3, wallDelta * playbackRate * 1.8 + 0.5);
      if (mediaDelta > 0 && mediaDelta <= largestNaturalDelta) {
        state.tracking.pendingPlayed += mediaDelta;
        state.tracking.sessionPlayed += mediaDelta;
      }
    }

    state.tracking.lastMediaTime = current;
    state.tracking.lastSampleAt = now;
    const finishWindow = duration ? Math.min(120, duration * 0.05) : 0;
    const naturallyNearEnd = finishWindow > 0 && state.tracking.sessionPlayed > 0 && !video.paused && !video.seeking && current >= duration - finishWindow && Date.now() - state.tracking.lastSeekAt >= 30000;
    if (naturallyNearEnd && !state.tracking.completionSent) {
      state.tracking.completionSent = true;
      flushProgress({ completed: true });
    } else if (state.tracking.pendingPlayed >= 15) {
      flushProgress();
    }
  }

  async function flushProgress({ completed = false } = {}) {
    const tracking = state.tracking;
    const videoId = tracking.videoId;
    if (completed) tracking.pendingCompletion = true;
    if (!videoId || tracking.flushing) return null;
    const playedSeconds = Math.round(tracking.pendingPlayed * 10) / 10;
    const shouldComplete = tracking.pendingCompletion;
    if (playedSeconds <= 0 && !shouldComplete) return null;

    tracking.flushing = true;
    tracking.pendingCompletion = false;
    tracking.pendingPlayed = Math.max(0, tracking.pendingPlayed - playedSeconds);
    let synced = false;
    try {
      const response = await chrome.runtime.sendMessage({
        type: "youtube-summary:watch-update",
        videoId,
        update: {
          action: "progress",
          played_seconds: playedSeconds,
          position_seconds: tracking.lastPosition,
          duration_seconds: tracking.duration,
          completed: shouldComplete
        }
      });
      if (response?.status === "ready") {
        synced = true;
        if (state.videoId === videoId) {
          state.progress = response.progress;
          updateWatchControls();
        }
        return response.progress;
      }
      if (tracking.videoId === videoId) tracking.pendingPlayed += playedSeconds;
      if (tracking.videoId === videoId && shouldComplete) tracking.pendingCompletion = true;
      updateWatchControls("Progress will sync when the local Bridge is available");
      return null;
    } catch {
      if (tracking.videoId === videoId) tracking.pendingPlayed += playedSeconds;
      if (tracking.videoId === videoId && shouldComplete) tracking.pendingCompletion = true;
      updateWatchControls("Progress will sync when the local Bridge is available");
      return null;
    } finally {
      if (tracking.videoId === videoId) {
        tracking.flushing = false;
        if (synced && (tracking.pendingCompletion || tracking.pendingPlayed >= 15)) setTimeout(() => flushProgress(), 0);
      }
    }
  }

  async function changeWatchStatus(action, status) {
    const videoId = state.videoId;
    if (!videoId) return;
    await flushProgress();
    try {
      const response = await chrome.runtime.sendMessage({
        type: "youtube-summary:watch-update",
        videoId,
        update: { action, ...(status ? { status } : {}) }
      });
      if (response?.status !== "ready" || state.videoId !== videoId) {
        updateWatchControls("Could not save watch status");
        return;
      }
      state.progress = response.progress;
      if (action === "set_status" && status === "not_started") resetTracking(videoId);
      else {
        state.tracking.completionSent = state.progress.status === "completed";
        if (action === "mark_incomplete") state.tracking.lastSeekAt = Date.now();
      }
      updateWatchControls();
    } catch {
      updateWatchControls("Could not save watch status");
    }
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
    if (target.dataset.action === "watch-status") {
      const selectedStatus = target.dataset.watchStatus;
      if (selectedStatus === "not_started" && state.progress && (state.progress.watched_seconds > 0 || state.progress.last_position_seconds > 0)) {
        if (!window.confirm("Mark this video as not started and reset its saved progress?")) return;
      }
      changeWatchStatus("set_status", selectedStatus);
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
    if (state.tracking.videoId && state.tracking.videoId !== videoId) flushProgress();
    state.videoId = videoId;
    state.summary = null;
    state.progress = null;
    state.adActive = false;
    state.activeSection = -1;
    state.activePoint = -1;
    renderLoading();
    try {
      const response = await chrome.runtime.sendMessage({ type: "youtube-summary:load", videoId });
      if (state.videoId !== videoId) return;
      if (response?.status === "ready") {
        state.summary = response.summary;
        state.progress = response.progress || emptyProgress(videoId);
        resetTracking(videoId);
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
  document.addEventListener("seeking", (event) => {
    if (event.target !== videoElement()) return;
    if (syncAdState()) return;
    state.tracking.lastSeekAt = Date.now();
    state.tracking.lastMediaTime = null;
    state.tracking.lastSampleAt = null;
  }, true);
  document.addEventListener("seeked", (event) => {
    if (event.target !== videoElement()) return;
    if (syncAdState()) return;
    state.tracking.lastMediaTime = event.target.currentTime;
    state.tracking.lastSampleAt = performance.now();
    state.tracking.lastPosition = event.target.currentTime;
  }, true);
  document.addEventListener("pause", (event) => {
    if (event.target === videoElement() && !syncAdState()) flushProgress();
  }, true);
  document.addEventListener("ended", (event) => {
    if (event.target !== videoElement()) return;
    if (syncAdState()) return;
    samplePlayback();
    const completedNaturally = Date.now() - state.tracking.lastSeekAt >= 30000;
    if (completedNaturally) state.tracking.completionSent = true;
    flushProgress({ completed: completedNaturally });
  }, true);
  window.addEventListener("pagehide", () => flushProgress());
  chrome.storage.local.get(FONT_SCALE_KEY).then(({ [FONT_SCALE_KEY]: savedScale }) => {
    if (typeof savedScale === "number" && savedScale >= 0.9 && savedScale <= 1.5) {
      state.fontScale = savedScale;
      applyFontScale();
    }
  }).catch(() => {});
  setInterval(handleNavigation, 1000);
  setInterval(() => {
    updateSync();
    samplePlayback();
  }, 1000);
  setTimeout(handleNavigation, 700);
})();
