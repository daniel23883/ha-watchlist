// Panel des Sofaschafs für Home Assistant. Kein Build-Schritt nötig.

const LISTS = [
  { key: "watching", label: "Schaue ich gerade" },
  { key: "watchlist", label: "Merkliste" },
  { key: "watched", label: "Gesehen" },
];
const LIST_LABEL = Object.fromEntries(LISTS.map((l) => [l.key, l.label]));
const TYPES = [
  { key: "all", label: "Alle" },
  { key: "tv", label: "Serien" },
  { key: "movie", label: "Filme" },
];
const TYPE_LABEL = { tv: "Serie", movie: "Film" };
const HINTS = {
  new_season: "Neue Staffel",
  new_episodes: "Neue Folgen",
  up_to_date: "Auf dem neuesten Stand",
};
const MONTHS = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];
const listsFor = (type) => LISTS.filter((l) => type === "tv" || l.key !== "watching");

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
const ep = (season, episode) => `S${season} F${episode}`;
const progressText = (t) => (t.season ? ep(t.season, t.episode) : "Noch nicht begonnen");
const stars = (rating) => "★".repeat(rating) + "☆".repeat(5 - rating);
const num = (n, digits = 0) => n.toLocaleString("de-DE", { maximumFractionDigits: digits });
// Datum JJJJ-MM-TT ohne Umweg über die Zeitzone
const formatDate = (day) => (day ? day.split("-").reverse().map(Number).join(".") : "");
const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

