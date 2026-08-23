const DEFAULT_BRIDGE_URL = "http://127.0.0.1:8765";

async function bridgeUrl() {
  const { bridgeUrl: savedUrl } = await chrome.storage.local.get("bridgeUrl");
  return (savedUrl || DEFAULT_BRIDGE_URL).replace(/\/$/, "");
}

async function fetchSummary(videoId) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 4000);
  try {
    const response = await fetch(`${await bridgeUrl()}/api/v1/summaries/${encodeURIComponent(videoId)}`, {
      signal: controller.signal,
      cache: "no-store"
    });
    const body = await response.json().catch(() => ({}));
    if (response.status === 404) return { status: "not_found" };
    if (!response.ok || !body.ok) return { status: "error", message: body.error || `Bridge returned ${response.status}` };
    const watchResponse = await fetch(`${await bridgeUrl()}/api/v1/watch-progress/${encodeURIComponent(videoId)}`, {
      signal: controller.signal,
      cache: "no-store"
    });
    const watchBody = await watchResponse.json().catch(() => ({}));
    return {
      status: "ready",
      summary: body.summary,
      progress: watchResponse.ok && watchBody.ok ? watchBody.progress : null
    };
  } catch (error) {
    return { status: "offline", message: error.name === "AbortError" ? "Bridge request timed out" : error.message };
  } finally {
    clearTimeout(timeout);
  }
}

async function updateWatchProgress(videoId, update) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 4000);
  try {
    const response = await fetch(`${await bridgeUrl()}/api/v1/watch-progress/${encodeURIComponent(videoId)}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-YouTube-Summary-Sync": "1"
      },
      body: JSON.stringify(update),
      signal: controller.signal,
      cache: "no-store"
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok || !body.ok) return { status: "error", message: body.error || `Bridge returned ${response.status}` };
    return { status: "ready", progress: body.progress };
  } catch (error) {
    return { status: "offline", message: error.name === "AbortError" ? "Bridge request timed out" : error.message };
  } finally {
    clearTimeout(timeout);
  }
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === "youtube-summary:load" && /^[A-Za-z0-9_-]{11}$/.test(message.videoId || "")) {
    fetchSummary(message.videoId).then(sendResponse);
    return true;
  }
  if (message?.type === "youtube-summary:bridge-url") {
    bridgeUrl().then((url) => sendResponse({ url }));
    return true;
  }
  if (
    message?.type === "youtube-summary:watch-update" &&
    /^[A-Za-z0-9_-]{11}$/.test(message.videoId || "") &&
    message.update && typeof message.update === "object"
  ) {
    updateWatchProgress(message.videoId, message.update).then(sendResponse);
    return true;
  }
  return false;
});
