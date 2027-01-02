// Panel des Sofaschafs für Home Assistant. Kein Build-Schritt nötig.

const LISTS = [
  { key: "watching", label: "Schaue ich gerade" },
  { key: "watchlist", label: "Merkliste" },
  { key: "watched", label: "Gesehen" },
  { key: "dropped", label: "Abgebrochen" },
];
const LIST_LABEL = Object.fromEntries(LISTS.map((l) => [l.key, l.label]));
const TYPES = [
  { key: "all", label: "Alle" },
  { key: "tv", label: "Serien" },
  { key: "movie", label: "Filme" },
];
const TYPE_LABEL = { tv: "Serie", movie: "Film" };
// Varianten desselben Anbieters zählen als einer: „Paramount Plus Apple TV channel“ ist Paramount+
const providerName = (name) => name
  .replace(/ (Amazon|Apple TV) channel\s*$/i, "")
  .replace(/( Standard| Basic)? with Ads$/i, "")
  .trim()
  .replace(/ Plus$/i, "+");
// Stehen in der Auswahl oben, in dieser Reihenfolge
const BIG_PROVIDERS = ["Netflix", "Amazon Prime Video", "Disney+", "Apple TV", "Apple TV+", "HBO Max", "WOW", "Paramount+", "RTL+", "Joyn"];
const providerRank = (name) => (BIG_PROVIDERS.indexOf(name) + 1) || BIG_PROVIDERS.length + 1;
// Aufklappbare Filter: Es erscheint alles, was zu mindestens einer Auswahl je Filter passt.
const FILTERS = [
  { key: "genre", all: "Alle Genres", many: "Genres", of: (t) => t.genres },
  { key: "provider", all: "Alle Anbieter", many: "Anbieter", of: (t) => (t.providers || []).map((p) => providerName(p.name)), rank: providerRank, search: "Anbieter suchen" },
  { key: "person", all: "Zusammen mit", many: "Personen", of: (t) => t.companions },
  { key: "tag", all: "Alle Tags", many: "Tags", of: (t) => t.tags },
  { key: "rating", all: "Alle Sterne", many: "Bewertungen", of: (t) => (t.rating ? [plural(t.rating, "Stern", "Sterne")] : []), rank: (name) => -parseInt(name, 10) },
];
const SORTS = [
  { key: "default", label: "Standard" },
  { key: "title", label: "A bis Z" },
  { key: "rating", label: "Sterne" },
  { key: "added", label: "Zuletzt hinzugefügt" },
];
const HINTS = {
  new_season: "Neue Staffel",
  new_episodes: "Neue Folgen",
  up_to_date: "Auf dem neuesten Stand",
};
const SERIES_STATUS = { planned: "Angekündigt", running: "Läuft", ended: "Beendet", canceled: "Abgesetzt" };
const MONTHS = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];
const listsFor = (type) => LISTS.filter((l) => type === "tv" || l.key !== "watching");
const byTitle = (a, b) => a.title.localeCompare(b.title, "de", { sensitivity: "base", numeric: true });

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
const ep = (season, episode) => `S${season} F${episode}`;
// Seite der zuletzt gesehenen Folge. Zählt TMDB über Staffeln hinweg weiter, passt nur die Staffel.
const tmdbUrl = (t) => `https://www.themoviedb.org/tv/${t.tmdb_id}${t.season
  ? `/season/${t.season}${t.continuous_numbering ? "" : `/episode/${t.episode}`}` : ""}?language=de-DE`;
const progressText = (t) => (t.season ? ep(t.season, t.episode) : "Noch nicht begonnen");
const withName = (text, name) => (name ? `${text} · ${name}` : text);
// Was von einer angefangenen Serie schon erschienen und noch nicht gesehen ist
const remainingText = ({ remaining: [episodes, seasons] }) => `Noch ${[
  episodes ? plural(episodes, "Folge", "Folgen") : "",
  seasons ? plural(seasons, "Staffel", "Staffeln") : "",
].filter(Boolean).join(" und ")}`;
const BLOCK_ROWS = 3;
const SNACK_TIME = 8000;
// Für die Suche: Groß- und Kleinschreibung, Akzente und Umlautpunkte spielen keine Rolle
const plain = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
const stars = (rating) => "★".repeat(rating) + "☆".repeat(5 - rating);
const num = (n, digits = 0) => n.toLocaleString("de-DE", { maximumFractionDigits: digits });
// Bewertung der TMDB-Nutzer, leer ohne Stimmen
const votesText = (t) => (t.vote_count
  ? `TMDB ${num(t.vote_average, 1)} von 10 · ${t.vote_count.toLocaleString("de-DE")} ${t.vote_count === 1 ? "Stimme" : "Stimmen"}` : "");
