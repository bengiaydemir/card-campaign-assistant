// The whole frontend. Rules that keep it safe against XSS, together with the CSP:
// - data from the API is only ever written with textContent, never as HTML;
// - no innerHTML, outerHTML, insertAdjacentHTML, document.write, eval or new Function;
// - the access token lives only in memory (a variable), never in storage or cookies.

const state = {
  apiOrigin: null,
};

const $ = (id) => document.getElementById(id);

/** Show a message to the user (as text, never as HTML). */
function setStatus(message, isError = false) {
  const status = $("status");
  status.textContent = message;
  status.classList.toggle("error", isError);
}

/** An element with text content: the only way this script builds the page. */
function el(tag, text = "", className = "") {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

/** Call the API; returns the parsed JSON body, or throws an Error with a user-facing message. */
async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(`${state.apiOrigin}/api/v1${path}`, {
    method: options.method || "GET",
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    // No cookies or other credentials: the API is authenticated by the bearer token only.
    credentials: "omit",
  });
  if (response.status === 204) return null;
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new Error(errorMessage(response.status, body));
  return body;
}

function errorMessage(status, body) {
  const detail = body && body.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0 && detail[0].msg) return detail[0].msg;
  return `request failed (${status})`;
}

async function loadCatalog() {
  const cards = await api("/cards");
  const list = $("catalog-cards");
  list.replaceChildren(...cards.map((card) => el("li", `${card.bank} ${card.name}`)));
}

async function start() {
  try {
    const config = await (await fetch("/config.json")).json();
    state.apiOrigin = config.apiOrigin;
    await loadCatalog();
    setStatus("");
  } catch (error) {
    setStatus(`Sunucuya ulaşılamadı: ${error.message}`, true);
  }
}

start();
