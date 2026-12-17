/* Notification Subscription admin panel.
 *
 * Plain web component without build step. It uses Home Assistant's own elements (ha-form, ha-selector,
 * ha-switch, ha-icon-button, ha-button, ...) so it looks and behaves like the built-in settings pages.
 * Navigation: overview page -> sub pages -> full-page editors (mobile first, no dialogs).
 */

// Translations: frontend/i18n/<lang>.json (English is the fallback).
const I18N_BASE = new URL("./i18n/", import.meta.url);

const SECTIONS = [
  { page: "subscriptions", icon: "mdi:bell-check", color: "#4caf50", title: "Subscriptions", text: "Categories, persons and devices: who receives what" },
  { page: "actions", icon: "mdi:gesture-tap-button", color: "#00bcd4", title: "Actions", text: "Buttons in notifications and what they do" },
  { page: "profiles", icon: "mdi:tune-variant", color: "#9c27b0", title: "Device profiles", text: "Supported options, target fields and defaults per device type" },
  { page: "nprofiles", icon: "mdi:bell-badge", color: "#f44336", title: "Notification profiles", text: "Option sets like 'Critical', implemented per device profile" },
  { page: "proxies", icon: "mdi:transit-connection-variant", color: "#3f51b5", title: "Proxies", text: "Notify services for other integrations, passed on to a Home Assistant action" },
  { page: "history", icon: "mdi:history", color: "#607d8b", title: "History", text: "Sent notifications and their deliveries" },
  { page: "settings", icon: "mdi:cog", color: "#795548", title: "Settings", text: "Logging and history size" },
];

const CSS = `
:host{display:block;background:var(--primary-background-color);color:var(--primary-text-color);min-height:100vh;
  font-family:var(--ha-font-family-body,Roboto,sans-serif);-webkit-font-smoothing:antialiased}
.toolbar{position:sticky;top:0;z-index:4;display:flex;align-items:center;gap:4px;height:var(--header-height,56px);
  padding:0 4px;box-sizing:border-box;background:var(--app-header-background-color,var(--primary-color));
  color:var(--app-header-text-color,#fff);border-bottom:var(--app-header-border-bottom,none)}
.toolbar .title{flex:1;font-size:20px;margin-left:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.toolbar ha-menu-button,.toolbar ha-icon-button,.toolbar ha-icon-button-arrow-prev{color:inherit}
.content{max-width:1000px;margin:0 auto;padding:16px 16px 96px;box-sizing:border-box}
:host([narrow]) .content{padding:8px 8px 96px}
ha-card{display:block;margin-bottom:16px;overflow:hidden}
.card-head{padding:16px 16px 4px;font-size:16px;font-weight:500}
.intro{color:var(--secondary-text-color);margin:4px 8px 16px;line-height:1.4}
.row{display:flex;align-items:center;gap:12px;min-height:64px;padding:4px 4px 4px 16px;border-top:1px solid var(--divider-color);box-sizing:border-box}
.row:first-child{border-top:none}
.row.link{cursor:pointer}.row.link:hover{background:var(--secondary-background-color)}
.row .main{flex:1;min-width:0}
.row .primary{font-size:16px;overflow:hidden;text-overflow:ellipsis}
.row .secondary{font-size:14px;color:var(--secondary-text-color);overflow:hidden;text-overflow:ellipsis}
.row > ha-icon,.row > .badge{flex:none}
.row > ha-icon{color:var(--state-icon-color,var(--secondary-text-color))}
.badge{width:40px;height:40px;border-radius:50%;display:flex;align-items:center;justify-content:center;color:#fff}
.chevron{color:var(--secondary-text-color);margin-right:12px}
.chip{display:inline-block;border-radius:12px;padding:2px 10px;font-size:12px;margin:2px 4px 2px 0;background:var(--secondary-background-color);color:var(--primary-text-color)}
button.chip{border:none;font:inherit;font-size:12px;cursor:pointer;min-height:32px;display:inline-flex;align-items:center;gap:4px;vertical-align:middle}
button.chip ha-icon{--mdc-icon-size:16px}
.chip.np{background:var(--warning-color,#ffa600);color:#fff}
.card-head ha-icon{--mdc-icon-size:20px;vertical-align:-3px;margin-right:4px;color:var(--secondary-text-color)}
.chip.sent{background:var(--success-color,#43a047);color:#fff}.chip.failed{background:var(--error-color,#db4437);color:#fff}
.tap{display:flex;gap:8px;align-items:flex-start;margin-top:6px;font-size:14px;color:var(--secondary-text-color)}
.tap ha-icon{--mdc-icon-size:18px;flex:none}
.tap.failed ha-icon,.tap.rejected ha-icon{color:var(--error-color,#db4437)}.tap.ok ha-icon{color:var(--success-color,#43a047)}
.form{padding:8px 16px 16px}
.opt{border-top:1px solid var(--divider-color);padding:8px 4px 8px 16px}
.opt-head{display:flex;align-items:center;gap:8px;min-height:48px}
.opt-head .name{flex:1;font-size:15px}
.opt-help{font-size:14px;color:var(--secondary-text-color);margin:0 12px 8px 0;line-height:1.4}
.opt-head ha-icon-button{color:var(--secondary-text-color)}
ha-expansion-panel{display:block;border-top:1px solid var(--divider-color);--expansion-panel-content-padding:0}
ha-expansion-panel .count{color:var(--secondary-text-color);font-size:14px;margin-left:8px}
ha-expansion-panel .opt:first-child{border-top:none}
.opt-body{display:grid;grid-template-columns:1fr 1fr;gap:8px;padding:0 12px 8px 0}
:host([narrow]) .opt-body{grid-template-columns:1fr}
.opt-value{padding:0 12px 8px 0}
.add{padding:8px 16px 16px}
.matrix{overflow-x:auto;-webkit-overflow-scrolling:touch}
.matrix table{width:auto;min-width:100%}
.matrix td:first-child{min-width:7em;max-width:12em}
.matrix th:not(:first-child),.matrix td:not(:first-child){min-width:48px}
.matrix-actions{display:flex;justify-content:space-between;gap:8px;padding:8px 8px 12px}
.matrix .cat{display:inline-flex;align-items:center;gap:8px;min-height:48px;cursor:pointer;color:var(--primary-color)}
.matrix th .avatar{cursor:pointer}
table{border-collapse:collapse;width:100%}
th,td{padding:8px;text-align:center;border-top:1px solid var(--divider-color);font-weight:normal}
th:first-child,td:first-child{text-align:left;position:sticky;left:0;background:var(--card-background-color,#fff);z-index:1}
.fab{position:fixed;right:calc(16px + env(safe-area-inset-right));bottom:calc(16px + env(safe-area-inset-bottom));z-index:3;
  --ha-button-box-shadow:var(--ha-box-shadow-l,0 4px 12px rgba(0,0,0,.3))}
.empty{padding:16px;color:var(--secondary-text-color)}
.avatar{width:40px;height:40px;border-radius:50%;object-fit:cover;display:inline-flex;align-items:center;justify-content:center;vertical-align:middle}
.avatar.initials{background:var(--light-primary-color,#bbdefb);color:var(--text-light-primary-color,var(--primary-text-color));font-size:16px}
.avatar.icon{background:var(--secondary-background-color);color:var(--state-icon-color,var(--secondary-text-color))}
ha-alert{display:block;margin-bottom:16px}
`;

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const LISTS = { category: "subscriptions", profile: "profiles", device: "subscriptions", notification_profile: "nprofiles", action: "actions", proxy: "proxies" };
const NONE = "_none"; // select value for "nothing chosen" (ha-select cannot show an empty value with a label)
const GROUP_NAMES = {
  content: "Content", actions: "Actions", delivery: "Delivery", behaviour: "Behaviour", appearance: "Appearance",
  sound: "Sound", speech: "Speech", time: "Time", progress: "Progress", car: "Android Auto",
};
const clone = (o) => JSON.parse(JSON.stringify(o));

class NotificationSubscriptionPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._path = [];
    this._help = new Set();
    this._open = new Set();
    this.error = "";
    this.notice = "";
    const root = this.shadowRoot;
    root.addEventListener("click", (ev) => this._onClick(ev));
    root.addEventListener("change", (ev) => this._onChange(ev));
    root.addEventListener("value-changed", (ev) => this._onValue(ev));
    root.addEventListener("expanded-changed", (ev) => {
      const g = ev.target?.dataset?.group;
      if (g) ev.detail.expanded ? this._open.add(g) : this._open.delete(g);
    });
  }

  // ---- Home Assistant panel properties ------------------------------------------------
  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._load();
    else this.shadowRoot.querySelectorAll("ha-form,ha-selector,ha-menu-button").forEach((el) => { el.hass = hass; });
  }
  set narrow(v) { this._narrow = v; this.toggleAttribute("narrow", !!v); }
  set panel(v) { this._panel = v; }
  set route(route) {
    this._route = route;
    const path = (route?.path || "").split("/").filter(Boolean);
    if (path.join("/") !== this._path.join("/")) {
      this._path = path;
      this.error = "";
      this.notice = "";
      this._draft = null;
      this._help.clear();
      if (this.s) this._render();
      // A new page starts at the top, not at the previous page's scroll position.
      this.scrollIntoView({ block: "start" });
    }
  }

  get lang() { return (this._hass?.language || "en").startsWith("de") ? "de" : "en"; }
  t(s) { return this.i18n?.ui?.[s] || s; }
  optName(key) { return this.i18n?.options?.[key]?.name || this.param(key).name; }
  optHelp(key) { return this.i18n?.options?.[key]?.help || this.param(key).help; }

  async _loadI18n() {
    try {
      const url = new URL(`${this.lang}.json`, I18N_BASE);
      url.search = new URL(import.meta.url).search; // same cache buster as the script
      const res = await fetch(url);
      this.i18n = res.ok ? await res.json() : {};
    } catch (err) {
      this.i18n = {};
    }
  }

  async ws(type, extra = {}) {
    return this._hass.callWS({ type: `notification_subscription/${type}`, ...extra });
  }

  async _load() {
    if (!this.i18n) await this._loadI18n();
    try {
      this.s = await this.ws("get_state");
    } catch (err) {
      this.error = err?.message || String(err);
    }
    this._render();
  }

  async _run(fn) {
    try {
      this.error = "";
      await fn();
    } catch (err) {
      this.error = err?.message || String(err);
    }
    await this._load();
  }

  navigate(path, replace = false) {
    const prefix = this._route?.prefix || "/notification-subscription";
    const url = `${prefix}${path ? `/${path}` : ""}`;
    if (!this._route) return (this.route = { prefix, path: `/${path}` });
    history[replace ? "replaceState" : "pushState"](null, "", url);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace } }));
  }

  // ---- lookups ------------------------------------------------------------------------
  param(key) { return this.s.meta.params.find((p) => p.key === key); }
  byId(list, id) { return this.s[list].find((x) => x.id === id); }
  personName(id) { return this.s.meta.persons.find((p) => p.id === id)?.name || id; }
  sortKeys(keys) { return [...keys].sort((a, b) => this.optName(a).localeCompare(this.optName(b), this.lang)); }
  sub(cid, s) {
    return this.s.subscriptions.find((q) => q.category_id === cid && q.subscriber_type === s.type && q.subscriber_id === s.id);
  }
  /** Date and time in the logged-in user's format (Profile > Language, date/time format and time zone). */
  formatDateTime(value) {
    const date = new Date(value);
    const loc = this._hass?.locale || {};
    const lang = loc.language || this._hass?.language;
    const timeZone = loc.time_zone === "server" ? this._hass?.config?.time_zone : undefined;
    const dateLocale = loc.date_format === "system" ? undefined : lang;
    const timeLocale = loc.time_format === "system" ? undefined : lang;
    const hour12 = loc.time_format === "12" ? true : loc.time_format === "24" ? false : undefined;
    const time = new Intl.DateTimeFormat(timeLocale, { hour: "numeric", minute: "2-digit", hour12, timeZone }).format(date);
    const numeric = new Intl.DateTimeFormat(dateLocale, { year: "numeric", month: "2-digit", day: "2-digit", timeZone });
    const order = { DMY: ["day", "month", "year"], MDY: ["month", "day", "year"], YMD: ["year", "month", "day"] }[loc.date_format];
    let day = numeric.format(date);
    if (order) {
      const parts = numeric.formatToParts(date);
      const part = Object.fromEntries(parts.map((x) => [x.type, x.value]));
      const sep = parts.find((x) => x.type === "literal")?.value || "/";
      day = order.map((k) => part[k]).join(sep);
    }
    return `${day}, ${time}`;
  }

  fmt(v) {
    if (Array.isArray(v)) return v.map((a) => this.byId("actions", a)?.name || a).join(", ");
    return v === true ? this.t("on") : v === false ? this.t("off") : v;
  }
  chips(values) {
    return this.sortKeys(Object.keys(values)).map((k) => `<span class="chip">${esc(this.optName(k))}: ${esc(this.fmt(values[k]))}</span>`).join("");
  }

  // ---- rendering helpers --------------------------------------------------------------
  /** Properties for ha-* elements are assigned after innerHTML is set. */
  bind(props) {
    this._binds.push(props);
    return `data-bind="${this._binds.length - 1}"`;
  }

  icon(icon) { return `<ha-icon icon="${esc(icon)}"></ha-icon>`; }

  iconButton(icon, label, attrs) {
    return `<ha-icon-button label="${esc(this.t(label))}" title="${esc(this.t(label))}" ${attrs}>${this.icon(icon)}</ha-icon-button>`;
  }

  selector(selector, value, attrs, label = "") {
    return `<ha-selector ${attrs} ${this.bind({ hass: this._hass, selector, value, label, required: false })}></ha-selector>`;
  }

  /** Selector for one option value. For profile defaults (allowUnset) booleans and selects get an empty choice. */
  optSelector(p, allowUnset = false) {
    if (p.type === "bool" && !allowUnset) return { boolean: {} };
    if (p.type === "bool") return { select: { mode: "dropdown", options: [{ value: "", label: "–" }, { value: "true", label: this.t("on") }, { value: "false", label: this.t("off") }] } };
    if (p.type === "select") return { select: { mode: "dropdown", options: [...(allowUnset ? [{ value: "", label: "–" }] : []), ...p.options.map((o) => ({ value: o, label: o }))] } };
    if (p.type === "actions") return { select: { mode: "dropdown", multiple: true, reorder: true, options: this.s.actions.map((a) => ({ value: a.id, label: a.name })) } };
    if (p.key === "icon") return { icon: {} };
    if (p.type === "number") return { number: { mode: "box", min: p.min ?? undefined, max: p.max ?? undefined, step: p.step ?? undefined, unit_of_measurement: p.unit || undefined } };
    return { text: {} };
  }

  form(schema, data, attrs) {
    return `<ha-form ${attrs} ${this.bind({
      hass: this._hass, schema, data,
      computeLabel: (s) => this.t(s.label || s.name),
      computeHelper: (s) => (s.helper ? this.t(s.helper) : undefined),
    })}></ha-form>`;
  }

  toolbar(title, { back = null, actions = "" } = {}) {
    const lead = back !== null
      ? `<ha-icon-button-arrow-prev data-act="nav" data-path="${esc(back)}"></ha-icon-button-arrow-prev>`
      : `<ha-menu-button ${this.bind({ hass: this._hass, narrow: this._narrow })}></ha-menu-button>`;
    return `<div class="toolbar">${lead}<div class="title">${esc(title)}</div>${actions}</div>`;
  }

  /** Primary button at the bottom right, like the settings pages. */
  fab(label, icon, attrs) {
    return `<div class="fab"><ha-button size="l" ${attrs}><ha-icon slot="start" icon="${icon}"></ha-icon>${esc(this.t(label))}</ha-button></div>`;
  }

  // ---- render -------------------------------------------------------------------------
  _render() {
    this._binds = [];
    let html;
    if (!this.s) {
      html = this.toolbar("Notification Subscription") + `<div class="content">${this.error ? `<ha-alert alert-type="error">${esc(this.error)}</ha-alert>` : ""}</div>`;
    } else {
      const [page, id, sub] = this._path;
      const fn = {
        categories: () => (id ? (sub === "test" ? this.pageTest(id) : this.pageCategory(id)) : this.pageSubscriptions()),
        actions: () => (id ? this.pageAction(id) : this.pageActions()),
        subscriptions: () => this.pageSubscriptions(),
        devices: () => (id ? this.pageDevice(id) : this.pageSubscriptions()),
        persons: () => this.pagePerson(id),
        profiles: () => (id ? this.pageProfile(id) : this.pageProfiles()),
        nprofiles: () => (id ? this.pageNotificationProfile(id) : this.pageNotificationProfiles()),
        proxies: () => (id ? this.pageProxy(id) : this.pageProxies()),
        history: () => this.pageHistory(),
        settings: () => this.pageSettings(),
      }[page] || (() => this.pageOverview());
      html = fn();
    }
    this.shadowRoot.innerHTML = `<style>${CSS}</style>${html}`;
    this.shadowRoot.querySelectorAll("[data-bind]").forEach((el) => Object.assign(el, this._binds[Number(el.dataset.bind)]));
  }

  alerts() {
    return (this.error ? `<ha-alert alert-type="error">${esc(this.error)}</ha-alert>` : "")
      + (this.notice ? `<ha-alert alert-type="success">${esc(this.notice)}</ha-alert>` : "");
  }

  page(title, body, opts = {}) {
    return this.toolbar(title, opts) + `<div class="content">${this.alerts()}${body}</div>${opts.fab || ""}`;
  }

  pageOverview() {
    const rows = SECTIONS.map((s) => `<div class="row link" data-act="nav" data-path="${s.page}">
      <div class="badge" style="background:${s.color}">${this.icon(s.icon)}</div>
      <div class="main"><div class="primary">${esc(this.t(s.title))}</div><div class="secondary">${esc(this.t(s.text))}</div></div>
      <ha-icon class="chevron" icon="mdi:chevron-right"></ha-icon></div>`).join("");
    return this.page("Notification Subscription", `<ha-card>${rows}</ha-card>`);
  }

  /** A navigation row. primary/secondary are plain text (escaped here); chips/actions are HTML built by helpers. */
  listRow({ icon, primary, secondary = "", chips = "", path, actions = "" }) {
    return `<div class="row link" data-act="nav" data-path="${esc(path)}">${this.icon(icon)}
      <div class="main"><div class="primary">${esc(primary)}</div><div class="secondary">${esc(secondary)}${chips ? `<div>${chips}</div>` : ""}</div></div>${actions}</div>`;
  }

  /** Draft for the editor on the current path (kept while typing, rebuilt when the path changes). */
  draft(build) {
    const key = this._path.join("/");
    if (this._draftKey !== key || !this._draft) {
      this._draftKey = key;
      this._draft = clone(build());
    }
    return this._draft;
  }

  editorActions(kind, id) {
    return id === "new" ? "" : this.iconButton("mdi:delete", "Delete", `data-act="del" data-kind="${kind}" data-id="${esc(id)}"`);
  }

  pageCategory(id) {
    const c = this.draft(() => {
      if (id !== "new") return clone(this.byId("categories", id));
      const copy = this._copy;
      this._copy = null;
      return copy || { name: "", icon: "mdi:bell", overrides: {} };
    });
    const schema = [
      { name: "name", label: "Name", required: true, selector: { text: {} } },
      { name: "icon", label: "Icon", selector: { icon: {} } },
    ];
    const body = `<ha-card><div class="form">${this.form(schema, c, 'data-form="main"')}</div></ha-card>
      <ha-card><div class="card-head">${this.t("Overrides")}</div>
      <div class="intro" style="margin:0 16px 8px">${this.t("Overrides apply to every device whose profile supports the option. Order: device profile < category < notification profiles < call.")}</div>
      ${this.groupedBag("overrides", c.overrides, this.s.meta.params.map((p) => p.key).filter((k) => k !== "actions"))}</ha-card>`;
    return this.page(id === "new" ? this.t("New category") : c.name, body,
      { back: "subscriptions", actions: (id === "new" ? "" : this.iconButton("mdi:send", "Send test message", `data-act="nav" data-path="categories/${esc(id)}/test"`)
          + this.iconButton("mdi:content-copy", "Duplicate", `data-act="dup" data-id="${esc(id)}"`)) + this.editorActions("category", id), fab: this.fab("Save", "mdi:content-save", 'data-act="save" data-kind="category"') });
  }

  /** Editor for a set of option values (category overrides, notification profile implementations), sorted alphabetically. */
  /** Option values in collapsible groups: the switch turns an option on (overrides / is sent) or off. */
  groupedBag(bag, values, allowed) {
    return Object.keys(GROUP_NAMES).map((g) => {
      const keys = this.sortKeys(this.s.meta.params.filter((p) => p.group === g && allowed.includes(p.key)).map((p) => p.key));
      if (!keys.length) return "";
      const open = `${bag}:${g}`;
      const rows = keys.map((k) => {
        const p = this.param(k);
        const on = k in values;
        return `<div class="opt"><div class="opt-head"><ha-switch data-bag="${bag}" data-toggle="${k}" ${on ? "checked" : ""}></ha-switch>
          <span class="name">${esc(this.optName(k))}${p.unit ? ` (${p.unit})` : ""}</span>${this.helpButton(`${bag}:${k}`)}</div>
          ${this.helpText(`${bag}:${k}`, k)}
          ${on ? `<div class="opt-body">${this.selector(this.optSelector(p), values[k], `data-bag="${bag}" data-key="${k}"`, this.t("Value"))}</div>` : ""}</div>`;
      }).join("");
      return `<ha-expansion-panel data-group="${esc(open)}" ${this._open.has(open) ? "expanded" : ""}>
        <div slot="header">${esc(this.t(GROUP_NAMES[g] || g))}<span class="count">${keys.filter((k) => k in values).length}/${keys.length}</span></div>
        ${rows}</ha-expansion-panel>`;
    }).join("");
  }

  /** Initial value when an option is switched on. */
  initialValue(p) {
    return p.type === "bool" ? true : p.type === "select" ? p.options[0] : p.type === "number" ? p.min ?? 0 : p.type === "actions" ? [] : "";
  }

  pageTest(id) {
    const c = this.byId("categories", id);
    const d = this.draft(() => ({ message: "Test", device_id: NONE, notification_profiles: [], actions: [], actions_mode: "combine" }));
    const schema = [
      { name: "message", label: "Message", required: true, selector: { text: {} } },
      { name: "notification_profiles", label: "Notification profiles", helper: "In this order; later ones win.", selector: this.npSelector() },
      { name: "actions", label: "Action buttons", selector: this.optSelector(this.param("actions")) },
      { name: "actions_mode", label: "Action buttons: combine or replace", helper: "Replace: only these buttons, none without any.", selector: { select: { mode: "box", options: [{ value: "combine", label: this.t("Combine") }, { value: "replace", label: this.t("Replace") }] } } },
      { name: "device_id", label: "Recipient", required: true, selector: { select: { mode: "dropdown", options: [{ value: NONE, label: this.t("All current subscribers") }, ...this.s.devices.map((x) => ({ value: x.id, label: x.name }))] } } },
    ];
    return this.page(`${this.t("Send test message")}: ${c?.name || id}`, `<ha-card><div class="form">${this.form(schema, d, 'data-form="main"')}</div></ha-card>`,
      { back: `categories/${id}`, fab: this.fab("Send", "mdi:send", `data-act="sendtest" data-id="${esc(id)}"`) });
  }

  /** Persons and standalone devices an action can be limited to. */
  audienceOptions() {
    return [...this.s.meta.persons.map((p) => ({ value: p.id, label: p.name })),
      ...this.s.devices.filter((d) => !d.person_id).map((d) => ({ value: d.id, label: d.name }))];
  }

  actionTypes() {
    return { event: this.t("Event"), uri: this.t("Open URL"), reply: this.t("Text reply") };
  }

  audienceName(id) {
    return this.audienceOptions().find((o) => o.value === id)?.label || id;
  }

  pageActions() {
    const rows = this.s.actions.map((a) => this.listRow({
      icon: a.type === "uri" ? "mdi:open-in-new" : a.type === "reply" ? "mdi:reply" : "mdi:gesture-tap-button",
      primary: a.name,
      secondary: [this.actionTypes()[a.type], a.clear ? this.t("Clears everywhere") : "",
        `${this.t("Visible to")}: ${a.visible_to.length ? a.visible_to.map((x) => this.audienceName(x)).join(", ") : this.t("Everyone")}`].filter(Boolean).join(" · "),
      path: `actions/${a.id}`,
    })).join("");
    return this.page(this.t("Actions"), `<div class="intro">${this.t("Buttons shown in notifications. Categories choose their default buttons; a call can choose others.")}</div>
      <ha-card>${rows || `<div class="empty">${this.t("No entries")}</div>`}</ha-card>`,
      { back: "", fab: this.fab("Add", "mdi:plus", 'data-act="nav" data-path="actions/new"') });
  }

  pageAction(id) {
    const a = this.draft(() => (id === "new"
      ? { name: "", title: "", type: "event", uri: "", clear: false, ha_action: [], visible_to: [] }
      : { ...this.byId("actions", id), title: this.byId("actions", id).title || "", uri: this.byId("actions", id).uri || "", ha_action: this.byId("actions", id).ha_action || [] }));
    const schema = [
      { name: "name", label: "Name", required: true, selector: { text: {} } },
      { name: "title", label: "Button text", helper: "Shown in the notification. Empty = the name.", selector: { text: {} } },
      { name: "type", label: "Type", required: true, selector: { select: { mode: "dropdown", options: Object.entries(this.actionTypes()).map(([value, label]) => ({ value, label })) } } },
      ...(a.type === "uri" ? [{ name: "uri", label: "URL", required: true, selector: { text: {} } }] : []),
      ...(a.type === "uri" ? [] : [{ name: "clear", label: "Clear everywhere afterwards", selector: { boolean: {} } }]),
      { name: "visible_to", label: "Visible to", helper: "Empty = everyone.", selector: { select: { multiple: true, mode: "dropdown", options: this.audienceOptions() } } },
    ];
    const help = this._help.has("ha_action") ? `<div class="intro" style="margin:0 16px 8px">${this.t("Runs after the button was tapped. Variables: action, action_name, notification_id, category, person, device, device_id, tag, reply_text, message, title. A script made from the blueprint “Notification action” takes them as fields.")}</div>` : "";
    const body = `<ha-card><div class="form">${this.form(schema, a, 'data-form="main"')}</div></ha-card>
      ${a.type === "uri" ? `<div class="intro">${this.t("The app opens the URL itself and does not report the tap, so nothing else can run.")}</div>` : `<ha-card><div class="opt-head" style="padding:0 4px 0 16px"><span class="name">${this.t("Home Assistant action")}</span>${this.helpButton("ha_action")}</div>${help}
      <div class="form">${this.selector({ action: {} }, a.ha_action, 'data-field="ha_action"')}</div></ha-card>`}`;
    return this.page(id === "new" ? this.t("New action") : a.name, body,
      { back: "actions", actions: this.editorActions("action", id), fab: this.fab("Save", "mdi:content-save", 'data-act="save" data-kind="action"') });
  }

  pageProxies() {
    const rows = this.s.proxies.map((p) => this.listRow({
      icon: "mdi:transit-connection-variant",
      primary: p.name,
      secondary: `notify.${p.service}`,
      path: `proxies/${p.id}`,
    })).join("");
    return this.page(this.t("Proxies"), `<ha-card>${rows || `<div class="empty">${this.t("No entries")}</div>`}</ha-card>`,
      { back: "", fab: this.fab("Add", "mdi:plus", 'data-act="nav" data-path="proxies/new"') });
  }

  pageProxy(id) {
    const p = this.draft(() => {
      const x = id === "new" ? { name: "", service: "" } : this.byId("proxies", id);
      return { ...x, ha_action: x.ha_action || [] };
    });
    const schema = [
      { name: "name", label: "Name", required: true, selector: { text: {} } },
      { name: "service", label: "Notify service", required: true, helper: "Becomes notify.<name>, e.g. kid1_proxy.", selector: { text: { prefix: "notify." } } },
    ];
    const help = this._help.has("proxy") ? `<div class="intro" style="margin:0 16px 8px">${esc(this.t("Every call fires the event notification_subscription_proxy and runs the Home Assistant action with message, title, target and data, as the other integration sent them. Map them there, e.g. with notification_subscription.send, or hand them to a script made from the blueprint “Notification proxy”."))}</div>` : "";
    const body = `<ha-card><div class="opt-head" style="padding:0 4px 0 16px"><span class="name">${this.t("Proxy")}</span>${this.helpButton("proxy")}</div>${help}
      <div class="form">${this.form(schema, p, 'data-form="main"')}</div></ha-card>
      <ha-card><div class="opt-head" style="padding:0 4px 0 16px"><span class="name">${this.t("Home Assistant action")}</span>${this.helpButton("proxy_action")}</div>
      ${this._help.has("proxy_action") ? `<div class="intro" style="margin:0 16px 8px">${esc(this.t("Runs when the proxy is called. Variables: message, title, target, data, extra, proxy, name, service."))}</div>` : ""}
      <div class="form">${this.selector({ action: {} }, p.ha_action, 'data-field="ha_action"')}</div></ha-card>`;
    return this.page(id === "new" ? this.t("New proxy") : p.name, body,
      { back: "proxies", actions: this.editorActions("proxy", id), fab: this.fab("Save", "mdi:content-save", 'data-act="save" data-kind="proxy"') });
  }

  /** Picture of a subscriber; persons without picture get their initials, standalone devices their icon. */
  avatar(s) {
    if (s.icon) return `<span class="avatar icon" aria-label="${esc(s.name)}">${this.icon(s.icon)}</span>`;
    if (s.picture) return `<img class="avatar" src="${esc(this._hass.hassUrl(s.picture))}" alt="${esc(s.name)}">`;
    if (s.type === "person") {
      const initials = s.name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
      return `<span class="avatar initials" aria-label="${esc(s.name)}">${esc(initials)}</span>`;
    }
    return `<span class="avatar icon" aria-label="${esc(s.name)}">${this.icon("mdi:devices")}</span>`;
  }

  pageSubscriptions() {
    const { subscribers: subs, categories: cats } = this.s;
    const path = (x) => (x.type === "person" ? `persons/${x.id}` : `devices/${x.id}`);
    const head = subs.map((x) => `<th title="${esc(x.name)}"><span data-act="nav" data-path="${esc(path(x))}">${this.avatar(x)}</span></th>`).join("");
    const rows = cats.map((c) => `<tr><td><span class="cat" data-act="nav" data-path="categories/${esc(c.id)}">${this.icon(c.icon || "mdi:bell")} ${esc(c.name)}</span></td>
      ${subs.map((x) => { const q = this.sub(c.id, x); return `<td><ha-checkbox data-sub="${esc(q.key)}" ${q.enabled ? "checked" : ""}></ha-checkbox></td>`; }).join("")}</tr>`).join("");
    const table = cats.length || subs.length ? `<div class="matrix"><table><tr><th></th>${head}</tr>${rows}</table></div>` : `<div class="empty">${this.t("No entries")}</div>`;
    const buttons = `<div class="matrix-actions">
      <ha-button appearance="plain" data-act="nav" data-path="categories/new"><ha-icon slot="start" icon="mdi:plus"></ha-icon>${esc(this.t("New category"))}</ha-button>
      <ha-button appearance="plain" data-act="newdevice" data-person=""><ha-icon slot="start" icon="mdi:plus"></ha-icon>${esc(this.t("New device"))}</ha-button></div>`;
    return this.page(this.t("Subscriptions"), `<div class="intro">${this.t("Subscribe persons or standalone devices to categories. Persons get every message on all their enabled devices. Tap a category, person or device to edit it.")}</div>
      <ha-card>${table}${buttons}</ha-card>${this.suggestionsCard()}`, { back: "" });
  }

  /** Companion app devices not added yet. */
  suggestionsCard() {
    const sug = this.s.meta.suggestions.filter((x) => !x.added);
    return sug.length
      ? `<ha-card><div class="card-head">${this.t("Suggestions")}</div>${sug.map((x, i) => `<div class="row">${this.icon("mdi:cellphone-arrow-down")}
          <div class="main"><div class="primary">${esc(x.name)}</div><div class="secondary">notify.${esc(x.notify_service)}${x.person_id ? " · " + esc(this.personName(x.person_id)) : ""}${x.service_exists ? "" : " · ⚠"}</div></div>
          ${this.iconButton("mdi:plus", "Add", `data-act="addsug" data-id="${i}"`)}</div>`).join("")}</ha-card>`
      : "";
  }

  /** A person's devices. */
  pagePerson(pid) {
    const rows = this.s.devices.filter((d) => d.person_id === pid).map((d) => this.listRow({
      icon: d.icon || "mdi:cellphone",
      primary: d.name + (d.enabled ? "" : ` (${this.t("off")})`),
      secondary: `notify.${d.notify_service} · ${this.byId("profiles", d.profile_id)?.name}`,
      path: `devices/${d.id}`,
    })).join("");
    return this.page(this.personName(pid), `<ha-card>${rows || `<div class="empty">${this.t("No entries")}</div>`}</ha-card>`,
      { back: "subscriptions", fab: this.fab("Add device", "mdi:plus", `data-act="newdevice" data-person="${esc(pid)}"`) });
  }

  pageDevice(id) {
    const d = this.draft(() => (id === "new"
      ? { name: "", notify_service: "", profile_id: this.s.profiles[0]?.id, person_id: this._owner || NONE, enabled: true }
      : { ...this.byId("devices", id), person_id: this.byId("devices", id).person_id || NONE }));
    const schema = [
      { name: "name", label: "Name", required: true, selector: { text: {} } },
      { name: "notify_service", label: "Notify action", required: true, selector: { select: { mode: "dropdown", custom_value: true, options: this.s.meta.notify_services } } },
      { name: "profile_id", label: "Device profile", required: true, selector: { select: { mode: "dropdown", options: this.s.profiles.map((p) => ({ value: p.id, label: p.name })) } } },
      { name: "person_id", label: "Owner", required: true, selector: { select: { mode: "dropdown", options: [{ value: NONE, label: this.t("Standalone device") }, ...this.s.meta.persons.map((p) => ({ value: p.id, label: p.name }))] } } },
      { name: "icon", label: "Icon", helper: "Shown in the subscription overview for standalone devices.", selector: { icon: {} } },
      { name: "enabled", label: "Enabled", selector: { boolean: {} } },
    ];
    return this.page(id === "new" ? this.t("New device") : d.name, `<ha-card><div class="form">${this.form(schema, d, 'data-form="main"')}</div></ha-card>`,
      { back: this.deviceBack(id), actions: this.editorActions("device", id), fab: this.fab("Save", "mdi:content-save", 'data-act="save" data-kind="device"') });
  }

  /** Back from a device: to its person, otherwise to the subscriptions. */
  deviceBack(id) {
    const owner = id === "new" ? this._owner : this.byId("devices", id)?.person_id;
    return owner ? `persons/${owner}` : "subscriptions";
  }

  pageProfiles() {
    const rows = this.s.profiles.map((p) => {
      const n = Object.values(p.options).filter((o) => o.enabled).length;
      return this.listRow({ icon: "mdi:tune-variant", primary: p.name, secondary: `${n} ${this.t("options")}`, path: `profiles/${p.id}` });
    }).join("");
    return this.page(this.t("Device profiles"), `<ha-card>${rows}</ha-card>`,
      { back: "", fab: this.fab("Add", "mdi:plus", 'data-act="nav" data-path="profiles/new"') });
  }

  blankProfile() {
    const options = Object.fromEntries(this.s.meta.params.map((p) => [p.key, { enabled: false, field: p.field, default: null, template: null }]));
    return { name: "", options, clear_message: "", tts_message: "", title_template: "", message_template: "", notification_profiles: {} };
  }

  pageProfile(id) {
    const p = this.draft(() => {
      if (id !== "new") return this.byId("profiles", id);
      const copy = this._copyProfile;
      this._copyProfile = null;
      return copy || this.blankProfile();
    });
    const schema = [
      { name: "name", label: "Name", required: true, selector: { text: {} } },
      { name: "clear_message", label: "Clear command (message)", helper: "Empty = device cannot clear messages.", selector: { text: {} } },
      { name: "tts_message", label: "TTS placeholder (message)", selector: { text: {} } },
      { name: "title_template", label: "Title template", helper: "Empty = the title as sent.", selector: { template: {} } },
      { name: "message_template", label: "Message template", helper: "Empty = the message as sent.", selector: { template: {} } },
    ];
    const body = `<ha-card><div class="form">${this.form(schema, p, 'data-form="main"')}</div></ha-card>
      <ha-card><div class="card-head">${this.t("Options")}</div>
      <div class="intro" style="margin:0 16px 8px">${esc(this.t("Field: title or data.<name>; empty = only for templates. Templates see all option values plus message, category, notification_profiles, device and person."))}</div>
      ${this.optionGroups(p)}</ha-card>`;
    const tools = id === "new" ? "" : this.iconButton("mdi:content-copy", "Duplicate", `data-act="dupprofile" data-id="${esc(id)}"`)
      + (this.s.meta.shipped_profiles.includes(id) ? this.iconButton("mdi:restore", "Reset to default", `data-act="resetprofile" data-id="${esc(id)}"`) : "");
    return this.page(id === "new" ? this.t("New device profile") : p.name, body,
      { back: "profiles", actions: tools + this.editorActions("profile", id), fab: this.fab("Save", "mdi:content-save", 'data-act="save" data-kind="profile"') });
  }

  /** Multiple choice of notification profiles; they apply in the chosen order. */
  npSelector() {
    return { select: { mode: "dropdown", multiple: true, reorder: true, options: this.s.notification_profiles.map((np) => ({ value: np.id, label: np.name })) } };
  }

  pageNotificationProfiles() {
    const rows = this.s.notification_profiles.map((np) => {
      const by = this.s.profiles.filter((p) => p.notification_profiles?.[np.id]).map((p) => p.name);
      return this.listRow({ icon: np.icon || "mdi:bell-cog", primary: np.name, path: `nprofiles/${np.id}`,
        secondary: by.length ? `${this.t("Implemented by")}: ${by.join(", ")}` : this.t("Not implemented by any device profile") });
    }).join("");
    return this.page(this.t("Notification profiles"), `<div class="intro">${this.t("Notification profiles are preset values chosen per call, several at once. Each device profile decides which options they mean for its devices. When two set the same option, the later one in the call wins; their action buttons are combined in the same order.")}</div>
      <ha-card>${rows || `<div class="empty">${this.t("No entries")}</div>`}</ha-card>`,
      { back: "", fab: this.fab("Add", "mdi:plus", 'data-act="nav" data-path="nprofiles/new"') });
  }

  pageNotificationProfile(id) {
    const np = this.draft(() => ({
      ...(id === "new" ? { name: "", icon: "mdi:bell-cog" } : clone(this.byId("notification_profiles", id))),
      implementations: Object.fromEntries(this.s.profiles.map((p) => [p.id, clone(p.notification_profiles?.[id] || {})])),
    }));
    const schema = [
      { name: "name", label: "Name", required: true, selector: { text: {} } },
      { name: "icon", label: "Icon", selector: { icon: {} } },
    ];
    // What each device profile sends for this notification profile; only options the device profile supports.
    const impl = this.s.profiles.map((p) => {
      const allowed = Object.keys(p.options).filter((k) => p.options[k].enabled);
      return `<ha-card><div class="card-head">${this.icon("mdi:tune-variant")} ${esc(p.name)}</div>
        <div class="intro" style="margin:0 16px 8px">${this.t("Options this device profile sends for this notification profile. None = not implemented.")}</div>
        ${this.groupedBag(`implementations.${p.id}`, np.implementations[p.id], allowed)}</ha-card>`;
    }).join("");
    return this.page(id === "new" ? this.t("New notification profile") : np.name, `<ha-card><div class="form">${this.form(schema, np, 'data-form="main"')}</div></ha-card>${impl}`,
      { back: "nprofiles", actions: this.editorActions("notification_profile", id), fab: this.fab("Save", "mdi:content-save", 'data-act="save" data-kind="notification_profile"') });
  }

  optionRow(profile, k) {
    const p = this.param(k);
    const o = profile.options[k];
    const body = !o.enabled ? "" : `<div class="opt-body">
      ${p.device_field ? this.selector({ select: { mode: "dropdown", options: [{ value: "integration", label: this.t("By the integration") }, { value: "device", label: this.t("On the device") }] } },
          o.field ? "device" : "integration", `data-opt="${k}" data-part="mode"`, this.t("Implementation")) : ""}
      ${p.type === "actions" ? "" : p.integration && !o.field ? (p.device_field ? "" : `<div class="secondary">${this.t("Handled by the integration")}</div>`) : this.selector({ text: {} }, o.field || "", `data-opt="${k}" data-part="field"`, this.t("Field"))}
      ${p.type === "actions" || p.integration ? "" : this.selector({ template: {} }, o.template || "", `data-opt="${k}" data-part="template"`, this.t("Template"))}
      ${p.type === "actions" ? "" : this.selector(this.optSelector(p, true), o.default === null || o.default === undefined ? "" : p.type === "bool" ? String(o.default) : o.default, `data-opt="${k}" data-part="default"`, this.t("Default"))}</div>`;
    return `<div class="opt"><div class="opt-head"><ha-switch data-opt="${k}" data-part="enabled" ${o.enabled ? "checked" : ""}></ha-switch>
      <span class="name">${esc(this.optName(k))}${p.unit ? ` (${p.unit})` : ""}</span>${this.helpButton(`opt:${k}`)}</div>
      ${this.helpText(`opt:${k}`, k)}${body}</div>`;
  }

  /** Profile options in collapsible groups (catalog order of groups, options sorted by name). */
  optionGroups(profile) {
    const groups = Object.keys(GROUP_NAMES);
    return groups.map((g) => {
      const keys = this.sortKeys(this.s.meta.params.filter((p) => p.group === g && profile.options[p.key]).map((p) => p.key));
      const on = keys.filter((k) => profile.options[k].enabled).length;
      return `<ha-expansion-panel data-group="${g}" ${this._open.has(g) ? "expanded" : ""}>
        <div slot="header">${esc(this.t(GROUP_NAMES[g] || g))}<span class="count">${on}/${keys.length}</span></div>
        ${keys.map((k) => this.optionRow(profile, k)).join("")}</ha-expansion-panel>`;
    }).join("");
  }

  helpButton(id) {
    return this.iconButton(this._help.has(id) ? "mdi:help-circle" : "mdi:help-circle-outline", "Help", `data-act="help" data-help="${esc(id)}"`);
  }

  helpText(id, key) {
    return this._help.has(id) ? `<div class="opt-help">${esc(this.optHelp(key))}</div>` : "";
  }

  pageHistory() {
    const rows = this.s.history.map((h) => `<div class="row"><div class="main">
      <div class="secondary">${esc(this.formatDateTime(h.time))} · ${esc(h.category_name)}${h.tag ? " · " + esc(h.tag) : ""}</div>
      <div class="primary">${h.title ? `<b>${esc(h.title)}</b> ` : ""}${esc(h.message)}</div>
      <div>${h.deliveries.map((d, i) => this.deliveryChip(h, d, i)).join("") || `<span class="secondary">0 ${this.t("Devices")}</span>`}</div>
      ${h.deliveries.map((d, i) => this.deliveryNotes(h, d, i)).join("")}${(h.taps || []).map((x) => this.tapRow(x)).join("")}</div></div>`).join("");
    return this.page(this.t("History"), `<ha-card>${rows || `<div class="empty">${this.t("No entries")}</div>`}</ha-card>`, { back: "" });
  }

  /** Notes on a delivery: buttons shown, ignored options, errors. */
  deliveryLines(d) {
    return [d.actions?.length ? `${this.t("Actions")}: ${d.actions.join(", ")}` : "", ...(d.detail ? d.detail.split("; ") : [])].filter(Boolean);
  }

  /** A device the message went to; with notes it is a button that shows them. */
  deliveryChip(h, d, i) {
    if (!this.deliveryLines(d).length) return `<span class="chip ${d.status}">${esc(d.device_name)}</span>`;
    const id = `delivery:${h.id}:${i}`;
    const open = this._help.has(id);
    return `<button class="chip ${d.status}" data-act="help" data-help="${esc(id)}" aria-expanded="${open}">${esc(d.device_name)}
      <ha-icon icon="${open ? "mdi:chevron-up" : "mdi:information-outline"}"></ha-icon></button>`;
  }

  deliveryNotes(h, d, i) {
    if (!this._help.has(`delivery:${h.id}:${i}`)) return "";
    return `<div class="tap ${esc(d.status)}">${this.icon("mdi:information-outline")}<span><b>${esc(d.device_name)}</b><br>${this.deliveryLines(d).map(esc).join("<br>")}</span></div>`;
  }

  /** A button tap or swipe-away on a message: who, which button, what happened. */
  tapRow(x) {
    const who = [x.device_name, x.person ? this.personName(x.person) : ""].filter(Boolean).join(", ");
    if (x.type === "cleared") {
      const why = { action: "By the clear action", button: "By the clear button", auto_clear: "Auto clear", category_deleted: "Category deleted" }[x.reason];
      const parts = [this.formatDateTime(x.time), this.t("Cleared everywhere"), why ? this.t(why) : x.reason];
      return `<div class="tap cleared">${this.icon("mdi:notification-clear-all")}<span>${esc(parts.filter(Boolean).join(" · "))}</span></div>`;
    }
    if (x.type === "dismissed") {
      const parts = [this.formatDateTime(x.time), `${this.t("Dismissed")}${who ? ` (${who})` : ""}`, x.resent ? this.t("Sent again") : ""];
      return `<div class="tap dismissed">${this.icon("mdi:gesture-swipe")}<span>${esc(parts.filter(Boolean).join(" · "))}</span></div>`;
    }
    const status = { ok: this.t("Done"), running: this.t("Running"), failed: this.t("Action failed"), rejected: this.t("Rejected") }[x.status] || x.status;
    const parts = [this.formatDateTime(x.time), `${x.action_name} (${who})`, status, x.cleared ? this.t("Cleared everywhere") : "",
      x.reply_text ? `"${x.reply_text}"` : "", x.detail].filter(Boolean);
    return `<div class="tap ${esc(x.status)}">${this.icon("mdi:gesture-tap")}<span>${esc(parts.join(" · "))}</span></div>`;
  }

  pageSettings() {
    const d = this.draft(() => ({ ...this.s.settings }));
    const schema = [
      { name: "log_level", label: "Log level", required: true, selector: { select: { mode: "dropdown", options: ["error", "info", "debug"] } } },
      { name: "history_size", label: "History size", selector: { number: { mode: "box", min: 0, max: 5000 } } },
    ];
    return this.page(this.t("Settings"), `<ha-card><div class="form">${this.form(schema, d, 'data-form="main"')}</div></ha-card>`,
      { back: "", fab: this.fab("Save", "mdi:content-save", 'data-act="savesettings"') });
  }

  // ---- events -------------------------------------------------------------------------
  _bag(path) {
    return path.split(".").reduce((node, part) => (node[part] ??= {}), this._draft);
  }

  _onValue(ev) {
    const el = ev.target;
    const value = ev.detail?.value;
    const d = el.dataset || {};
    if (d.form === "main") {
      const typeChanged = "type" in value && value.type !== this._draft.type;
      Object.assign(this._draft, value);
      el.data = { ...this._draft }; // controlled element: keep it on the new value when hass updates
      if (typeChanged) this._render();
    } else if (d.field) {
      this._draft[d.field] = value;
      el.value = value;
    } else if (d.bag) {
      this._bag(d.bag)[d.key] = value;
      el.value = value;
    } else if (d.opt) {
      const p = this.param(d.opt);
      let v = value;
      if (d.part === "mode") {
        // Integration option the device can do itself: the field decides (none = integration).
        this._draft.options[d.opt].field = value === "device" ? p.device_field : null;
        return this._render();
      }
      if (d.part === "field" || d.part === "template") v = String(v ?? "").trim() ? v : null;
      if (d.part === "default") v = v === "" || v === undefined ? null : p.type === "bool" ? v === "true" : v;
      this._draft.options[d.opt][d.part] = v;
      el.value = value;
    }
    ev.stopPropagation();
  }

  _onChange(ev) {
    const el = ev.target;
    if (el.dataset?.sub) {
      this._run(() => this.ws("set_subscription", { key: el.dataset.sub, enabled: el.checked }));
    } else if (el.dataset?.toggle) {
      const bag = this._bag(el.dataset.bag);
      const key = el.dataset.toggle;
      if (el.checked) bag[key] = this.initialValue(this.param(key));
      else delete bag[key];
      this._render();
    } else if (el.dataset?.opt && el.dataset.part === "enabled") {
      this._draft.options[el.dataset.opt].enabled = el.checked;
      this._render();
    }
  }

  _onClick(ev) {
    const el = ev.target.closest("[data-act]");
    if (!el) return;
    if (ev.target.closest("ha-icon-button") && el.tagName !== "HA-ICON-BUTTON") return; // button inside a link row
    ev.stopPropagation();
    const d = el.dataset;
    switch (d.act) {
      case "nav": return this.navigate(d.path);
      case "dup": {
        const c = this.byId("categories", d.id);
        this._copy = { name: `${c.name} ${this.t("(copy)")}`, icon: c.icon, overrides: { ...c.overrides } };
        this._draft = null;
        return this.navigate("categories/new");
      }
      case "dupprofile": {
        const p = clone(this.byId("profiles", d.id));
        delete p.id;
        this._copyProfile = { ...p, name: `${p.name} ${this.t("(copy)")}` };
        this._draft = null;
        return this.navigate("profiles/new");
      }
      case "resetprofile":
        if (confirm(this.t("Reset this device profile to its default? Your changes to it are lost."))) {
          this._run(async () => { await this.ws("reset_profile", { profile_id: d.id }); this._draft = null; this.notice = this.t("Reset"); });
        }
        return;
      case "help": this._help.has(d.help) ? this._help.delete(d.help) : this._help.add(d.help); return this._render();
      case "save": return this._save(d.kind);
      case "del":
        if (confirm(this.t("Delete this item?"))) {
          const list = d.kind === "device" ? this.deviceBack(d.id) : LISTS[d.kind];
          this._run(async () => { await this.ws("delete", { kind: d.kind, item_id: d.id }); this.navigate(list, true); });
        }
        return;
      case "sendtest": return this._sendTest(d.id);
      case "newdevice":
        this._owner = d.person || null;
        this._draft = null;
        return this.navigate("devices/new");
      case "addsug": return this._addSuggestion(Number(d.id));
      case "savesettings":
        return this._run(async () => {
          await this.ws("update_settings", { settings: { log_level: this._draft.log_level, history_size: Number(this._draft.history_size) } });
          this.notice = this.t("Saved");
        });
    }
  }

  async _save(kind) {
    const id = this._path[1];
    const item = clone(this._draft);
    if (id !== "new") item.id = id;
    if (item.person_id === NONE) item.person_id = null;
    try {
      await this.ws("upsert", { kind, item });
      this._draft = null;
      this.s = await this.ws("get_state");
      const owner = kind === "device" && item.person_id;
      this.navigate(owner ? `persons/${owner}` : LISTS[kind], true);
    } catch (err) {
      this.error = err?.message || String(err);
      this._render();
    }
  }

  async _sendTest(categoryId) {
    const { message, device_id, notification_profiles, actions, actions_mode } = this._draft;
    try {
      const r = await this.ws("test", {
        category_id: categoryId, message,
        ...(device_id !== NONE ? { device_id } : {}),
        // An empty choice explicitly sends without the category's default notification profiles.
        notification_profiles: notification_profiles || [],
        params: actions?.length ? { actions } : {},
        replace_actions: actions_mode === "replace",
      });
      this.error = "";
      this.notice = r.deliveries.length ? `${this.t("Sent")}: ${r.deliveries.map((x) => x.device_name).join(", ")}` : "";
      if (!r.deliveries.length) this.error = this.t("0 recipients");
    } catch (err) {
      this.notice = "";
      this.error = err?.message || String(err);
    }
    this._render();
  }

  async _addSuggestion(i) {
    const x = this.s.meta.suggestions.filter((q) => !q.added)[i];
    const apple = /^(ios|ipados|macos|watchos)/i.test(x.os_name || "");
    const profile = this.s.profiles.find((p) => p.id === (apple ? "ios" : "android")) || this.s.profiles[0];
    return this._run(() => this.ws("upsert", { kind: "device", item: {
      name: x.name, notify_service: x.notify_service, profile_id: profile.id,
      person_id: x.person_id || "", ha_device_id: x.ha_device_id || "", enabled: true } }));
  }
}

customElements.define("notification-subscription-panel", NotificationSubscriptionPanel);