// Datum JJJJ-MM-TT ohne Umweg über die Zeitzone
const formatDate = (day) => (day ? day.split("-").reverse().map(Number).join(".") : "");
const dateLabel = (status) => `${status === "watched" ? "Gesehen am" : "Zuletzt gesehen am"} (optional)`;
const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const JUSTWATCH = `<a href="https://www.justwatch.com/de" target="_blank" rel="noreferrer">JustWatch</a>`;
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
  .toolbar .logo { flex: none; }
  .toolbar .title { flex: 1; min-width: 0; font-size: 20px; line-height: 1.2; }
  .toolbar .title > div { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .toolbar .version { font-size: 12px; opacity: .8; }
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
  .blocks { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(340px, 100%), 1fr)); gap: 16px; margin-bottom: 16px; }
  .block { min-width: 0; padding: 12px 16px; }
  .block h2 { margin: 0 0 4px; font-size: 16px; font-weight: 500; }
  .item { display: flex; align-items: center; gap: 12px; padding: 6px 0; }
  .item .open { flex: 1; min-width: 0; display: flex; align-items: center; gap: 12px; }
  .item .poster { width: 44px; flex: none; border-radius: 4px; }
  .item .ph { font-size: 8px; padding: 2px; }
  .item .info { min-width: 0; }
  .item .sub { font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .item > [data-next] { flex: none; width: 40px; height: 40px; padding: 0; border-radius: 50%; display: flex; align-items: center; justify-content: center; }
  .block > .flat { padding: 6px 0; font-size: 14px; }
  .poster {
    aspect-ratio: 2 / 3; border-radius: 8px; overflow: hidden; position: relative;
    background: var(--secondary-background-color); box-shadow: 0 2px 6px rgba(0, 0, 0, .2);
  }
  .poster img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .ph { height: 100%; display: flex; align-items: center; justify-content: center; text-align: center; padding: 8px; font-size: 13px; overflow-wrap: anywhere; color: var(--secondary-text-color); }
  .tag { position: absolute; left: 6px; bottom: 6px; background: rgba(0, 0, 0, .72); color: #fff; font-size: 11px; padding: 2px 6px; border-radius: 4px; }
  .together { position: absolute; right: 6px; top: 6px; display: flex; background: rgba(0, 0, 0, .72); color: #fff; padding: 3px; border-radius: 4px; --mdc-icon-size: 16px; }
  .tag.new { top: 6px; bottom: auto; background: var(--accent-color, #ff9800); color: #000; font-weight: 500; }
  #own-query { margin-bottom: 12px; background: var(--card-background-color, #fff); }
  #lists > .hint { margin: 0 0 12px; }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; align-items: center; }
  .chip { background: transparent; color: var(--primary-text-color); border: 1px solid var(--divider-color); border-radius: 16px; padding: 5px 14px; font-size: 14px; }
  .tools { display: inline-flex; }
  .tool { display: inline-flex; padding: 6px; }
  .sort { display: flex; align-items: center; gap: 8px; margin-left: auto; font-size: 14px; color: var(--secondary-text-color); }
  .sort select { width: auto; padding: 5px 8px; background: var(--card-background-color, #fff); }
  .filter { position: relative; }
  .filter > .chip { max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .filter.active > .chip { border-color: var(--primary-color); color: var(--primary-color); }
  .menu {
    position: absolute; top: calc(100% + 4px); left: 0; z-index: 1; min-width: 220px; max-height: 320px; overflow: auto;
    background: var(--card-background-color, #fff); border: 1px solid var(--divider-color); border-radius: 8px;
    box-shadow: 0 4px 16px rgba(0, 0, 0, .25); padding: 6px;
  }
  .menu label { display: flex; align-items: center; gap: 10px; padding: 8px; border-radius: 6px; cursor: pointer; font-size: 14px; }
  .menu label:hover { background: var(--secondary-background-color); }
  .menu #menu-query { position: sticky; top: 0; z-index: 1; margin-bottom: 4px; }
  .menu #menu-none { padding: 8px; }
  .menu [type=checkbox] { width: 18px; height: 18px; flex: none; margin: 0; accent-color: var(--primary-color); }
  .menu button { width: 100%; }
  .chip.active { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
  .tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--divider-color); margin-bottom: 16px; overflow-x: auto; scrollbar-width: none; }
  .tab { background: none; color: var(--secondary-text-color); border-radius: 0; border-bottom: 2px solid transparent; padding: 10px 12px; white-space: nowrap; }
  .tab.active { color: var(--primary-color); border-bottom-color: var(--primary-color); }
  .tab:focus-visible { outline-offset: -2px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 16px; }
  .tile { min-width: 0; }
  .tile .ttl { font-size: 14px; margin-top: 6px; }
  .tile .sub { font-size: 12px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  /* Sterne stehen unten, damit sie in einer Reihe auf gleicher Höhe liegen */
  .tile .open { height: 100%; display: flex; flex-direction: column; }
  .tile .poster { flex: none; width: 100%; }
  .tile .ttl { max-width: 100%; }
  .tile .stars { margin-top: auto; }
  .stars { color: #f5b301; font-size: 14px; }
  .empty { text-align: center; padding: 48px 16px; color: var(--secondary-text-color); }
  .empty button { margin-top: 16px; }
  .overlay { position: fixed; inset: 0; background: rgba(0, 0, 0, .5); z-index: 10; display: flex; align-items: center; justify-content: center; padding: 16px; }
  .dialog {
    background: var(--card-background-color, #fff); border-radius: var(--radius); position: relative;
    width: 100%; max-width: 680px; max-height: 90vh; overflow: hidden;
    display: flex; flex-direction: column;
  }
  .dialog > .body { overflow: auto; min-height: 0; padding: 4px 20px 20px; }
  .dialog > .footer { flex: none; border-top: 1px solid var(--divider-color); padding: 12px 20px max(12px, env(safe-area-inset-bottom)); }
  .dialog h2 { flex: none; margin: 0; padding: 20px 60px 8px 20px; font-size: 20px; font-weight: 500; }
  .close { position: absolute; top: 12px; right: 12px; padding: 6px; background: none; color: var(--secondary-text-color); display: inline-flex; }
  .detail { display: grid; grid-template-columns: 160px minmax(0, 1fr); gap: 20px; }
  .overview { font-size: 14px; line-height: 1.45; margin: 8px 0 16px; }
  .field { margin-bottom: 16px; }
  .field .chips { margin-bottom: 0; }
  .earlier { display: flex; flex-wrap: wrap; align-items: center; gap: 2px 8px; margin-top: 6px; }
  .earlier button { background: none; color: inherit; padding: 2px 6px; font-size: 14px; }
  .field > label, .field > .lbl { display: block; font-size: 13px; color: var(--secondary-text-color); margin-bottom: 4px; }
  select, input, textarea {
    width: 100%; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--divider-color, #ccc);
    background: var(--secondary-background-color); color: var(--primary-text-color);
  }
  textarea { min-height: 80px; resize: vertical; }
  #p-season, #p-episode { text-overflow: ellipsis; }
  .row { display: flex; gap: 8px; align-items: center; }
  .row > select, .row > input { flex: 1; min-width: 0; }
  .row > button { flex: none; }
  .section { border: 1px solid var(--divider-color); border-radius: 8px; padding: 12px; margin-bottom: 12px; }
  .section > h3 { margin: 0 0 12px; font-size: 15px; font-weight: 500; }
  .section > :last-child { margin-bottom: 0; }
  .providers { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-top: 8px; }
  .provider { width: 32px; height: 32px; border-radius: 7px; overflow: hidden; background: var(--secondary-background-color); }
  .provider img { width: 100%; height: 100%; display: block; }
  .provider .ph { padding: 0; font-size: 7px; }
  .providers .label { font-size: 12px; margin-left: 2px; }
  .providers a { color: inherit; }
  .more { display: inline-block; margin-top: 10px; font-size: 14px; color: var(--primary-color); }
  #p-next { margin-top: 8px; }
  .starpick button { background: none; color: #f5b301; font-size: 30px; padding: 0 3px; line-height: 1.1; }
  .starpick button.off { color: var(--disabled-text-color, #bbb); }
  #snack { position: fixed; left: 16px; right: 16px; bottom: max(16px, env(safe-area-inset-bottom)); z-index: 20; width: fit-content; max-width: 480px; box-sizing: border-box; margin: 0 auto; display: flex; align-items: center; gap: 8px; padding: 6px 8px 6px 16px; border-radius: 8px; background: #323232; color: #fff; font-size: 14px; }
  #snack[hidden] { display: none; }
  #snack .name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  #snack .what { flex: none; }
  #snack #undo { flex: none; color: #8ecbff; }
  .footer #snack { position: static; width: auto; max-width: none; margin: 0 0 8px; }
  .footer #snack .what { flex: 1; }
  .actions { display: flex; justify-content: space-between; gap: 8px; }
  .error { color: var(--error-color, #db4437); font-size: 14px; }
  .error:not(:empty) { margin: 8px 0; }
  .footer .error:not(:empty) { margin: 0 0 8px; }
  .results { display: flex; flex-direction: column; gap: 8px; margin-top: 12px; }
  .result { display: flex; gap: 12px; align-items: flex-start; padding: 8px; border-radius: 8px; border: 1px solid var(--divider-color); background: none; color: inherit; text-align: left; width: 100%; }
  .result:hover { background: var(--secondary-background-color); }
  .result .have { flex: none; font-size: 14px; color: var(--primary-color); }
  .result .poster { width: 52px; flex: none; border-radius: 4px; }
  .result .ph { font-size: 9px; padding: 2px; }
  .result .info { flex: 1; min-width: 0; }
  .result .ttl { white-space: normal; }
  .result .about-it { margin-top: 4px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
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
    .chips { position: relative; }
    .filter { position: static; }
    .sort { margin-left: 0; }
    .tabs { display: grid; grid-template-columns: 1fr 1fr; gap: 0; }
    .menu { right: 0; }
    .tab { padding: 10px 8px; font-size: 14px; }
    .overlay { padding: 0; align-items: stretch; }
    .dialog { max-height: none; border-radius: 0; }
    .dialog h2 { padding: 16px 56px 8px 16px; }
    .dialog > .body { padding: 4px 16px 16px; }
    .dialog > .footer { padding-left: 16px; padding-right: 16px; }
    .detail { grid-template-columns: minmax(0, 1fr); }
    .side > .poster { width: 120px; }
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
    this._query = "";
    this._sort = "default";
    this._filters = Object.fromEntries(FILTERS.map((f) => [f.key, new Set()]));
    this._menu = null; // Schlüssel des aufgeklappten Filters
    this._menuQuery = ""; // Suche im aufgeklappten Filter
    this._allUnfinished = false; // „Noch nicht zu Ende“ aufgeklappt
    this._names = new Map(); // Folgentitel je Serie und Staffel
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
    this._syncVersion();
  }

  _syncVersion() {
    const version = this._panel?.config?.version;
    const el = this._$("#version");
    if (el) el.textContent = version ? `Version ${version}` : "";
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
      if (ev.key !== "Escape") return;
      if (this._dialog) this._closeDialog();
      else if (this._menu) { const key = this._menu; this._closeMenu(); this._$(`#filter-${key}`)?.focus(); }
    };
    this._onPointer = (ev) => {
      if (this._menu && !ev.composedPath().includes(this._$(".menu")?.parentElement)) this._closeMenu();
    };
    window.addEventListener("pointerdown", this._onPointer);
    this.addEventListener("keydown", this._onKey);
    this._subscribe();
  }

  disconnectedCallback() {
    window.removeEventListener("popstate", this._onPop);
    window.removeEventListener("pointerdown", this._onPointer);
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

  // Eine Folge weiter, danach lässt sich der Tipp kurz zurücknehmen
  async _advance(id) {
    const result = await this._change("next_episode", id);
    if (result) this._showSnack(result.title);
  }

  _showSnack(t) {
    const snack = this._$("#snack");
    snack.innerHTML = `
      <span class="name">${esc(t.title)}</span><span class="what">${ep(t.season, t.episode)} eingetragen</span>
      <button class="flat" id="undo">Rückgängig</button>`;
    snack.hidden = false;
    this._placeSnack();
    snack.querySelector("#undo").addEventListener("click", () => {
      this._hideSnack();
      this._change("undo_next_episode", t.id);
    });
    clearTimeout(this._snackTimer);
    this._snackTimer = setTimeout(() => this._hideSnack(), SNACK_TIME);
  }

  _hideSnack() {
    clearTimeout(this._snackTimer);
    this._$("#snack").hidden = true;
  }

  // Im Dialog steht die Leiste über den Knöpfen, sonst würde sie sie verdecken
  _placeSnack() {
    const footer = this._$(".footer");
    if (footer) footer.prepend(this._$("#snack"));
    else this.shadowRoot.append(this._$("#snack"));
  }

  async _change(type, id, data = {}) {
    const errEl = () => this._$("#err") || this._$("#main-err");
    const before = errEl();
    if (before) before.textContent = "";
    try {
      return await this._ws(type, { title_id: id, ...data });
    } catch (err) {
      const el = errEl();
      if (el) el.textContent = err.message || String(err);
      this._refreshDetail();
      return undefined;
    }
  }

  // ---------- Übersicht ----------

  _render() {
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <div class="toolbar">
        <ha-menu-button></ha-menu-button>
        <img class="logo" src="/watchlist_static/logo.svg" alt="" width="40" height="40">
        <div class="title">
          <div>${esc(this._panel?.config?.name || "Sofaschaf")}</div>
          <div class="version" id="version"></div>
        </div>
        <div class="seg">
          <button data-view="lists">Listen</button>
          <button data-view="stats">Statistik</button>
        </div>
        <button class="icon" id="about" title="Info" aria-label="Info"><ha-icon icon="mdi:information-outline"></ha-icon></button>
        <button class="icon" id="add" title="Hinzufügen" aria-label="Hinzufügen"><ha-icon icon="mdi:plus"></ha-icon><span class="long">Hinzufügen</span></button>
      </div>
      <main id="main"><div class="empty">Wird geladen …</div></main>
      <div id="dialog"></div>
      <div id="snack" role="status" hidden></div>`;
    this._$("#add").addEventListener("click", () => this._openAdd());
    this._$("#about").addEventListener("click", () => this._openAbout());
    this.shadowRoot.querySelectorAll("[data-view]").forEach((b) =>
      b.addEventListener("click", () => { this._view = b.dataset.view; this._renderMain(); })
    );
    this._markView();
    this._syncVersion();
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
    // Wann die nächste Folge erscheint
    return t.next_air_date && t.next_air_date >= today() ? `Neue Folge am ${formatDate(t.next_air_date)}` : "";
  }

  _sorted(titles) {
    if (this._sort === "rating") return titles.sort((a, b) => (b.rating || 0) - (a.rating || 0) || byTitle(a, b));
    if (this._sort === "added") return titles.sort((a, b) => b.added.localeCompare(a.added));
    if (this._sort === "title" || this._tab === "watchlist") return titles.sort(byTitle);
    // „Gesehen am“, ohne Datum am Ende
    if (this._tab === "watched") return titles.sort((a, b) => (b.watched || "").localeCompare(a.watched || "") || byTitle(a, b));
    if (this._tab === "dropped") return titles.sort((a, b) => b.status_changed.localeCompare(a.status_changed));
    // Zuletzt geschaut: „Eine Folge weiter“, sonst die letzte Änderung am Fortschritt
    const seen = (t) => t.last_watched || t.progress_changed || t.status_changed;
    return titles.sort((a, b) => seen(b).localeCompare(seen(a)));
  }

  _renderMain() {
    const main = this._$("#main");
    if (!main || !this._data) return;
    this._markView();
    if (this._view === "stats") { this._renderStats(main); return; }

    const focusKey = this.shadowRoot.activeElement?.dataset?.key;
    const menuScroll = this._$(".menu")?.scrollTop;
    // Das Suchfeld bleibt beim Aktualisieren stehen, sonst schließt sich beim Tippen die Tastatur
    if (!this._$("#lists")) {
      main.innerHTML = `
        <div id="blocks"></div>
        <div class="error" id="main-err" role="alert"></div>
        <input type="search" id="own-query" placeholder="In deinen Listen suchen" aria-label="In deinen Listen suchen" autocomplete="off" maxlength="200">
        <div id="lists"></div>`;
      this._$("#own-query").addEventListener("input", (ev) => { this._query = ev.target.value; this._renderMain(); });
    }
    const input = this._$("#own-query");
    if (input.value !== this._query) input.value = this._query;
    input.hidden = !this._data.titles.length;
    this._$("#blocks").innerHTML = this._blocksHtml();
    this._$("#lists").innerHTML = this._query.trim() ? this._foundHtml() : this._listsHtml();

    main.querySelectorAll("[data-type]").forEach((el) =>
      el.addEventListener("click", () => { this._type = el.dataset.type; this._renderMain(); }));
    main.querySelectorAll("[data-filter]").forEach((el) =>
      el.addEventListener("click", () => { this._menu = this._menu === el.dataset.filter ? null : el.dataset.filter; this._menuQuery = ""; this._renderMain(); }));
    main.querySelectorAll("[data-choice]").forEach((el) =>
      el.addEventListener("change", () => {
        const chosen = this._filters[this._menu];
        if (el.checked) chosen.add(el.dataset.choice);
        else chosen.delete(el.dataset.choice);
        this._renderMain();
      }));
    main.querySelector("[data-clear]")?.addEventListener("click", () => { this._filters[this._menu].clear(); this._menu = null; this._renderMain(); });
    main.querySelector("#clear-all")?.addEventListener("click", () => { this._clearFilters(); this._renderMain(); });
    main.querySelector("#sort")?.addEventListener("change", (ev) => { this._sort = ev.target.value; this._renderMain(); });
    main.querySelector("#menu-query")?.addEventListener("input", (ev) => { this._menuQuery = ev.target.value; this._searchMenu(); });
    this._searchMenu();
    if (menuScroll) main.querySelector(".menu")?.scrollTo(0, menuScroll);
    main.querySelectorAll("[data-expand]").forEach((el) =>
      el.addEventListener("click", () => {
        this._allUnfinished = !this._allUnfinished;
        this._renderMain();
      }));
    main.querySelectorAll("[data-tab]").forEach((el) =>
      el.addEventListener("click", () => { this._tab = el.dataset.tab; this._renderMain(); }));
    main.querySelectorAll("[data-open]").forEach((el) =>
      el.addEventListener("click", () => this._openDetail(el.dataset.open)));
    main.querySelectorAll("[data-next]").forEach((el) =>
      el.addEventListener("click", () => { el.disabled = true; this._advance(el.dataset.next); }));
    main.querySelector("#add-empty")?.addEventListener("click", () => this._openAdd());
    main.querySelector("#add-found")?.addEventListener("click", () =>
      this._openAdd({ type: "add", seq: 0, results: [], kind: "all", query: this._query.trim() }));
    if (focusKey) {
      const el = main.querySelector(`[data-key="${CSS.escape(focusKey)}"]`);
      el?.focus();
      if (el?.id === "menu-query") el.setSelectionRange(el.value.length, el.value.length);
    }
  }

  // Blendet nur aus, damit beim Tippen die Tastatur offen bleibt
  _searchMenu() {
    if (!this._$("#menu-query")) return;
    const wanted = plain(this._menuQuery.trim());
    const labels = [...this.shadowRoot.querySelectorAll(".menu label")];
    labels.forEach((el) => { el.hidden = !plain(el.textContent).includes(wanted); });
    this._$("#menu-none").hidden = labels.some((el) => !el.hidden);
  }

  _listsHtml() {
    const typed = this._data.titles.filter((t) => this._type === "all" || t.media_type === this._type);
    const menus = FILTERS.map((f) => {
      const options = [...new Set(typed.flatMap(f.of))]
        .map((value) => ({ value, name: f.key === "person" ? this._personName(value) : value }))
        .filter((o) => o.name)
        .sort((a, b) => (f.rank ? f.rank(a.name) - f.rank(b.name) : 0) || a.name.localeCompare(b.name, "de"));
      // Eine Auswahl kann mit dem letzten passenden Titel oder dem Wechsel der Art wegfallen
      this._filters[f.key] = new Set(options.map((o) => o.value).filter((v) => this._filters[f.key].has(v)));
      return options.length ? this._filterHtml(f, options) : "";
    }).join("");
    const visible = typed.filter((t) => FILTERS.every((f) => this._matches(f, t)));
    const shelf = this._sorted(visible.filter((t) => t.status === this._tab));
    return `
      <div class="chips">
        ${TYPES.map((t) => `<button class="chip ${t.key === this._type ? "active" : ""}" data-type="${t.key}" data-key="type-${t.key}" aria-pressed="${t.key === this._type}">${t.label}</button>`).join("")}
        ${menus}
        <label class="sort">Sortieren nach <select id="sort" data-key="sort">${SORTS.map((s) => `<option value="${s.key}" ${s.key === this._sort ? "selected" : ""}>${s.key === "default" && this._tab === "watched" ? "Gesehen am" : s.label}</option>`).join("")}</select></label>
      </div>
      <div class="tabs">
        ${LISTS.map((l) => `<button class="tab ${l.key === this._tab ? "active" : ""}" data-tab="${l.key}" data-key="tab-${l.key}" aria-pressed="${l.key === this._tab}">${l.label} (${visible.filter((t) => t.status === l.key).length})</button>`).join("")}
      </div>
      ${shelf.length ? `<div class="grid">${shelf.map((t) => this._tileHtml(t)).join("")}</div>` : this._emptyHtml()}`;
  }

  // Treffer aus allen Listen, unabhängig von den Filtern
  _foundHtml() {
    const words = plain(this._query).split(/\s+/).filter(Boolean);
    const found = this._data.titles
      .filter((t) => {
        const names = plain(`${t.title} ${t.original_title || ""}`);
        return words.every((word) => names.includes(word));
      })
      .sort(byTitle);
    return found.length
      ? `<div class="hint" role="status">${plural(found.length, "Treffer", "Treffer")} in deinen Listen</div>
        <div class="grid">${found.map((t) => this._tileHtml(t, true)).join("")}</div>`
      : `<div class="empty">„${esc(this._query.trim())}“ steht noch in keiner deiner Listen.<br><button id="add-found">Bei TMDB suchen</button></div>`;
  }

  _personName(id) {
    return this._data.people.find((p) => p.id === id)?.name;
  }

  _matches(filter, t) {
    const chosen = this._filters[filter.key];
    return !chosen.size || filter.of(t).some((value) => chosen.has(value));
  }

  _clearFilters() {
    Object.values(this._filters).forEach((chosen) => chosen.clear());
  }

  _filterHtml(f, options) {
    const chosen = options.filter((o) => this._filters[f.key].has(o.value)).map((o) => o.name);
    const open = this._menu === f.key;
    const label = chosen.length > 2 ? `${chosen.length} ${f.many}`
      : chosen.length ? (f.key === "person" ? `${f.all} ${chosen.join(" oder ")}` : chosen.join(", ")) : f.all;
    return `
      <div class="filter ${chosen.length ? "active" : ""}">
        <button class="chip" id="filter-${f.key}" data-filter="${f.key}" data-key="filter-${f.key}" aria-expanded="${open}">${esc(label)} ▾</button>
        ${open ? `<div class="menu" role="group" aria-label="${f.many}">
          ${f.search ? `<input type="search" id="menu-query" data-key="menu-query" placeholder="${f.search}" aria-label="${f.search}" autocomplete="off" value="${esc(this._menuQuery)}"><div class="sub" id="menu-none" role="status" hidden>Nichts gefunden</div>` : ""}
          ${options.map((o) => `<label><input type="checkbox" data-choice="${esc(o.value)}" data-key="${f.key}-${esc(o.value)}" ${this._filters[f.key].has(o.value) ? "checked" : ""}>${esc(o.name)}</label>`).join("")}
          ${chosen.length ? `<button class="flat" data-clear>Auswahl aufheben</button>` : ""}
        </div>` : ""}
      </div>`;
  }

  // Ohne neu zu zeichnen, damit der auslösende Tipp noch ankommt
  _closeMenu() {
    this._$(`#filter-${this._menu}`)?.setAttribute("aria-expanded", "false");
    this._menu = null;
    this._$(".menu")?.remove();
  }

  // Zwei gleich aussehende Blöcke: links nach Datum, rechts angefangene Serien
  _blocksHtml() {
    const recent = this._data.recent.slice(0, BLOCK_ROWS).map((id) => this._title(id));
    const unfinished = this._data.unfinished.map((id) => this._title(id)).filter((t) => !recent.includes(t));
    const all = this._allUnfinished;
    const blocks = [
      this._blockHtml("recent", "Zuletzt geschaut", recent, (t) =>
        [formatDate(t.last_seen), t.status === "watching" ? withName(progressText(t), t.episode_name) : TYPE_LABEL[t.media_type]]),
      this._blockHtml("unfinished", "Noch nicht zu Ende", all ? unfinished : unfinished.slice(0, BLOCK_ROWS), (t) => [remainingText(t), progressText(t)],
        unfinished.length > BLOCK_ROWS ? `<button class="flat" data-expand data-key="expand" aria-expanded="${all}">${all ? "Weniger anzeigen" : `Alle ${unfinished.length} anzeigen`}</button>` : ""),
    ].join("");
    return blocks && `<div class="blocks">${blocks}</div>`;
  }

  _blockHtml(key, heading, titles, hint, more = "") {
    if (!titles.length) return "";
    return `
      <section class="card block">
        <h2>${heading}</h2>
        ${titles.map((t) => `
          <div class="item">
            <button class="open" data-open="${esc(t.id)}" data-key="${key}-${esc(t.id)}">
              <div class="poster">${this._poster(t, "w154")}</div>
              <div class="info"><div class="ttl">${esc(t.title)}</div><div class="sub">${esc(hint(t).join(" · "))}</div></div>
            </button>
            ${key === "recent" && t.next_episode ? `<button data-next="${esc(t.id)}" data-key="${key}next-${esc(t.id)}" aria-label="Eine Folge weiter: ${ep(...t.next_episode)}" title="Eine Folge weiter: ${esc(withName(ep(...t.next_episode), t.next_episode_name))}"><ha-icon icon="mdi:check"></ha-icon></button>` : ""}
          </div>`).join("")}
        ${more}
      </section>`;
  }

  _tileHtml(t, showList = false) {
    const watching = t.status === "watching";
    const series = t.media_type === "tv";
    const together = t.companions.map((id) => this._personName(id)).filter(Boolean).join(", ");
    const lines = showList ? [LIST_LABEL[t.status]] : [];
    if (series && (watching || t.status === "dropped")) lines.push(withName(progressText(t), t.episode_name));
    if (["watching", "dropped"].includes(t.status) && t.last_seen) lines.push(`Gesehen am ${formatDate(t.last_seen)}`);
    if (watching && t.hint && !this._nextHint(t)) lines.push(HINTS[t.hint]);
    if (t.status === "watchlist" || (t.status === "dropped" && !series)) lines.push([TYPE_LABEL[t.media_type], t.year].filter(Boolean).join(" · "));
    if (t.status === "watched") lines.push(t.watched ? formatDate(t.watched) : "Ohne Datum");
    if (t.status !== "dropped" && this._nextHint(t)) lines.push(this._nextHint(t));
    return `
      <div class="tile">
        <button class="open" data-open="${esc(t.id)}" data-key="tile-${esc(t.id)}">
          <div class="poster">${this._poster(t)}
            ${t.status === "watched" && t.hint ? `<span class="tag new">${HINTS[t.hint]}</span>` : ""}
            ${together ? `<span class="together" role="img" title="Zusammen mit ${esc(together)}" aria-label="Zusammen mit ${esc(together)}"><ha-icon icon="mdi:account-multiple"></ha-icon></span>` : ""}
            ${t.status === "watched" ? `<span class="tag">${TYPE_LABEL[t.media_type]}</span>` : ""}
          </div>
          <div class="ttl">${esc(t.title)}</div>
          ${lines.map((l) => `<div class="sub">${esc(l)}</div>`).join("")}
          ${t.rating ? `<div class="stars" role="img" aria-label="${t.rating} von 5 Sternen">${stars(t.rating)}</div>` : ""}
        </button>
      </div>`;
  }

  _emptyHtml() {
    if (Object.values(this._filters).some((chosen) => chosen.size)) {
      return `<div class="empty">In dieser Liste passt nichts zu deinen Filtern.<br><button id="clear-all">Filter aufheben</button></div>`;
    }
    const text = this._tab === "watching"
      ? (this._type === "movie"
        ? "Filme wechseln direkt von der Merkliste zu „Gesehen“."
        : "Du schaust gerade keine Serie. Trage bei einer Serie die erste Folge ein, dann erscheint sie hier.")
      : this._tab === "dropped"
        ? "Hier stehen Serien und Filme, die du bewusst nicht weiterschauen willst."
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

  _showDialog(state, heading, inner, actions = "") {
    if (!this._dialog) this._returnFocus = this.shadowRoot.activeElement?.dataset?.key;
    this._dialog = state;
    const host = this._$("#dialog");
    this.shadowRoot.append(this._$("#snack"));
    host.innerHTML = `
      <div class="overlay">
        <div class="dialog" role="dialog" aria-modal="true" aria-label="${esc(heading)}" tabindex="-1">
          <h2>${esc(heading)}</h2>
          <button class="close" aria-label="Schließen" title="Schließen"><ha-icon icon="mdi:close"></ha-icon></button>
          <div class="body">${inner}</div>
          ${actions ? `<div class="footer"><div class="error" id="err" role="alert"></div><div class="actions">${actions}</div></div>` : ""}
        </div>
      </div>`;
    this._placeSnack();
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
    this.shadowRoot.append(this._$("#snack"));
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
        <div>Die Angaben zu Streaming-Anbietern liefert ${JUSTWATCH} über TMDB.</div>
      </div>`);
  }

  // ---------- Details ----------

  // Links Poster, Streaming-Anbieter und TMDB-Link, daneben Eckdaten, Beschreibung und die Felder
  _titleHtml(t, fields) {
    const meta = [
      TYPE_LABEL[t.media_type], t.year,
      t.seasons.length ? plural(t.seasons.length, "Staffel", "Staffeln") : "",
      t.runtime ? `${t.runtime} min` : "",
      t.genres.join(", "),
    ].filter(Boolean).join(" · ");
    return `
      <div class="detail">
        <div class="side">
          <div class="poster">${this._poster(t)}</div>
          ${this._providersHtml(t)}
          <a class="more" id="more" target="_blank" rel="noreferrer" hidden></a>
        </div>
        <div>
          <div class="sub">${esc(meta)}</div>
          ${t.series_status ? `<div class="sub" id="series-status">${[SERIES_STATUS[t.series_status], this._nextHint(t)].filter(Boolean).join(" · ")}</div>` : ""}
          ${votesText(t) ? `<div class="sub" id="votes">${votesText(t)}</div>` : ""}
          <div class="overview">${esc(t.overview)}</div>
          ${fields}
        </div>
      </div>`;
  }

  _providersHtml(t) {
    if (!t.providers?.length) return "";
    return `
      <div class="providers">
        ${t.providers.map((p) => `<span class="provider" title="${esc(p.name)}">${p.logo_path
          ? `<img src="https://image.tmdb.org/t/p/w92${esc(p.logo_path)}" alt="${esc(p.name)}" data-ph="${esc(p.name)}">`
          : `<span class="ph">${esc(p.name)}</span>`}</span>`).join("")}
        <span class="label">Daten von ${JUSTWATCH}</span>
      </div>`;
  }

  _listField(type) {
    return `<div class="field"><label for="status">Liste</label>
      <select id="status">${listsFor(type).map((l) => `<option value="${l.key}">${l.label}</option>`).join("")}</select></div>`;
  }

  _dateField(status) {
    return `<div class="field" id="watched-field"><label for="watched" id="watched-label">${dateLabel(status)}</label>
      <div class="row"><input type="date" id="watched" max="${today()}"><button class="flat" id="watched-today">Heute</button></div><div class="sub earlier" id="earlier" hidden></div></div>`;
  }

  // Ohne andere Personen mit eigenem Login entfällt das Feld
  _peopleField() {
    return this._data.people.length
      ? `<div class="field"><div class="lbl">Zusammen mit</div><div class="chips" id="people"></div></div>`
      : "";
  }

  _renderPeople(chosen, onChange) {
    const el = this._$("#people");
    if (!el) return;
    const focused = this.shadowRoot.activeElement?.dataset?.person;
    el.innerHTML = this._data.people.map((p) => {
      const on = chosen.includes(p.id);
      return `<button class="chip ${on ? "active" : ""}" data-person="${esc(p.id)}" aria-pressed="${on}">${on ? "✓ " : ""}${esc(p.name)}</button>`;
    }).join("");
    el.querySelectorAll("[data-person]").forEach((b) =>
      b.addEventListener("click", () => {
        const id = b.dataset.person;
        onChange(chosen.includes(id) ? chosen.filter((c) => c !== id) : [...chosen, id]);
      }));
    if (focused) el.querySelector(`[data-person="${CSS.escape(focused)}"]`)?.focus();
  }

  _tagsField() {
    return `<div class="field"><div class="lbl">Tags</div><div class="chips" id="tags"></div>
      <div class="row" id="tag-new" style="margin-top:8px" hidden><input type="text" id="tag-name" maxlength="40" placeholder="Neuer Tag" aria-label="Neuer Tag" autocomplete="off">
        <button class="flat" id="tag-add">Hinzufügen</button></div></div>`;
  }

  // Zum Vergeben antippen. Plus öffnet das Feld für einen neuen Tag, der Stift Umbenennen und Löschen.
  _renderTags(t) {
    const el = this._$("#tags");
    const mode = this._dialog.tagMode;
    const editing = mode === "edit";
    const focused = this.shadowRoot.activeElement?.dataset?.key;
    const all = this._data.tags;
    const tool = (key, icon, label) => {
      const text = mode === key ? "Fertig" : label;
      return `<button class="flat tool" data-tool="${key}" data-key="tool-${key}" aria-expanded="${mode === key}" aria-label="${text}" title="${text}"><ha-icon icon="mdi:${mode === key ? "check" : icon}"></ha-icon></button>`;
    };
    el.innerHTML = all.map((tag) => {
      const on = t.tags.includes(tag);
      return editing
        ? `<div class="row" style="width:100%"><input type="text" data-rename="${esc(tag)}" data-key="rename-${esc(tag)}" value="${esc(tag)}" maxlength="40" aria-label="${esc(tag)} umbenennen"><button class="danger" data-untag="${esc(tag)}" data-key="untag-${esc(tag)}" aria-label="${esc(tag)} löschen">Löschen</button></div>`
        : `<button class="chip ${on ? "active" : ""}" data-tag="${esc(tag)}" data-key="tag-${esc(tag)}" aria-pressed="${on}">${on ? "✓ " : ""}${esc(tag)}</button>`;
    }).join("") + `<span class="tools">${editing ? "" : tool("new", "plus", "Neuer Tag")}${all.length || editing ? tool("edit", "pencil-outline", "Tags bearbeiten") : ""}</span>`;
    this._$("#tag-new").hidden = mode !== "new";
    el.querySelectorAll("[data-tool]").forEach((b) => b.addEventListener("click", () => {
      this._dialog.tagMode = mode === b.dataset.tool ? null : b.dataset.tool;
      this._renderTags(this._title(t.id) || t);
      if (this._dialog.tagMode === "new") this._$("#tag-name").focus();
    }));
    el.querySelectorAll("[data-tag]").forEach((b) => b.addEventListener("click", () =>
      this._change("update", t.id, { [t.tags.includes(b.dataset.tag) ? "remove_tag" : "add_tag"]: b.dataset.tag })));
    el.querySelectorAll("[data-rename]").forEach((input) => {
      input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") input.blur(); });
      input.addEventListener("change", () => {
        const name = input.value.trim();
        if (name && name !== input.dataset.rename) this._changeTag("rename_tag", { tag: input.dataset.rename, name });
        else input.value = input.dataset.rename;
      });
    });
    el.querySelectorAll("[data-untag]").forEach((b) => b.addEventListener("click", () => {
      const tag = b.dataset.untag;
      const used = this._data.titles.filter((o) => o.tags.includes(tag)).length;
      if (used && !confirm(`Tag „${tag}“ löschen? Er verschwindet bei ${plural(used, "Titel", "Titeln")}. Die Titel selbst bleiben erhalten.`)) return;
      this._changeTag("delete_tag", { tag });
    }));
    if (focused) el.querySelector(`[data-key="${CSS.escape(focused)}"]`)?.focus();
  }

  async _changeTag(type, data) {
    this._$("#err").textContent = "";
    try {
      await this._ws(type, data);
    } catch (err) {
      const el = this._$("#err");
      if (el) el.textContent = err.message || String(err);
      this._refreshDetail();
    }
  }

  _notesField(notes = "") {
    return `<div class="field"><label for="notes">Notizen</label><textarea id="notes" maxlength="10000">${esc(notes)}</textarea></div>`;
  }

  _ratingField() {
    return `<div class="field"><div class="lbl">Bewertung</div><div class="starpick" id="stars"></div></div>`;
  }

  // Ein Tipp auf die aktuelle Bewertung entfernt sie
  _renderStars(rating, onPick) {
    const el = this._$("#stars");
    const focused = this.shadowRoot.activeElement?.dataset?.star;
    el.innerHTML = [1, 2, 3, 4, 5].map((n) =>
      `<button class="${n <= (rating || 0) ? "" : "off"}" data-star="${n}" aria-pressed="${n === rating}" aria-label="${plural(n, "Stern", "Sterne")}">★</button>`).join("");
    el.querySelectorAll("button").forEach((b) =>
      b.addEventListener("click", () => onPick(+b.dataset.star === rating ? 0 : +b.dataset.star)));
    if (focused) el.querySelector(`[data-star="${focused}"]`).focus();
  }

  _episodeRow({ seasons, season_names: names }, season, chosen, none = "Noch nicht begonnen") {
    const count = (seasons.find(([n]) => n === season) || [0, 0])[1];
    return `
      <div class="row">
        <select id="p-season" aria-label="Staffel">
          <option value="0">${none}</option>
          ${seasons.map(([n]) => `<option value="${n}" ${n === season ? "selected" : ""}>${esc(withName(`Staffel ${n}`, names?.[n]))}</option>`).join("")}
        </select>
        <select id="p-episode" aria-label="Folge" ${season ? "" : "hidden"}>
          ${chosen ? "" : `<option value="0" selected>Folge wählen</option>`}
          ${Array.from({ length: count }, (_, i) => `<option value="${i + 1}" ${i + 1 === chosen ? "selected" : ""}>Folge ${i + 1} von ${count}</option>`).join("")}
        </select>
      </div>`;
  }

  // Folgentitel nachträglich in die Auswahl schreiben, ohne sie neu aufzubauen
  async _fillNames(t, season) {
    if (!season) return;
    const key = `${t.tmdb_id}/${season}`;
    if (!this._names.has(key)) this._names.set(key, this._ws("season", { tmdb_id: t.tmdb_id, season }));
    const state = this._dialog;
    let names;
    try {
      ({ names } = await this._names.get(key));
    } catch {
      this._names.delete(key); // Es geht auch ohne, beim nächsten Öffnen neu versuchen
      return;
    }
    if (this._dialog !== state || +this._$("#p-season")?.value !== season) return;
    this._$("#p-episode").querySelectorAll("option").forEach((o) => {
      const name = names[+o.value - 1];
      if (name) o.textContent = `Folge ${o.value}: ${name}`;
    });
  }

  _openDetail(id) {
    const t = this._title(id);
    if (!t) return;
    const whole = `
      ${this._listField(t.media_type)}
      ${this._peopleField()}
      ${this._ratingField()}
      ${this._tagsField()}
      ${this._notesField(t.notes)}
      ${this._dateField(t.status)}`;
    const dlg = this._showDialog({ type: "detail", id }, t.title, `
      ${this._titleHtml(t, t.media_type === "tv"
        ? `<div class="section"><h3>Ganze Serie</h3>${whole}</div>
           <div class="section"><h3>Fortschritt</h3><div id="progress"></div></div>`
        : whole)}`,
      `<button class="danger" id="delete">Löschen</button><button id="done">Fertig</button>`);
    dlg.querySelector("#status").addEventListener("change", (ev) => this._change("update", id, { status: ev.target.value }));
    dlg.querySelector("#watched").addEventListener("change", (ev) => this._change("update", id, { watched: ev.target.value }));
    dlg.querySelector("#watched-today").addEventListener("click", () => {
      const { status, watched } = this._title(id);
      // Ein älteres Datum bleibt als frühere Sichtung gespeichert
      this._change("update", id, status === "watched" && watched && watched !== today() ? { watched_again: true } : { watched: today() });
    });
    dlg.querySelector("#notes").addEventListener("blur", () => this._saveNotes());
    const tagName = dlg.querySelector("#tag-name");
    const addTag = async () => {
      const name = tagName.value.trim();
      if (!name || !await this._change("update", id, { add_tag: name }) || this._dialog?.id !== id) return;
      tagName.value = "";
      this._dialog.tagMode = null;
      this._renderTags(this._title(id));
      this._$('[data-tool="new"]').focus();
    };
    tagName.addEventListener("keydown", (ev) => { if (ev.key === "Enter") addTag(); });
    dlg.querySelector("#tag-add").addEventListener("click", addTag);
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
    const done = t.status === "watched";
    this._$("#watched-field").hidden = t.status === "watchlist";
    this._$("#watched-label").textContent = dateLabel(t.status);
    watched.max = today();
    if (this.shadowRoot.activeElement !== watched) watched.value = t.last_seen || "";
    this._$("#watched-today").textContent = done && t.watched && t.watched !== today() ? "Heute nochmal" : "Heute";
    const earlier = this._$("#earlier");
    earlier.hidden = !t.earlier.length;
    earlier.innerHTML = `Früher gesehen: ${t.earlier.map((day) =>
      `<span>${formatDate(day)}<button data-earlier="${esc(day)}" aria-label="${formatDate(day)} löschen" title="Löschen">✕</button></span>`).join("")}`;
    earlier.querySelectorAll("[data-earlier]").forEach((b) =>
      b.addEventListener("click", () => this._change("update", t.id, { remove_earlier: b.dataset.earlier })));
    this._renderPeople(t.companions, (companions) => this._change("update", t.id, { companions }));

    const focusId = this.shadowRoot.activeElement?.id;
    this._renderStars(t.rating, (rating) => this._change("update", t.id, { rating }));
    this._renderTags(t);
    if (t.media_type !== "tv") return;
    const more = this._$("#more");
    more.hidden = false;
    more.href = tmdbUrl(t);
    more.textContent = `Mehr auf TMDB${t.season ? ` zu ${ep(t.season, t.episode)}` : ""}`;
    this._renderProgress(t, t.season || 0, focusId);
  }

  // Die Staffel wird erst mit der gewählten Folge gespeichert.
  _renderProgress(t, season, focusId) {
    const box = this._$("#progress");
    if (!t.seasons.length) {
      box.innerHTML = `<div class="sub">TMDB kennt noch keine Folgen.</div>`;
      return;
    }
    box.innerHTML = `
      ${this._episodeRow(t, season, season === t.season ? t.episode : 0)}
      ${t.episode_name && season === t.season ? `<div class="sub ep" style="margin-top:8px">${esc(`${ep(t.season, t.episode)} · ${t.episode_name}`)}</div>` : ""}
      ${t.next_episode ? `<button id="p-next">Eine Folge weiter: ${ep(...t.next_episode)}</button>` : ""}
      ${t.hint ? `<div class="sub" style="margin-top:8px">${HINTS[t.hint]}</div>` : ""}`;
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
      this._advance(t.id);
    });
    this._fillNames(t, season);
    if (focusId?.startsWith("p-")) box.querySelector(`#${focusId}`)?.focus();
  }

  // ---------- Hinzufügen ----------

  // `previous` stellt die Suche nach „Zurück“ wieder her.
  _openAdd(previous) {
    const state = previous || { type: "add", seq: 0, results: [], kind: "all", query: "" };
    const dlg = this._showDialog(state, "Serie oder Film hinzufügen", `
      <input type="search" id="query" placeholder="Titel suchen" aria-label="Titel suchen" autocomplete="off" maxlength="200" value="${esc(state.query)}">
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

    const renderResults = () => {
      resultsEl.innerHTML = state.results.map((r, i) => {
        const have = this._existing(r);
        const other = r.original_title && r.original_title !== r.title ? ` · ${r.original_title}` : "";
        return `
          <button class="result" data-result="${i}">
            <div class="poster">${this._poster(r, "w154")}</div>
            <div class="info">
              <div class="ttl">${esc(r.title)}</div>
              <div class="sub">${esc([TYPE_LABEL[r.media_type], r.year].filter(Boolean).join(" · ") + other)}</div>
              ${r.genres.length ? `<div class="sub">${esc(r.genres.join(", "))}</div>` : ""}
              ${votesText(r) ? `<div class="sub">${votesText(r)}</div>` : ""}
              ${r.overview ? `<div class="sub about-it">${esc(r.overview)}</div>` : ""}
            </div>
            ${have ? `<div class="have">✓ ${LIST_LABEL[have.status]}</div>` : ""}
          </button>`;
      }).join("");
      resultsEl.querySelectorAll("[data-result]").forEach((el) =>
        el.addEventListener("click", () => {
          const r = state.results[+el.dataset.result];
          const have = this._existing(r);
          if (have) this._openDetail(have.id);
          else this._openDraft(r, state);
        }));
    };
    const showCount = () => {
      hint.textContent = state.results.length
        ? `${plural(state.results.length, "Treffer", "Treffer")}. Tippe einen an, um ihn hinzuzufügen.`
        : "Nichts gefunden. Versuche es mit dem Originaltitel.";
    };
    if (state.results.length) {
      renderResults();
      showCount();
    }
    query.focus();

    const search = async () => {
      const text = query.value.trim();
      state.query = text;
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
        showCount();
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
    if (state.query && !state.results.length) search();
  }

  _existing(r) {
    return this._data.titles.find((t) => t.media_type === r.media_type && t.tmdb_id === r.tmdb_id);
  }

  // Dialog zu einem Suchtreffer. Gespeichert wird erst mit „Hinzufügen“.
  async _openDraft(result, search) {
    const state = { type: "draft", status: "watchlist", season: 0, episode: 0, rating: 0, watched: "", notes: "", companions: [] };
    const back = () => this._openAdd(search);
    const actions = `<button class="flat" id="back">Zurück zur Suche</button><button id="save" disabled>Hinzufügen</button>`;
    this._showDialog(state, result.title, `<div class="hint" id="loading" role="status">Wird geladen …</div>`, actions);
    this._$("#back").addEventListener("click", back);
    let t;
    try {
      ({ title: t } = await this._ws("details", { tmdb_id: result.tmdb_id, media_type: result.media_type }));
    } catch (err) {
      if (this._dialog !== state) return;
      this._$("#loading").hidden = true;
      this._$("#err").textContent = err.message || String(err);
      return;
    }
    if (this._dialog !== state) return;
    const dlg = this._showDialog(state, t.title, `
      ${this._titleHtml(t, `${this._listField(t.media_type)}<div id="extra"></div>${this._peopleField()}`)}`, actions);
    const extra = dlg.querySelector("#extra");
    const errEl = dlg.querySelector("#err");
    const save = dlg.querySelector("#save");
    save.disabled = false;
    dlg.querySelector("#back").addEventListener("click", back);

    const renderEpisodes = () => {
      extra.querySelector("#episodes").innerHTML = `<div class="field"><div class="lbl">Zuletzt gesehene Folge</div>${t.seasons.length
        ? this._episodeRow(t, state.season, state.episode, state.status === "watched" ? "Komplett gesehen" : undefined)
        : `<div class="sub">TMDB kennt noch keine Folgen.</div>`}</div>`;
      this._fillNames(t, state.season);
      extra.querySelector("#p-season")?.addEventListener("change", (ev) => {
        state.season = +ev.target.value;
        state.episode = 0;
        renderEpisodes();
        extra.querySelector(state.season ? "#p-episode" : "#p-season").focus();
      });
      extra.querySelector("#p-episode")?.addEventListener("change", (ev) => { state.episode = +ev.target.value; errEl.textContent = ""; });
    };
    const renderRating = () => this._renderStars(state.rating, (rating) => { state.rating = rating; renderRating(); });
    const renderPeople = () =>
      this._renderPeople(state.companions, (companions) => { state.companions = companions; renderPeople(); });
    renderPeople();
    const renderExtra = () => {
      errEl.textContent = "";
      extra.innerHTML = "";
      if (state.status === "watchlist") return;
      extra.innerHTML = `<div id="episodes"></div>${this._ratingField()}${this._dateField(state.status)}${this._notesField(state.notes)}`;
      if (t.media_type === "tv") renderEpisodes();
      renderRating();
      extra.querySelector("#notes").addEventListener("input", (ev) => { state.notes = ev.target.value; });
      const date = extra.querySelector("#watched");
      date.value = state.watched;
      date.addEventListener("change", () => { state.watched = date.value; });
      extra.querySelector("#watched-today").addEventListener("click", () => { date.value = state.watched = today(); });
    };
    dlg.querySelector("#status").value = state.status;
    dlg.querySelector("#status").addEventListener("change", (ev) => {
      state.status = ev.target.value;
      if (state.status === "watched") state.season = state.episode = 0; // „Komplett gesehen“ ist voreingestellt
      renderExtra();
    });

    save.addEventListener("click", async () => {
      const data = { tmdb_id: t.tmdb_id, media_type: t.media_type, status: state.status, companions: state.companions };
      if (state.status !== "watchlist" && state.season) {
        if (!state.episode) {
          errEl.textContent = "Wähle noch die Folge aus.";
          extra.querySelector("#p-episode").focus();
          return;
        }
        Object.assign(data, { season: state.season, episode: state.episode });
      }
      if (state.status !== "watchlist") Object.assign(data, { rating: state.rating, notes: state.notes });
      if (state.status !== "watchlist") data.watched = state.watched;
      errEl.textContent = "";
      save.disabled = true;
      try {
        const { title } = await this._ws("add", data);
        // Die Liste zeigen, in der der Titel jetzt steht
        this._view = "lists";
        this._query = "";
        this._tab = title.status;
        if (this._type !== title.media_type) this._type = "all";
        if (!FILTERS.every((f) => this._matches(f, title))) this._clearFilters();
        this._renderMain();
        if (this._dialog === state) this._closeDialog();
      } catch (err) {
        if (this._dialog !== state) return;
        errEl.textContent = err.message || String(err);
        save.disabled = false;
      }
    });
  }

  // ---------- Statistik ----------

  _renderStats(main) {
    // Ein Titel zählt in jedem Jahr, in dem er zu Ende gesehen wurde, auch wenn er gerade wieder läuft
    const watched = this._data.titles.filter((t) => t.status === "watched" || t.finished.length);
    const inYear = (t, year) => t.finished.filter((day) => +day.slice(0, 4) === year);
    const years = [...new Set(watched.flatMap((t) => t.finished.map((day) => +day.slice(0, 4))))].sort((a, b) => b - a);
    if (this._year !== "all" && !years.includes(this._year)) this._year = years[0] || "all";
    const all = this._year === "all";
    const scope = watched.filter((t) => all || inYear(t, this._year).length);
    const undated = scope.filter((t) => !t.finished.length).length;
    const count = (type) => scope.filter((t) => t.media_type === type).length;
    const rated = scope.filter((t) => t.rating);
    const average = rated.reduce((n, t) => n + t.rating, 0) / rated.length;

    const labels = all ? [...years].reverse() : MONTHS;
    const values = labels.map((label, i) =>
      scope.filter((t) => (all
        ? inYear(t, label).length
        : +(inYear(t, this._year).at(-1) || "").slice(5, 7) === i + 1)).length);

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
