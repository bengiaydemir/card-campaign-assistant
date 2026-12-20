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
  categories: [],
  merchants: [],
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
  let response;
  try {
    response = await fetch(`${state.apiOrigin}/api/v1${path}`, {
      method: options.method || "GET",
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      // No cookies or other credentials: the API is authenticated by the bearer token only.
      credentials: "omit",
    });
  } catch {
    // The browser's own message ("Failed to fetch") says nothing useful to the user.
    throw new ApiError("Sunucuya ulaşılamadı. Bağlantınızı kontrol edip tekrar deneyin.");
  }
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
  $("ask").hidden = !signedIn;
  if (!signedIn) $("results").hidden = true;
  $("signed-in-as").textContent = signedIn ? state.username : "";
}

async function signIn(username, password) {
  const body = await api("/auth/login", { method: "POST", body: { username, password } });
  state.token = body.access_token;
  try {
    // The API stores names in lower case; ask it rather than guessing.
    state.username = (await api("/auth/me", { auth: true })).username;
    // Fill the wallet first, so it never shows up half-built.
    await loadWallet();
  } catch (error) {
    // Never half signed in: a token kept while the page shows the login form.
    signOut();
    throw error;
  }
  showSignedIn(true);
}

function signOut() {
  // The token is not revoked on the server (it expires on its own); forgetting it here
  // is what signing out can do for a stateless JWT.
  state.token = null;
  state.username = null;
  $("wallet-cards").replaceChildren();
  $("result-groups").replaceChildren();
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

// ---------------------------------------------------------------- recommendations

const PAYOUT = { points: "puan", cashback: "nakit iade", discount: "indirim" };
const CHANNEL = { online: "Online", in_store: "Mağazada" };

/**
 * "1234.50" -> "1.234,50". Money arrives as a decimal string and is only ever formatted
 * as text, never turned into a float.
 */
function formatMoney(value) {
  const [whole, fraction = "00"] = String(value).split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${grouped},${fraction.padEnd(2, "0")}`;
}

/** "2026-12-31" -> "31.12.2026", without a Date (no time zone can shift the day). */
function formatDate(isoDate) {
  const [year, month, day] = isoDate.split("-");
  return `${day}.${month}.${year}`;
}

/** A link only for an https: URL; anything else (javascript:, data:...) becomes plain text. */
function sourceLink(url) {
  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return null;
  }
  if (parsed.protocol !== "https:") return null;
  const link = el("a", "Kampanya koşulları");
  link.href = parsed.href;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

function benefit(offer) {
  const parts = [];
  if (offer.reward !== null) parts.push(`${formatMoney(offer.reward)} TL ${PAYOUT[offer.payout] || ""}`.trim());
  if (offer.installments !== null) parts.push(`peşin fiyatına ${offer.installments} taksit`);
  return parts.join(" + ");
}

function offerItem(offer, isBest) {
  const item = el("li", "", isBest ? "offer best" : "offer");
  const card = state.catalog.find((c) => c.id === offer.card_id);
  item.append(
    el("strong", benefit(offer), "benefit"),
    el("div", `${card ? cardLabel(card) : offer.bank} · ${offer.title}`),
  );
  if ("shortfall" in offer) {
    item.append(el("div", `${formatMoney(offer.shortfall)} TL daha harcarsanız geçerli olur.`, "note"));
  }
  if (offer.paid_in_points) {
    item.append(el("div", "Puan nakit değildir: çekilemez, yalnızca anlaşmalı yerlerde harcanır ve süresi dolar.", "warn"));
  }
  if (offer.requires_enrollment) {
    item.append(el("div", "Alışverişten önce kampanyaya katılmanız gerekir (SMS ya da banka uygulaması).", "warn"));
  }
  const footer = el("div", `Son gün: ${formatDate(offer.ends_at)}`, "note");
  const link = sourceLink(offer.source_url);
  if (link) footer.append(" · ", link);
  item.append(footer);
  return item;
}

function resultGroup(result, title) {
  const group = el("div", "", "group");
  if (title) group.append(el("h3", title));
  if (result.offers.length === 0) {
    group.append(el("p", "Cüzdanınızdaki kartlarla bu alışverişe uyan bir kampanya yok."));
  } else {
    const list = el("ol", "", "offers");
    list.append(...result.offers.map((offer, i) => offerItem(offer, i === 0)));
    group.append(list);
  }
  if (result.near_misses.length > 0) {
    group.append(el("h4", "Biraz daha harcarsanız"));
    const list = el("ul", "", "offers");
    list.append(...result.near_misses.map((offer) => offerItem(offer, false)));
    group.append(list);
  }
  return group;
}

function showResults(understoodText, groups) {
  $("understood").textContent = understoodText;
  $("understood").hidden = !understoodText;
  $("result-groups").replaceChildren(...groups);
  $("results").hidden = false;
}

/** Before a new question: an old answer must never sit under a new error. */
function startQuestion() {
  $("results").hidden = true;
  if ($("wallet-cards").children.length === 0) {
    throw new ApiError("Önce cüzdanınıza en az bir kart ekleyin.");
  }
}


async function onPurchase(event) {
  event.preventDefault();
  const form = event.currentTarget;
  await guarded(async () => {
    startQuestion();
    const data = new FormData(form);
    const amount = String(data.get("amount")).trim();
    // The API checks again; this only catches a typo before the round trip.
    if (!/^\d{1,8}(\.\d{1,2})?$/.test(amount) || Number(amount) <= 0) {
      throw new ApiError("Tutarı en fazla iki ondalıkla girin, ör. 1200 ya da 349.90.");
    }
    const [kind, id] = String(data.get("target")).split(":");
    const body = { amount, channel: String(data.get("channel")) };
    body[kind === "merchant" ? "merchant_id" : "category_id"] = Number(id);
    const result = await api("/recommendations", { method: "POST", auth: true, body });
    showResults("", [resultGroup(result, "")]);
    setStatus("");
  });
}

async function onText(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("button");
  await guarded(async () => {
    startQuestion();
    const text = String(new FormData(form).get("text")).trim();
    button.disabled = true; // a local model can take a while; one request at a time
    setStatus("Cümleniz okunuyor…");
    try {
      const answer = await api("/recommendations/text", { method: "POST", auth: true, body: { text } });
      const u = answer.understood;
      const parts = [`${formatMoney(u.amount)} TL`, u.merchant || u.category];
      parts.push(u.channel ? CHANNEL[u.channel] : "kanal belirtilmedi, ikisi de karşılaştırıldı");
      const several = answer.results.length > 1;
      showResults(
        `Anlaşılan: ${parts.join(" · ")}`,
        answer.results.map((r) => resultGroup(r, several ? CHANNEL[r.channel] : "")),
      );
      setStatus("");
    } finally {
      button.disabled = false;
    }
  });
}

// ---------------------------------------------------------------- catalog

function option(value, text) {
  const node = el("option", text);
  node.value = value;
  return node;
}

async function loadCatalog() {
  [state.catalog, state.categories, state.merchants] = await Promise.all([
    api("/cards"),
    api("/categories"),
    api("/merchants"),
  ]);
  $("catalog-cards").replaceChildren(...state.catalog.map((card) => el("li", cardLabel(card))));
  $("target-categories").replaceChildren(
    ...state.categories.map((c) => option(`category:${c.id}`, c.name)),
  );
  const categoryName = new Map(state.categories.map((c) => [c.id, c.name]));
  $("target-merchants").replaceChildren(
    ...state.merchants.map((m) =>
      option(`merchant:${m.id}`, `${m.name} (${categoryName.get(m.category_id) || "?"})`),
    ),
  );
}

async function start() {
  $("login-form").addEventListener("submit", onLogin);
  $("register-form").addEventListener("submit", onRegister);
  $("sign-out").addEventListener("click", () => {
    signOut();
    setStatus("Çıkış yapıldı.");
  });
  $("add-card-form").addEventListener("submit", addCard);
  $("purchase-form").addEventListener("submit", onPurchase);
  $("text-form").addEventListener("submit", onText);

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
