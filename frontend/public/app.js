// The whole frontend. Rules that keep it safe against XSS, together with the CSP:
// - data from the API is only ever written with textContent, never as HTML;
// - no innerHTML, outerHTML, insertAdjacentHTML, document.write, eval or new Function;
// - the access token lives only in memory (a variable), never in storage or cookies.
//   A reload signs the user out; that is the price of keeping it out of reach of
//   anything that reads storage.

const state = {
  apiOrigin: null,
  token: null, // the bearer token; null when signed out
  username: null,
  catalog: [], // every card the API knows, for the "add card" list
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

const cardLabel = (card) => `${card.bank} ${card.name}`;

/** An error the user should see; `signedOut` marks an expired or rejected token. */
class ApiError extends Error {
  constructor(message, signedOut = false) {
    super(message);
    this.signedOut = signedOut;
  }
}

/**
 * Call the API; returns the parsed JSON body (null for 204), or throws an ApiError.
 * With `auth: true` the bearer token is sent, and a 401 signs the user out.
 */
async function api(path, options = {}) {
  const headers = {};
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.auth) {
    if (!state.token) throw new ApiError("Lütfen giriş yapın.", true);
    headers.Authorization = `Bearer ${state.token}`;
  }
  const response = await fetch(`${state.apiOrigin}/api/v1${path}`, {
    method: options.method || "GET",
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    // No cookies or other credentials: the API is authenticated by the bearer token only.
    credentials: "omit",
  });
  if (response.status === 204) return null;
  const body = await response.json().catch(() => null);
  if (response.status === 401 && options.auth) {
    signOut();
    throw new ApiError("Oturumunuzun süresi doldu, lütfen tekrar giriş yapın.", true);
  }
  if (!response.ok) throw new ApiError(errorMessage(response, body));
  return body;
}

function errorMessage(response, body) {
  if (response.status === 429) {
    const wait = response.headers.get("Retry-After");
    return wait ? `Çok fazla deneme. ${wait} saniye sonra tekrar deneyin.` : "Çok fazla deneme.";
  }
  const detail = body && body.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0 && detail[0].msg) return detail[0].msg;
  return `request failed (${response.status})`;
}

/** Run an action for a form or button, showing its error, if any, as the status. */
async function guarded(action) {
  try {
    await action();
  } catch (error) {
    setStatus(error.message, true);
  }
}

// ---------------------------------------------------------------- account

function showSignedIn(signedIn) {
  $("auth").hidden = signedIn;
  $("wallet").hidden = !signedIn;
  $("signed-in-as").textContent = signedIn ? state.username : "";
}

async function signIn(username, password) {
  const body = await api("/auth/login", { method: "POST", body: { username, password } });
  state.token = body.access_token;
  // The API stores names in lower case; ask it rather than guessing.
  state.username = (await api("/auth/me", { auth: true })).username;
  // Fill the wallet first, so it never shows up half-built.
  await loadWallet();
  showSignedIn(true);
}

function signOut() {
  // The token is not revoked on the server (it expires on its own); forgetting it here
  // is what signing out can do for a stateless JWT.
  state.token = null;
  state.username = null;
  $("wallet-cards").replaceChildren();
  showSignedIn(false);
}

function formValues(form) {
  const data = new FormData(form);
  return { username: String(data.get("username")), password: String(data.get("password")) };
}

async function onLogin(event) {
  event.preventDefault();
  const form = event.currentTarget;
  await guarded(async () => {
    const { username, password } = formValues(form);
    await signIn(username, password);
    form.reset();
    setStatus("");
  });
}

async function onRegister(event) {
  event.preventDefault();
  const form = event.currentTarget;
  await guarded(async () => {
    const { username, password } = formValues(form);
    await api("/auth/register", { method: "POST", body: { username, password } });
    await signIn(username, password);
    form.reset();
    setStatus("Hesabınız oluşturuldu.");
  });
}

// ---------------------------------------------------------------- wallet

async function loadWallet() {
  const mine = await api("/me/cards", { auth: true });
  const held = new Set(mine.map((card) => card.id));

  $("wallet-cards").replaceChildren(
    ...mine.map((card) => {
      const item = el("li", cardLabel(card));
      const remove = el("button", "Çıkar");
      remove.type = "button";
      remove.addEventListener("click", () => guarded(() => removeCard(card.id)));
      item.append(" ", remove);
      return item;
    }),
  );
  $("wallet-empty").hidden = mine.length > 0;

  // Only cards not yet in the wallet can be added.
  const options = state.catalog
    .filter((card) => !held.has(card.id))
    .map((card) => {
      const option = el("option", cardLabel(card));
      option.value = String(card.id);
      return option;
    });
  $("add-card-select").replaceChildren(...options);
  $("add-card-form").hidden = options.length === 0;
}

async function addCard(event) {
  event.preventDefault();
  await guarded(async () => {
    const cardId = Number($("add-card-select").value);
    if (!Number.isInteger(cardId) || cardId <= 0) return;
    await api(`/me/cards/${cardId}`, { method: "PUT", auth: true });
    await loadWallet();
    setStatus("");
  });
}

async function removeCard(cardId) {
  await api(`/me/cards/${cardId}`, { method: "DELETE", auth: true });
  await loadWallet();
  setStatus("");
}

// ---------------------------------------------------------------- catalog

async function loadCatalog() {
  state.catalog = await api("/cards");
  $("catalog-cards").replaceChildren(...state.catalog.map((card) => el("li", cardLabel(card))));
}

async function start() {
  $("login-form").addEventListener("submit", onLogin);
  $("register-form").addEventListener("submit", onRegister);
  $("sign-out").addEventListener("click", () => {
    signOut();
    setStatus("Çıkış yapıldı.");
  });
  $("add-card-form").addEventListener("submit", addCard);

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
