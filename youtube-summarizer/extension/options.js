const DEFAULT_BRIDGE_URL = "http://127.0.0.1:8765";
const input = document.querySelector("#bridge-url");
const status = document.querySelector("#status");

chrome.storage.local.get("bridgeUrl").then(({ bridgeUrl }) => {
  input.value = bridgeUrl || DEFAULT_BRIDGE_URL;
});

document.querySelector("#save").addEventListener("click", async () => {
  let value = input.value.trim().replace(/\/$/, "");
  try {
    const url = new URL(value);
    if (url.protocol !== "http:" || !["127.0.0.1", "localhost"].includes(url.hostname)) throw new Error();
  } catch {
    status.textContent = "Use a localhost URL, e.g. http://127.0.0.1:8765";
    status.style.color = "#b42318";
    return;
  }
  await chrome.storage.local.set({ bridgeUrl: value });
  status.textContent = "Saved";
  status.style.color = "#16803c";
  setTimeout(() => { status.textContent = ""; }, 1800);
});