const STYLE = `
  :host {
    display: block; min-height: 100vh;
    background: var(--primary-background-color); color: var(--primary-text-color);
    font-family: var(--ha-font-family-body, Roboto, sans-serif);
    --radius: var(--ha-card-border-radius, 12px);
  }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  button, select, input, textarea { font: inherit; }
  button {
    cursor: pointer; border: none; border-radius: 8px; padding: 8px 14px;
    background: var(--primary-color); color: var(--text-primary-color, #fff);
  }
  button.flat { background: transparent; color: var(--primary-color); }
  button.danger { background: transparent; color: var(--error-color, #db4437); }
  button:disabled { opacity: .45; cursor: default; }
  :focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  ha-icon { --mdc-icon-size: 22px; }
  .toolbar {
    display: flex; align-items: center; gap: 8px; position: sticky; top: 0; z-index: 2;
    min-height: var(--header-height, 56px); padding: 4px 12px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, var(--text-primary-color, #fff));
  }
  .toolbar button { color: inherit; background: transparent; }
  .toolbar :focus-visible { outline-color: currentColor; }
  .toolbar .title { flex: 1; min-width: 0; font-size: 20px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .toolbar .icon { padding: 8px; display: inline-flex; align-items: center; }
  .seg { display: flex; border: 1px solid currentColor; border-radius: 8px; overflow: hidden; }
  .seg button { border-radius: 0; padding: 6px 12px; }
  .seg button.active { background: rgba(127, 127, 127, .3); }
  main { max-width: 1200px; margin: 0 auto; padding: 16px; }
  .card {
    background: var(--card-background-color, #fff); border-radius: var(--radius); padding: 16px;
    box-shadow: var(--ha-card-box-shadow, 0 1px 3px rgba(0, 0, 0, .15));
  }
  .label { font-size: 13px; color: var(--secondary-text-color); }
  .big { font-size: 28px; font-weight: 500; }
  .sub { color: var(--secondary-text-color); font-size: 14px; }
  .ttl { font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .open { background: none; color: inherit; padding: 0; text-align: left; display: block; width: 100%; border-radius: 8px; }
  .current { display: flex; gap: 16px; align-items: center; margin-bottom: 16px; }
  .current .poster { width: 92px; flex: none; }
  .current .info { flex: 1; min-width: 0; }
  .current .ttl { font-size: 20px; margin: 2px 0; }
  .current .big { font-size: 22px; margin: 4px 0 8px; }
  .poster {
    aspect-ratio: 2 / 3; border-radius: 8px; overflow: hidden; position: relative;
    background: var(--secondary-background-color); box-shadow: 0 2px 6px rgba(0, 0, 0, .2);
  }
  .poster img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .ph { height: 100%; display: flex; align-items: center; justify-content: center; text-align: center; padding: 8px; font-size: 13px; overflow-wrap: anywhere; color: var(--secondary-text-color); }
  .tag { position: absolute; left: 6px; bottom: 6px; background: rgba(0, 0, 0, .72); color: #fff; font-size: 11px; padding: 2px 6px; border-radius: 4px; }
  .tag.new { top: 6px; bottom: auto; background: var(--accent-color, #ff9800); color: #000; font-weight: 500; }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; align-items: center; }
  .chip { background: transparent; color: var(--primary-text-color); border: 1px solid var(--divider-color); border-radius: 16px; padding: 5px 14px; font-size: 14px; }
  .chip.active { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
  .tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--divider-color); margin-bottom: 16px; overflow-x: auto; scrollbar-width: none; }
  .tab { background: none; color: var(--secondary-text-color); border-radius: 0; border-bottom: 2px solid transparent; padding: 10px 12px; white-space: nowrap; }
  .tab.active { color: var(--primary-color); border-bottom-color: var(--primary-color); }
  .tab:focus-visible { outline-offset: -2px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 16px; }
  .tile { min-width: 0; }
  .tile .ttl { font-size: 14px; margin-top: 6px; }
  .tile .sub { font-size: 12px; }
  .tile .next { width: 100%; margin-top: 6px; padding: 6px 4px; font-size: 13px; }
  .stars { color: #f5b301; font-size: 14px; }
  .empty { text-align: center; padding: 48px 16px; color: var(--secondary-text-color); }
  .empty button { margin-top: 16px; }
  .overlay { position: fixed; inset: 0; background: rgba(0, 0, 0, .5); z-index: 10; display: flex; align-items: center; justify-content: center; padding: 16px; }
  .dialog {
    background: var(--card-background-color, #fff); border-radius: var(--radius); position: relative;
    width: 100%; max-width: 680px; max-height: 90vh; overflow: auto; padding: 20px;
  }
  .dialog h2 { margin: 0 40px 12px 0; font-size: 20px; font-weight: 500; }
  .close { position: absolute; top: 12px; right: 12px; padding: 6px; background: none; color: var(--secondary-text-color); display: inline-flex; }
  .detail { display: grid; grid-template-columns: 160px minmax(0, 1fr); gap: 20px; }
  .detail > .poster { align-self: start; }
  .overview { font-size: 14px; line-height: 1.45; margin: 8px 0 16px; }
  .field { margin-bottom: 16px; }
  .field > label, .field > .lbl { display: block; font-size: 13px; color: var(--secondary-text-color); margin-bottom: 4px; }
  select, input, textarea {
    width: 100%; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--divider-color, #ccc);
    background: var(--secondary-background-color); color: var(--primary-text-color);
  }
  textarea { min-height: 80px; resize: vertical; }
  .row { display: flex; gap: 8px; align-items: center; }
  .row > select { flex: 1; min-width: 0; }
  #p-next { margin-top: 8px; }
  .starpick button { background: none; color: #f5b301; font-size: 30px; padding: 0 3px; line-height: 1.1; }
  .starpick button.off { color: var(--disabled-text-color, #bbb); }
  .actions { display: flex; justify-content: space-between; gap: 8px; margin-top: 8px; }
  .error { color: var(--error-color, #db4437); font-size: 14px; }
  .error:not(:empty) { margin: 8px 0; }
  .results { display: flex; flex-direction: column; gap: 8px; margin-top: 12px; }
  .result { display: flex; gap: 12px; align-items: center; padding: 8px; border-radius: 8px; border: 1px solid var(--divider-color); }
  .result .poster { width: 52px; flex: none; border-radius: 4px; }
  .result .ph { font-size: 9px; padding: 2px; }
  .result .info { flex: 1; min-width: 0; }
  .result .ttl { white-space: normal; }
  .result .add { display: flex; gap: 8px; flex: none; }
  .result .add select { width: 170px; }
  .hint { color: var(--secondary-text-color); font-size: 14px; margin-top: 12px; }
  .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; margin-bottom: 16px; }
  .charts { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(320px, 100%), 1fr)); gap: 16px; }
  .chart h3 { margin: 0 0 12px; font-size: 15px; font-weight: 500; }
  .chart svg { width: 100%; height: auto; display: block; }
  .chart rect { fill: var(--primary-color); }
  .chart text { fill: var(--secondary-text-color); font-size: 11px; }
  .chart line { stroke: var(--divider-color); }
  .hbar { display: grid; grid-template-columns: 80px 1fr 28px; gap: 8px; align-items: center; margin: 8px 0; font-size: 14px; }
  .hbar .track { height: 12px; border-radius: 6px; background: var(--divider-color); overflow: hidden; }
  .hbar .fill { height: 100%; background: var(--primary-color); }
  .hbar span:last-child { text-align: right; }
  .about img { width: 88px; display: block; margin: 16px 0 8px; }
  .about a { color: var(--primary-color); }
  @media (max-width: 600px) {
    main { padding: 12px; }
    .long { display: none; }
    .toolbar { padding: 4px; gap: 2px; }
    .toolbar .title { font-size: 18px; }
    .toolbar .seg button { padding: 6px 8px; font-size: 14px; }
    .grid { grid-template-columns: repeat(auto-fill, minmax(104px, 1fr)); gap: 12px; }
    .tab { padding: 10px 8px; font-size: 14px; }
    .overlay { padding: 0; align-items: stretch; }
    .dialog { max-height: none; border-radius: 0; padding: 16px; }
    .detail { grid-template-columns: minmax(0, 1fr); }
    .detail > .poster { width: 120px; }
    .result { flex-wrap: wrap; }
    .result .add { flex: 1 0 100%; }
    .result .add select { flex: 1; width: auto; }
  }
`;

class WatchlistPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._data = null;
    this._view = "lists";
    this._tab = "watching";
    this._type = "all";
    this._dialog = null; // {type: "detail", id} | {type: "add"} | {type: "about"}
    this._unsub = null;
    this._ignorePops = 0;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
      this._render();
      this._subscribe();
    }
    this._syncMenu();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    this._syncMenu();
  }

  set panel(panel) {
    this._panel = panel;
  }

  _syncMenu() {
    const menu = this._$("ha-menu-button");
    if (!menu) return;
    menu.hass = this._hass;
    menu.narrow = this._narrow;
  }

  _$(selector) {
    return this.shadowRoot.querySelector(selector);
  }

  connectedCallback() {
    this._onPop = () => this._popState();
    window.addEventListener("popstate", this._onPop);
    this._onImgError = (ev) => {
      // Lädt ein Poster nicht, steht der Titel an seiner Stelle.
      if (ev.target.dataset?.ph === undefined) return;
      const ph = document.createElement("div");
      ph.className = "ph";
      ph.textContent = ev.target.dataset.ph;
      ev.target.replaceWith(ph);
    };
    this.shadowRoot.addEventListener("error", this._onImgError, true);
    this._onKey = (ev) => {
      if (ev.key === "Escape" && this._dialog) this._closeDialog();
    };
    this.addEventListener("keydown", this._onKey);
    this._subscribe();
  }

  disconnectedCallback() {
    window.removeEventListener("popstate", this._onPop);
    this.shadowRoot.removeEventListener("error", this._onImgError, true);
    this.removeEventListener("keydown", this._onKey);
    this._unsub?.then((unsub) => unsub()).catch(() => {});
    this._unsub = null;
  }

  _subscribe() {
    if (this._unsub || !this._hass) return;
    this._unsub = this._hass.connection.subscribeMessage(
      (data) => {
        this._data = data;
        this._renderMain();
        this._refreshDetail();
      },
      { type: "watchlist/subscribe" }
    );
    this._unsub.catch((err) => {
      this._unsub = null;
      this._$("#main").innerHTML = `<div class="card empty">${esc(err.message || err)}</div>`;
    });
  }

  _ws(type, data = {}) {
    return this._hass.callWS({ type: `watchlist/${type}`, ...data });
  }

  _title(id) {
    return this._data?.titles.find((t) => t.id === id);
  }

  async _change(type, id, data = {}) {
    const errEl = () => this._$("#err") || this._$("#main-err");
    const before = errEl();
    if (before) before.textContent = "";
    try {
      await this._ws(type, { title_id: id, ...data });
    } catch (err) {
      const el = errEl();
      if (el) el.textContent = err.message || String(err);
      this._refreshDetail();
    }
  }

  // ---------- Übersicht ----------

  _render() {
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <div class="toolbar">
        <ha-menu-button></ha-menu-button>
        <div class="title">${esc(this._panel?.config?.name || "Sofaschaf")}</div>
        <div class="seg">
          <button data-view="lists">Listen</button>
          <button data-view="stats">Statistik</button>
        </div>
        <button class="icon" id="about" title="Info" aria-label="Info"><ha-icon icon="mdi:information-outline"></ha-icon></button>
        <button class="icon" id="add" title="Hinzufügen" aria-label="Hinzufügen"><ha-icon icon="mdi:plus"></ha-icon><span class="long">Hinzufügen</span></button>
      </div>
      <main id="main"><div class="empty">Wird geladen …</div></main>
      <div id="dialog"></div>`;
    this._$("#add").addEventListener("click", () => this._openAdd());
    this._$("#about").addEventListener("click", () => this._openAbout());
    this.shadowRoot.querySelectorAll("[data-view]").forEach((b) =>
      b.addEventListener("click", () => { this._view = b.dataset.view; this._renderMain(); })
    );
    this._markView();
  }

  _markView() {
    this.shadowRoot.querySelectorAll("[data-view]").forEach((b) => {
      b.classList.toggle("active", b.dataset.view === this._view);
      b.setAttribute("aria-pressed", b.dataset.view === this._view);
    });
  }

  _poster(t, size = "w342") {
    return t.poster_path
      ? `<img src="https://image.tmdb.org/t/p/${size}${esc(t.poster_path)}" alt="" loading="lazy" data-ph="${esc(t.title)}">`
      : `<div class="ph">${esc(t.title)}</div>`;
  }

  _nextHint(t) {
    // Was als Nächstes kommt, wenn alle erschienenen Folgen gesehen sind
    return t.next_air_date && t.next_air_date >= today() ? `Weiter am ${formatDate(t.next_air_date)}` : "";
  }

  _sorted(titles) {
    const byTitle = (a, b) => a.title.localeCompare(b.title, "de", { sensitivity: "base", numeric: true });
    if (this._tab === "watchlist") return titles.sort(byTitle);
    if (this._tab === "watched") {
      // Neue Staffeln zuerst, dann nach „Gesehen am“
      return titles.sort((a, b) => !!b.hint - !!a.hint || (b.watched || "").localeCompare(a.watched || "") || byTitle(a, b));
    }
    const last = (t) => t.progress_changed || t.status_changed;
    return titles.sort((a, b) => !!b.next_episode - !!a.next_episode || last(b).localeCompare(last(a)));
  }

  _renderMain() {
    const main = this._$("#main");
    if (!main || !this._data) return;
    this._markView();
    if (this._view === "stats") { this._renderStats(main); return; }

    const focusKey = this.shadowRoot.activeElement?.dataset?.key;
    const { titles, current_id: currentId } = this._data;
    const current = this._title(currentId);
    const visible = titles.filter((t) => this._type === "all" || t.media_type === this._type);
    const shelf = this._sorted(visible.filter((t) => t.status === this._tab));

    main.innerHTML = `
      ${current ? this._currentHtml(current) : ""}
      <div class="error" id="main-err" role="alert"></div>
      <div class="chips">
        ${TYPES.map((t) => `<button class="chip ${t.key === this._type ? "active" : ""}" data-type="${t.key}" data-key="type-${t.key}" aria-pressed="${t.key === this._type}">${t.label}</button>`).join("")}
      </div>
      <div class="tabs">
        ${LISTS.map((l) => `<button class="tab ${l.key === this._tab ? "active" : ""}" data-tab="${l.key}" data-key="tab-${l.key}" aria-pressed="${l.key === this._tab}">${l.label} (${visible.filter((t) => t.status === l.key).length})</button>`).join("")}
      </div>
      ${shelf.length ? `<div class="grid">${shelf.map((t) => this._tileHtml(t)).join("")}</div>` : this._emptyHtml()}`;

    main.querySelectorAll("[data-type]").forEach((el) =>
      el.addEventListener("click", () => { this._type = el.dataset.type; this._renderMain(); }));
    main.querySelectorAll("[data-tab]").forEach((el) =>
      el.addEventListener("click", () => { this._tab = el.dataset.tab; this._renderMain(); }));
    main.querySelectorAll("[data-open]").forEach((el) =>
      el.addEventListener("click", () => this._openDetail(el.dataset.open)));
    main.querySelectorAll("[data-next]").forEach((el) =>
      el.addEventListener("click", () => { el.disabled = true; this._change("next_episode", el.dataset.next); }));
    main.querySelector("#add-empty")?.addEventListener("click", () => this._openAdd());
    if (focusKey) main.querySelector(`[data-key="${CSS.escape(focusKey)}"]`)?.focus();
  }

  _currentHtml(t) {
    return `
      <div class="card current">
        <button class="open poster" data-open="${esc(t.id)}" data-key="cur-${esc(t.id)}" aria-label="${esc(t.title)} öffnen">${this._poster(t)}</button>
        <div class="info">
          <div class="label">Zuletzt geschaut</div>
          <div class="ttl">${esc(t.title)}</div>
          <div class="big">${progressText(t)}</div>
          ${t.next_episode
            ? `<button data-next="${esc(t.id)}" data-key="curnext-${esc(t.id)}">${t.season ? `Eine Folge weiter: ${ep(...t.next_episode)}` : `${ep(...t.next_episode)} gesehen`}</button>`
            : `<div class="sub">${t.hint ? HINTS[t.hint] : "Noch keine Folge erschienen"}${this._nextHint(t) ? `. ${this._nextHint(t)}` : ""}</div>`}
        </div>
      </div>`;
  }

  _tileHtml(t) {
    const watching = t.status === "watching";
    const lines = [];
    if (watching) lines.push(progressText(t));
    if (watching && t.hint) lines.push(this._nextHint(t) || HINTS[t.hint]);
    if (t.status === "watchlist") lines.push([TYPE_LABEL[t.media_type], t.year].filter(Boolean).join(" · "));
    if (t.status === "watched") lines.push(t.watched ? formatDate(t.watched) : "Ohne Datum");
    return `
      <div class="tile">
        <button class="open" data-open="${esc(t.id)}" data-key="tile-${esc(t.id)}">
          <div class="poster">${this._poster(t)}
            ${t.status === "watched" && t.hint ? `<span class="tag new">${HINTS[t.hint]}</span>` : ""}
            ${t.status === "watched" ? `<span class="tag">${TYPE_LABEL[t.media_type]}</span>` : ""}
          </div>
          <div class="ttl">${esc(t.title)}</div>
          ${lines.map((l) => `<div class="sub">${esc(l)}</div>`).join("")}
          ${t.rating ? `<div class="stars" role="img" aria-label="${t.rating} von 5 Sternen">${stars(t.rating)}</div>` : ""}
        </button>
        ${watching && t.next_episode ? `<button class="next" data-next="${esc(t.id)}" data-key="next-${esc(t.id)}" title="${ep(...t.next_episode)} als gesehen eintragen">✓ ${ep(...t.next_episode)}</button>` : ""}
      </div>`;
  }

  _emptyHtml() {
    const text = this._tab === "watching"
      ? (this._type === "movie"
        ? "Filme wechseln direkt von der Merkliste zu „Gesehen“."
        : "Du schaust gerade keine Serie. Trage bei einer Serie die erste Folge ein, dann erscheint sie hier.")
      : this._tab === "watchlist"
        ? "Deine Merkliste ist leer. Füge Serien und Filme hinzu, die du noch sehen möchtest."
        : "Hier stehen Serien und Filme, die du gesehen hast.";
    return `<div class="empty">${text}<br><button id="add-empty">Serie oder Film hinzufügen</button></div>`;
  }

  // ---------- Dialoge ----------

  // Ein offener Dialog bekommt einen Verlaufseintrag, damit die Zurück-Taste
  // (Android) ihn schließt und nicht die Seite verlässt.
  _popState() {
    if (this._ignorePops > 0) {
      this._ignorePops--;
      if (!this._ignorePops && this._dialog && !this._histPushed) this._pushHistory();
      return;
    }
    if (this._histPushed && this._dialog) this._closeDialog(true);
  }

  _pushHistory() {
    if (this._histPushed || this._ignorePops > 0) return;
    history.pushState({ ...(history.state || {}), watchlistDialog: true }, "");
    this._histPushed = true;
  }

  _showDialog(state, heading, inner) {
    if (!this._dialog) this._returnFocus = this.shadowRoot.activeElement?.dataset?.key;
    this._dialog = state;
    const host = this._$("#dialog");
    host.innerHTML = `
      <div class="overlay">
        <div class="dialog" role="dialog" aria-modal="true" aria-label="${esc(heading)}" tabindex="-1">
          <h2>${esc(heading)}</h2>
          <button class="close" aria-label="Schließen" title="Schließen"><ha-icon icon="mdi:close"></ha-icon></button>
          ${inner}
        </div>
      </div>`;
    this._pushHistory();
    const overlay = host.querySelector(".overlay");
    overlay.addEventListener("mousedown", (ev) => { if (ev.target === overlay) this._closeDialog(); });
    host.querySelector(".close").addEventListener("click", () => this._closeDialog());
    const dlg = host.querySelector(".dialog");
    dlg.focus();
    return dlg;
  }

  _closeDialog(fromBack = false) {
    this._saveNotes();
    this._dialog = null;
    this._$("#dialog").innerHTML = "";
    if (this._histPushed) {
      this._histPushed = false;
      if (!fromBack) {
        this._ignorePops++;
        history.back();
      }
    }
    if (this._returnFocus) this._$(`[data-key="${CSS.escape(this._returnFocus)}"]`)?.focus();
  }

  _openAbout() {
    const version = this._panel?.config?.version;
    this._showDialog({ type: "about" }, "Über das Sofaschaf", `
      <div class="about">
        <div>Serien und Filme in Home Assistant verwalten.${version ? ` Version ${esc(version)}.` : ""}</div>
        <div>Deine Listen liegen lokal in Home Assistant.</div>
        <img src="/watchlist_static/tmdb.svg" alt="TMDB">
        <div>Titel, Beschreibungen und Poster stammen von <a href="https://www.themoviedb.org" target="_blank" rel="noreferrer">The Movie Database (TMDB)</a>.</div>
        <div class="sub">This product uses the TMDB API but is not endorsed or certified by TMDB.</div>
      </div>`);
  }

  // ---------- Details ----------

  _openDetail(id) {
    const t = this._title(id);
    if (!t) return;
    const meta = [
      TYPE_LABEL[t.media_type], t.year,
      t.seasons.length ? plural(t.seasons.length, "Staffel", "Staffeln") : "",
      t.runtime ? `${t.runtime} min` : "",
      t.genres.join(", "),
    ].filter(Boolean).join(" · ");
    const dlg = this._showDialog({ type: "detail", id }, t.title, `
      <div class="detail">
        <div class="poster">${this._poster(t)}</div>
        <div>
          <div class="sub">${esc(meta)}</div>
          ${t.overview ? `<div class="overview">${esc(t.overview)}</div>` : ""}
          <div class="error" id="err" role="alert"></div>
          <div class="field"><label for="status">Liste</label>
            <select id="status">${listsFor(t.media_type).map((l) => `<option value="${l.key}">${l.label}</option>`).join("")}</select>
          </div>
          ${t.media_type === "tv" ? `<div class="field"><div class="lbl">Zuletzt gesehene Folge</div><div id="progress"></div></div>` : ""}
          <div class="field" id="watched-field"><label for="watched">Gesehen am</label><input type="date" id="watched"></div>
          <div class="field"><div class="lbl">Bewertung</div><div class="starpick" id="stars"></div></div>
          <div class="field"><label for="notes">Notizen</label><textarea id="notes" maxlength="10000">${esc(t.notes)}</textarea></div>
        </div>
      </div>
      <div class="actions"><button class="danger" id="delete">Löschen</button><button id="done">Fertig</button></div>`);
    dlg.querySelector("#status").addEventListener("change", (ev) => this._change("update", id, { status: ev.target.value }));
    dlg.querySelector("#watched").addEventListener("change", (ev) => this._change("update", id, { watched: ev.target.value }));
    dlg.querySelector("#notes").addEventListener("blur", () => this._saveNotes());
    dlg.querySelector("#done").addEventListener("click", () => this._closeDialog());
    dlg.querySelector("#delete").addEventListener("click", async () => {
      if (!confirm(`„${t.title}“ wirklich löschen? Bewertung, Fortschritt und Notizen gehen verloren.`)) return;
      await this._change("delete", id);
    });
    this._refreshDetail();
  }

  _saveNotes() {
    if (this._dialog?.type !== "detail") return;
    const t = this._title(this._dialog.id);
    const notes = this._$("#notes")?.value;
    if (t && notes !== undefined && notes !== t.notes) this._change("update", t.id, { notes });
  }

  _refreshDetail() {
    if (this._dialog?.type !== "detail") return;
    const t = this._title(this._dialog.id);
    if (!t) { this._closeDialog(); return; }
    this._$("#status").value = t.status;
    const watched = this._$("#watched");
    this._$("#watched-field").hidden = t.status !== "watched";
    watched.max = today();
    if (this.shadowRoot.activeElement !== watched) watched.value = t.watched || "";

    const starsEl = this._$("#stars");
    const focused = this.shadowRoot.activeElement;
    const focusStar = focused?.dataset?.star;
    starsEl.innerHTML = [1, 2, 3, 4, 5].map((n) =>
      `<button class="${n <= (t.rating || 0) ? "" : "off"}" data-star="${n}" aria-pressed="${n === t.rating}" aria-label="${plural(n, "Stern", "Sterne")}">★</button>`).join("");
    starsEl.querySelectorAll("button").forEach((b) =>
      b.addEventListener("click", () => {
        const n = +b.dataset.star;
        // Ein Tipp auf die aktuelle Bewertung entfernt sie
        this._change("update", t.id, { rating: this._title(t.id)?.rating === n ? 0 : n });
      }));
    if (focusStar) starsEl.querySelector(`[data-star="${focusStar}"]`).focus();
    if (t.media_type === "tv") this._renderProgress(t, t.season || 0, focused?.id);
  }

  // Die Staffel wird erst mit der gewählten Folge gespeichert.
  _renderProgress(t, season, focusId) {
    const box = this._$("#progress");
    if (!t.seasons.length) {
      box.innerHTML = `<div class="sub">TMDB kennt noch keine Folgen.</div>`;
      return;
    }
    const count = (t.seasons.find(([n]) => n === season) || [0, 0])[1];
    const chosen = season === t.season ? t.episode : 0;
    box.innerHTML = `
      <div class="row">
        <select id="p-season" aria-label="Staffel">
          <option value="0">Noch nicht begonnen</option>
          ${t.seasons.map(([n]) => `<option value="${n}" ${n === season ? "selected" : ""}>Staffel ${n}</option>`).join("")}
        </select>
        <select id="p-episode" aria-label="Folge" ${season ? "" : "hidden"}>
          ${chosen ? "" : `<option value="0" selected>Folge wählen</option>`}
          ${Array.from({ length: count }, (_, i) => `<option value="${i + 1}" ${i + 1 === chosen ? "selected" : ""}>Folge ${i + 1} von ${count}</option>`).join("")}
        </select>
      </div>
      ${t.next_episode ? `<button id="p-next">Eine Folge weiter: ${ep(...t.next_episode)}</button>` : ""}
      ${t.hint ? `<div class="sub" style="margin-top:8px">${HINTS[t.hint]}${this._nextHint(t) ? `. ${this._nextHint(t)}` : ""}</div>` : ""}`;
    box.querySelector("#p-season").addEventListener("change", (ev) => {
      const value = +ev.target.value;
      if (!value) this._change("update", t.id, { season: 0, episode: 0 });
      else { this._renderProgress(this._title(t.id) || t, value); this._$("#p-episode").focus(); }
    });
    box.querySelector("#p-episode").addEventListener("change", (ev) => {
      if (+ev.target.value) this._change("update", t.id, { season, episode: +ev.target.value });
    });
    box.querySelector("#p-next")?.addEventListener("click", (ev) => {
      ev.target.disabled = true;
      this._change("next_episode", t.id);
    });
    if (focusId?.startsWith("p-")) box.querySelector(`#${focusId}`)?.focus();
  }

  // ---------- Hinzufügen ----------

  _openAdd() {
    const state = { type: "add", seq: 0, results: [], kind: "all", lists: {} };
    const dlg = this._showDialog(state, "Serie oder Film hinzufügen", `
      <input type="search" id="query" placeholder="Titel suchen" aria-label="Titel suchen" autocomplete="off" maxlength="200">
      <div class="chips" style="margin:12px 0 0">
        ${TYPES.map((t) => `<button class="chip" data-kind="${t.key}">${t.label}</button>`).join("")}
      </div>
      <div class="error" id="err" role="alert"></div>
      <div class="hint" id="hint" role="status">Die Suche startet beim Tippen.</div>
      <div class="results" id="results"></div>`);
    const query = dlg.querySelector("#query");
    const hint = dlg.querySelector("#hint");
    const errEl = dlg.querySelector("#err");
    const resultsEl = dlg.querySelector("#results");
    query.focus();

    const existing = (r) => this._data.titles.find((t) => t.media_type === r.media_type && t.tmdb_id === r.tmdb_id);
    const renderResults = () => {
      resultsEl.innerHTML = state.results.map((r, i) => {
        const have = existing(r);
        const other = r.original_title && r.original_title !== r.title ? ` · ${r.original_title}` : "";
        return `
          <div class="result">
            <div class="poster">${this._poster(r, "w154")}</div>
            <div class="info">
              <div class="ttl">${esc(r.title)}</div>
              <div class="sub">${esc([TYPE_LABEL[r.media_type], r.year].filter(Boolean).join(" · ") + other)}</div>
            </div>
            <div class="add">
              ${have
                ? `<button class="flat" data-have="${esc(have.id)}">✓ ${LIST_LABEL[have.status]}</button>`
                : `<select data-list="${i}" aria-label="Liste für ${esc(r.title)}">
                     ${["watchlist", "watching", "watched"].filter((k) => r.media_type === "tv" || k !== "watching")
                       .map((k) => `<option value="${k}" ${k === state.lists[i] ? "selected" : ""}>${LIST_LABEL[k]}</option>`).join("")}
                   </select>
                   <button data-add="${i}" ${state.busy ? "disabled" : ""}>Hinzufügen</button>`}
            </div>
          </div>`;
      }).join("");
      resultsEl.querySelectorAll("[data-list]").forEach((el) =>
        el.addEventListener("change", () => { state.lists[el.dataset.list] = el.value; }));
      resultsEl.querySelectorAll("[data-have]").forEach((el) =>
        el.addEventListener("click", () => this._openDetail(el.dataset.have)));
      resultsEl.querySelectorAll("[data-add]").forEach((el) =>
        el.addEventListener("click", () => add(+el.dataset.add)));
    };

    const add = async (i) => {
      const r = state.results[i];
      const status = state.lists[i] || "watchlist";
      errEl.textContent = "";
      state.busy = true;
      renderResults();
      try {
        const { title } = await this._ws("add", { tmdb_id: r.tmdb_id, media_type: r.media_type, status });
        if (this._dialog !== state) return;
        // Bei „Schaue ich gerade“ fehlt noch die Folge, bei „Gesehen“ Bewertung und Datum.
        if (status !== "watchlist" && this._title(title.id)) { this._openDetail(title.id); return; }
        hint.textContent = `„${title.title}“ steht jetzt unter „${LIST_LABEL[title.status]}“.`;
      } catch (err) {
        errEl.textContent = err.message || String(err);
      } finally {
        state.busy = false;
        if (this._dialog === state) renderResults();
      }
    };

    const search = async () => {
      const text = query.value.trim();
      const seq = ++state.seq;
      errEl.textContent = "";
      if (text.length < 2) {
        state.results = [];
        renderResults();
        hint.textContent = "Die Suche startet beim Tippen.";
        return;
      }
      hint.textContent = "Suche läuft …";
      try {
        const { results } = await this._ws("search", { query: text, ...(state.kind === "all" ? {} : { media_type: state.kind }) });
        if (this._dialog !== state || seq !== state.seq) return;
        state.results = results;
        state.lists = {};
        hint.textContent = results.length ? plural(results.length, "Treffer", "Treffer") : "Nichts gefunden. Versuche es mit dem Originaltitel.";
        renderResults();
      } catch (err) {
        if (seq !== state.seq) return;
        hint.textContent = "";
        errEl.textContent = err.message || String(err);
      }
    };

    const markKind = () => dlg.querySelectorAll("[data-kind]").forEach((c) => {
      c.classList.toggle("active", c.dataset.kind === state.kind);
      c.setAttribute("aria-pressed", c.dataset.kind === state.kind);
    });
    markKind();
    dlg.querySelectorAll("[data-kind]").forEach((c) =>
      c.addEventListener("click", () => { state.kind = c.dataset.kind; markKind(); search(); }));
    let timer;
    query.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(search, 400); });
    query.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { clearTimeout(timer); search(); } });
  }

  // ---------- Statistik ----------

  _renderStats(main) {
    const watched = this._data.titles.filter((t) => t.status === "watched");
    const yearOf = (t) => (t.watched ? +t.watched.slice(0, 4) : null);
    const years = [...new Set(watched.map(yearOf).filter(Boolean))].sort((a, b) => b - a);
    if (this._year !== "all" && !years.includes(this._year)) this._year = years[0] || "all";
    const all = this._year === "all";
    const scope = watched.filter((t) => all || yearOf(t) === this._year);
    const undated = scope.filter((t) => !t.watched).length;
    const count = (type) => scope.filter((t) => t.media_type === type).length;
    const rated = scope.filter((t) => t.rating);
    const average = rated.reduce((n, t) => n + t.rating, 0) / rated.length;

    const labels = all ? [...years].reverse() : MONTHS;
    const values = labels.map((label, i) =>
      scope.filter((t) => t.watched && (all ? yearOf(t) === label : +t.watched.slice(5, 7) === i + 1)).length);

    main.innerHTML = !watched.length
      ? `<div class="card empty">Sobald du eine Serie oder einen Film gesehen hast, erscheint hier deine Statistik.</div>`
      : `
      <div class="chips">
        ${[...years, "all"].map((y) => `<button class="chip ${y === this._year ? "active" : ""}" data-year="${y}" aria-pressed="${y === this._year}">${y === "all" ? "Alle Jahre" : y}</button>`).join("")}
      </div>
      <div class="kpis">
        <div class="card"><div class="label">Serien</div><div class="big">${count("tv")}</div></div>
        <div class="card"><div class="label">Filme</div><div class="big">${count("movie")}</div></div>
        <div class="card"><div class="label">Durchschnittliche Bewertung</div><div class="big">${rated.length ? `${num(average, 1)} ★` : "–"}</div></div>
      </div>
      <div class="charts">
        <div class="card chart"><h3>Gesehen ${all ? "pro Jahr" : `pro Monat ${this._year}`}</h3>
          ${labels.length ? this._bars(labels, values) : ""}
          ${undated ? `<div class="sub">${plural(undated, "Titel", "Titel")} ohne Datum</div>` : ""}</div>
        <div class="card chart"><h3>Bewertungen</h3>
          ${rated.length ? [5, 4, 3, 2, 1].map((n) => {
            const amount = rated.filter((t) => t.rating === n).length;
            return `<div class="hbar"><span aria-label="${plural(n, "Stern", "Sterne")}">${"★".repeat(n)}</span><div class="track"><div class="fill" style="width:${(amount / rated.length) * 100}%"></div></div><span>${amount}</span></div>`;
          }).join("") : `<div class="sub">Noch keine Bewertungen.</div>`}</div>
      </div>`;
    main.querySelectorAll("[data-year]").forEach((el) =>
      el.addEventListener("click", () => { this._year = el.dataset.year === "all" ? "all" : +el.dataset.year; this._renderMain(); }));
  }

  _bars(labels, values) {
    const W = 360, H = 170, top = 18, bottom = 22;
    const max = Math.max(...values, 1);
    const slot = W / values.length;
    const width = Math.min(slot * 0.68, 34);
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(labels.map((l, i) => `${l}: ${values[i]}`).join(", "))}">
      <line x1="0" x2="${W}" y1="${H - bottom}" y2="${H - bottom}"></line>
      ${values.map((v, i) => {
        const h = ((H - top - bottom) * v) / max;
        const x = i * slot + slot / 2;
        return `${v ? `<rect x="${x - width / 2}" y="${H - bottom - h}" width="${width}" height="${h}" rx="3"></rect><text x="${x}" y="${H - bottom - h - 4}" text-anchor="middle">${v}</text>` : ""}
          <text x="${x}" y="${H - 6}" text-anchor="middle">${esc(labels[i])}</text>`;
      }).join("")}</svg>`;
  }
}

if (!customElements.get("watchlist-panel")) {
  customElements.define("watchlist-panel", WatchlistPanel);
}
