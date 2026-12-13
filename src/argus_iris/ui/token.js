// The broker token, for every view that changes something (warm, evict, forget, and later the Manage tab).
//
// The token is the broker's ARGUS_GPU_BROKER_TOKEN, entered once per browser tab and kept in that tab's
// sessionStorage only. Whether the broker has one at all comes from /health (`caller_token`): without it every write
// route answers 403, so views hide their actions instead of offering buttons that cannot work.

const KEY = "iris-broker-token";
const listeners = new Set();
let brokerHasToken = null; // null until /health says

const read = () => { try { return sessionStorage.getItem(KEY); } catch { return null; } };
const write = (v) => { try { v ? sessionStorage.setItem(KEY, v) : sessionStorage.removeItem(KEY); } catch { /* storage blocked */ } };
const notify = () => { for (const fn of listeners) fn({ token: Boolean(read()), broker: brokerHasToken }); };

/** The token this tab holds, or null. */
export const getToken = () => read() || null;

/** Forget this tab's token. */
export function clearToken() { write(null); notify(); }

/** Whether the broker has a caller token: true, false, or null while unknown. */
export const brokerAcceptsWrites = () => brokerHasToken;

/** Record what /health said (`caller_token`); an older broker that does not say counts as true. */
export function setBrokerToken(has) { brokerHasToken = has ?? true; notify(); }

/** Call `fn({token, broker})` now and whenever either changes. Returns an unsubscribe function. */
export function onTokenChange(fn) { listeners.add(fn); fn({ token: Boolean(read()), broker: brokerHasToken }); return () => listeners.delete(fn); }

// ---------- the dialog (index.html #token-dialog) ----------
const dlg = document.getElementById("token-dialog");
const input = document.getElementById("token-input");
let pending = null;

/** Open the token dialog. Resolves to the saved token, or null if it was cancelled or cleared. */
export function askToken() {
  input.value = read() ?? "";
  dlg.returnValue = "";
  dlg.showModal();
  return new Promise((resolve) => (pending = resolve));
}

document.getElementById("token-clear").addEventListener("click", () => { input.value = ""; clearToken(); dlg.close(""); });
document.getElementById("token-form").addEventListener("submit", (e) => {
  if (e.submitter?.value !== "save") return;
  const v = input.value.trim();
  if (v) write(v);
});
dlg.addEventListener("close", () => {
  const v = dlg.returnValue === "save" ? read() : null;
  dlg.returnValue = "";
  pending?.(v);
  pending = null;
  notify();
});

/**
 * fetch() with the bearer token. Asks for the token first when this tab has none, and forgets it on a 401 (wrong
 * token). Resolves to the Response, or null when the person cancelled the dialog.
 */
export async function authedFetch(url, init = {}) {
  const token = read() || (await askToken());
  if (!token) return null;
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(url, { ...init, headers });
  if (res.status === 401) clearToken();
  return res;
}
