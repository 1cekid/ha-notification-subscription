/* Notification Subscription admin panel. Plain web component, no build step. */

const DE = {
  Categories: "Kategorien", Devices: "Geräte", Profiles: "Profile", Subscriptions: "Abos", History: "Verlauf",
  Settings: "Einstellungen", Name: "Name", Icon: "Symbol", Add: "Hinzufügen", Edit: "Bearbeiten", Delete: "Löschen",
  Save: "Speichern", Cancel: "Abbrechen", Test: "Test", Duplicate: "Duplizieren", Profile: "Profil",
  Owner: "Besitzer", "Standalone device": "Eigenständiges Gerät", Enabled: "Aktiv", "Notify action": "Notify-Action",
  "Add option…": "Option hinzufügen…", Overrides: "Überschreibungen", Suggestions: "Vorschläge (Companion-App)",
  "Log level": "Log-Level", "History size": "Verlaufsgröße", "No entries": "Keine Einträge", Message: "Nachricht",
  "Delete this item?": "Eintrag löschen?", Active: "Aktiv gemerkt", Subscribers: "Abonnenten", "All on": "Alle an",
  "All off": "Alle aus", "(copy)": "(Kopie)", Send: "Senden", "Send test message": "Testnachricht senden",
  "All current subscribers": "Alle aktuellen Abonnenten", Recipient: "Empfänger", "0 recipients": "0 Empfänger",
  "Subscribe persons or standalone devices to categories. Persons get every message on all their enabled devices.":
    "Personen oder eigenständige Geräte für Kategorien abonnieren. Personen erhalten jede Nachricht auf allen aktiven Geräten.",
  "Create devices first (tab Devices).": "Zuerst Geräte anlegen (Tab Geräte).",
  "Overrides apply to every device whose profile supports the option. Order: profile < category < call.":
    "Überschreibungen gelten für jedes Gerät, dessen Profil die Option unterstützt. Rangfolge: Profil < Kategorie < Aufruf.",
  Option: "Option", Supported: "Unterstützt", Field: "Zielfeld", Default: "Standardwert", options: "Optionen",
  "Handled by the integration": "von der Integration umgesetzt",
  "Field: title, message:prefix (put in front of the message) or data.<name>.":
    "Zielfeld: title, message:prefix (wird der Nachricht vorangestellt) oder data.<name>.",
  "Clear command (message)": "Löschbefehl (Nachricht)", "Empty = device cannot clear messages.": "Leer = Gerät kann keine Nachrichten löschen.",
  "TTS placeholder (message)": "TTS-Platzhalter (Nachricht)",
  "Preset when critical": "Voreinstellung bei „kritisch“", "Preset when persistent": "Voreinstellung bei „persistent“",
  Options: "Optionen", on: "an", off: "aus",
};

const CSS = `
:host{display:block;background:var(--primary-background-color);color:var(--primary-text-color);min-height:100vh;
  font-family:var(--paper-font-body1_-_font-family,Roboto,sans-serif)}
header{background:var(--app-header-background-color,var(--primary-color));color:var(--app-header-text-color,#fff);padding:12px 16px;
  font-size:20px;display:flex;align-items:center;gap:12px}
header ha-menu-button{color:inherit}
nav{display:flex;flex-wrap:wrap;gap:4px;padding:8px 16px 0;border-bottom:1px solid var(--divider-color)}
nav button{background:none;border:0;border-bottom:3px solid transparent;color:var(--secondary-text-color);padding:10px 14px;cursor:pointer;font-size:14px}
nav button.on{color:var(--primary-color);border-color:var(--primary-color)}
main{padding:16px;max-width:1100px;margin:0 auto}
.card{background:var(--card-background-color,#fff);border-radius:12px;padding:16px;margin-bottom:12px;box-shadow:var(--ha-card-box-shadow,none);border:1px solid var(--divider-color)}
.row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.grow{flex:1;min-width:140px}
.muted{color:var(--secondary-text-color);font-size:13px}
button.b{background:var(--primary-color);color:var(--text-primary-color,#fff);border:0;border-radius:8px;padding:8px 14px;cursor:pointer;font-size:14px}
button.b.s{background:none;color:var(--primary-color);border:1px solid var(--divider-color)}
button.b.d{background:var(--error-color,#c00)}button.b.sm{padding:4px 9px;font-size:12px}
input,select{background:var(--card-background-color,#fff);color:var(--primary-text-color);border:1px solid var(--divider-color);border-radius:6px;padding:7px;font-size:14px;box-sizing:border-box}
input[type=text],input[type=number],select{width:100%}
label.f{display:block;margin:10px 0 2px;font-size:13px;color:var(--secondary-text-color)}
table{border-collapse:collapse;width:100%}th,td{padding:6px 8px;text-align:center;border-bottom:1px solid var(--divider-color);font-size:13px}
th:first-child,td:first-child{text-align:left}
.chip{display:inline-block;border-radius:10px;padding:1px 8px;font-size:12px;margin:2px;background:var(--secondary-background-color)}
.chip.sent{background:#2e7d32;color:#fff}.chip.failed{background:var(--error-color,#c00);color:#fff}
.modal{position:fixed;inset:0;background:rgba(0,0,0,.5);display:flex;align-items:center;justify-content:center;z-index:10;padding:12px}
.dlg{background:var(--card-background-color,#fff);border-radius:12px;padding:20px;width:560px;max-width:100%;max-height:90vh;overflow:auto}
.dlg.wide{width:900px}
.prow{display:grid;grid-template-columns:150px 1fr 32px;gap:8px;align-items:center;margin:6px 0}
.help{font-size:12px;color:var(--secondary-text-color);grid-column:2/3;margin-top:-4px}
.opts td{text-align:left;vertical-align:middle}.opts td:first-child{width:28px}.opts tr.off td{opacity:.55}
.opts td:nth-child(3),.opts td:nth-child(4){width:30%}
.err{color:var(--error-color,#c00);margin-top:8px}
`;

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const PRESETS = ["critical", "persistent"];

class NotificationSubscriptionPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.tab = "categories";
    this.edit = null;
    this.error = "";
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
    this.shadowRoot.addEventListener("change", (ev) => this._onChange(ev));
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._load();
  }
  set narrow(v) { this._narrow = v; }
  set panel(v) { this._panel = v; }
  set route(v) {}

  get lang() { return (this._hass?.language || "en").startsWith("de") ? "de" : "en"; }
  t(s) { return this.lang === "de" ? DE[s] || s : s; }
  loc(obj) { return obj?.[this.lang] || obj?.en || ""; }

  async ws(type, extra = {}) {
    return this._hass.callWS({ type: `notification_subscription/${type}`, ...extra });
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

  async _load() {
    try {
      this.s = await this.ws("get_state");
    } catch (err) {
      this.error = err?.message || String(err);
    }
    this._render();
  }

  // ---- lookups ---------------------------------------------------------------------
  param(key) { return this.s.meta.params.find((p) => p.key === key); }
  byId(list, id) { return this.s[list].find((x) => x.id === id); }
  personName(id) { return this.s.meta.persons.find((p) => p.id === id)?.name || id; }
  pname(key) { return this.loc(this.param(key).name); }
  sortKeys(keys) { return [...keys].sort((a, b) => this.pname(a).localeCompare(this.pname(b), this.lang)); }
  sub(cid, s) {
    return this.s.subscriptions.find((q) => q.category_id === cid && q.subscriber_type === s.type && q.subscriber_id === s.id);
  }
  chips(values) {
    return this.sortKeys(Object.keys(values)).map((k) => `<span class="chip">${esc(this.pname(k))}: ${esc(this._fmt(values[k]))}</span>`).join("");
  }
  _fmt(v) { return v === true ? this.t("on") : v === false ? this.t("off") : v; }

  // ---- render ----------------------------------------------------------------------
  _render() {
    if (!this.s) return (this.shadowRoot.innerHTML = `<style>${CSS}</style><main>${esc(this.error) || "…"}</main>`);
    const tabs = { categories: "Categories", subscriptions: "Subscriptions", devices: "Devices", profiles: "Profiles", history: "History", settings: "Settings" };
    this.shadowRoot.innerHTML = `<style>${CSS}</style>
      <header><ha-menu-button></ha-menu-button><span>Notification Subscription</span></header>
      <nav>${Object.entries(tabs).map(([k, l]) => `<button data-act="tab" data-id="${k}" class="${k === this.tab ? "on" : ""}">${this.t(l)}</button>`).join("")}</nav>
      <main>${this.error && !this.edit ? `<div class="card err">${esc(this.error)}</div>` : ""}${this[`_tab_${this.tab}`]()}</main>
      ${this.edit ? this._modal() : ""}`;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) { menu.hass = this._hass; menu.narrow = this._narrow; }
  }

  _tab_categories() {
    const rows = this.s.categories.map((c) => {
      const subs = this.s.subscribers.filter((s) => this.sub(c.id, s)?.enabled).map((s) => esc(s.name));
      return `<div class="card"><div class="row"><div class="grow"><b>${esc(c.name)}</b> <span class="muted">${esc(c.id)}</span>
        <div>${this.chips(c.overrides)}</div><div class="muted">${this.t("Subscribers")}: ${subs.join(", ") || "–"}</div></div>
        <button class="b sm s" data-act="test" data-id="${esc(c.id)}">${this.t("Test")}</button>
        <button class="b sm s" data-act="dup" data-id="${esc(c.id)}">${this.t("Duplicate")}</button>
        <button class="b sm s" data-act="edit" data-kind="category" data-id="${esc(c.id)}">${this.t("Edit")}</button>
        <button class="b sm d" data-act="del" data-kind="category" data-id="${esc(c.id)}">${this.t("Delete")}</button></div></div>`;
    });
    return `<div class="row" style="margin-bottom:12px"><button class="b" data-act="new" data-kind="category">${this.t("Add")}</button></div>${rows.join("")}`;
  }

  _tab_profiles() {
    const rows = this.s.profiles.map((p) => {
      const n = Object.values(p.options).filter((o) => o.enabled).length;
      const defs = Object.fromEntries(Object.entries(p.options).filter(([, o]) => o.enabled && o.default !== null && o.default !== "").map(([k, o]) => [k, o.default]));
      return `<div class="card"><div class="row"><div class="grow"><b>${esc(p.name)}</b>
        <span class="muted">${n} ${this.t("options")}</span><div>${this.chips(defs)}</div></div>
        <button class="b sm s" data-act="edit" data-kind="profile" data-id="${esc(p.id)}">${this.t("Edit")}</button>
        <button class="b sm d" data-act="del" data-kind="profile" data-id="${esc(p.id)}">${this.t("Delete")}</button></div></div>`;
    });
    return `<div class="row" style="margin-bottom:12px"><button class="b" data-act="new" data-kind="profile">${this.t("Add")}</button></div>${rows.join("")}`;
  }

  _tab_devices() {
    const rows = this.s.devices.map((d) => `<div class="card"><div class="row"><div class="grow"><b>${esc(d.name)}</b>
        ${d.enabled ? "" : '<span class="chip">off</span>'}
        <div class="muted">notify.${esc(d.notify_service)} · ${esc(this.byId("profiles", d.profile_id)?.name)} ·
        ${d.person_id ? esc(this.personName(d.person_id)) : this.t("Standalone device")}</div></div>
        <button class="b sm s" data-act="edit" data-kind="device" data-id="${esc(d.id)}">${this.t("Edit")}</button>
        <button class="b sm d" data-act="del" data-kind="device" data-id="${esc(d.id)}">${this.t("Delete")}</button></div></div>`);
    const sug = this.s.meta.suggestions.filter((x) => !x.added);
    const sugHtml = sug.length
      ? `<h3>${this.t("Suggestions")}</h3>` + sug.map((x, i) => `<div class="card row"><div class="grow"><b>${esc(x.name)}</b>
          <div class="muted">notify.${esc(x.notify_service)}${x.person_id ? " · " + esc(this.personName(x.person_id)) : ""}${x.service_exists ? "" : " · ⚠ service missing"}</div></div>
          <button class="b sm" data-act="addsug" data-id="${i}">${this.t("Add")}</button></div>`).join("")
      : "";
    return `<div class="row" style="margin-bottom:12px"><button class="b" data-act="new" data-kind="device">${this.t("Add")}</button></div>${rows.join("")}${sugHtml}`;
  }

  _tab_subscriptions() {
    const { subscribers: subs, categories: cats } = this.s;
    if (!subs.length) return `<div class="card">${this.t("Create devices first (tab Devices).")}</div>`;
    const bulk = (attrs) => `<div class="row" style="justify-content:inherit">
      <button class="b sm s" data-act="bulk" data-on="1" ${attrs}>${this.t("All on")}</button>
      <button class="b sm s" data-act="bulk" data-on="0" ${attrs}>${this.t("All off")}</button></div>`;
    const cell = (c, s) => {
      const x = this.sub(c.id, s);
      return `<td><input type="checkbox" data-act="sub" data-key="${esc(x.key)}" ${x.enabled ? "checked" : ""}></td>`;
    };
    return `<p class="muted">${this.t("Subscribe persons or standalone devices to categories. Persons get every message on all their enabled devices.")}</p>
      <div class="card" style="overflow:auto"><table><tr><th>${this.t("Categories")}</th>
      ${subs.map((s) => `<th>${s.type === "person" ? "👤" : "📺"} ${esc(s.name)}${bulk(`data-st="${s.type}" data-sid="${esc(s.id)}"`)}</th>`).join("")}</tr>
      ${cats.map((c) => `<tr><td><b>${esc(c.name)}</b>${bulk(`data-cid="${esc(c.id)}"`)}</td>${subs.map((s) => cell(c, s)).join("")}</tr>`).join("")}
      </table></div>`;
  }

  _tab_history() {
    const act = this.s.active.length ? `<div class="card"><b>${this.t("Active")}: ${this.s.active.length}</b></div>` : "";
    if (!this.s.history.length) return act + `<div class="card muted">${this.t("No entries")}</div>`;
    return act + this.s.history.map((h) => `<div class="card"><div class="muted">${esc(new Date(h.time).toLocaleString())} · ${esc(h.category_name)}${h.tag ? " · " + esc(h.tag) : ""}</div>
      <div>${h.title ? `<b>${esc(h.title)}</b> ` : ""}${esc(h.message)}</div>
      <div>${h.deliveries.map((d) => `<span class="chip ${d.status}" title="${esc(d.detail)}">${esc(d.device_name)}${d.detail ? " ⓘ" : ""}</span>`).join("") || `<span class="muted">0 ${this.t("Devices")}</span>`}</div></div>`).join("");
  }

  _tab_settings() {
    const st = this.s.settings;
    return `<div class="card" style="max-width:420px"><label class="f">${this.t("Log level")}</label>
      <select data-f="log_level">${["error", "info", "debug"].map((l) => `<option ${l === st.log_level ? "selected" : ""}>${l}</option>`).join("")}</select>
      <label class="f">${this.t("History size")}</label><input type="number" min="0" max="5000" data-f="history_size" value="${esc(st.history_size)}">
      <p><button class="b" data-act="savesettings">${this.t("Save")}</button></p></div>`;
  }

  // ---- modal -----------------------------------------------------------------------
  _modal() {
    const { kind, item, isNew } = this.edit;
    let body;
    let title = this.t(isNew ? "Add" : "Edit");
    let wide = false;
    if (kind === "test") {
      title = this.t("Send test message");
      body = `<label class="f">${this.t("Message")}</label><input type="text" data-f="message" value="${esc(item.message)}">
        <label class="f">${this.t("Recipient")}</label><select data-f="device_id"><option value="">${this.t("All current subscribers")}</option>
        ${this.s.devices.map((d) => `<option value="${esc(d.id)}" ${d.id === item.device_id ? "selected" : ""}>${esc(d.name)}</option>`).join("")}</select>`;
    } else {
      body = `<label class="f">${this.t("Name")}</label><input type="text" data-f="name" value="${esc(item.name)}">`;
      if (kind === "category") {
        body += `<label class="f">${this.t("Icon")}</label><input type="text" data-f="icon" value="${esc(item.icon || "mdi:bell")}">
          <h4>${this.t("Overrides")}</h4><div class="muted">${this.t("Overrides apply to every device whose profile supports the option. Order: profile < category < call.")}</div>
          ${this._params("overrides", item.overrides, this.s.meta.params.map((p) => p.key))}`;
      } else if (kind === "profile") {
        wide = true;
        body += this._profileBody(item);
      } else {
        body += `<label class="f">${this.t("Notify action")}</label><input type="text" list="nsvc" data-f="notify_service" value="${esc(item.notify_service)}">
          <datalist id="nsvc">${this.s.meta.notify_services.map((s) => `<option value="${esc(s)}">`).join("")}</datalist>
          <label class="f">${this.t("Profile")}</label><select data-f="profile_id">${this.s.profiles.map((p) => `<option value="${esc(p.id)}" ${p.id === item.profile_id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select>
          <label class="f">${this.t("Owner")}</label><select data-f="person_id"><option value="">${this.t("Standalone device")}</option>
          ${this.s.meta.persons.map((p) => `<option value="${esc(p.id)}" ${p.id === item.person_id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select>
          <label class="f"><input type="checkbox" data-f="enabled" ${item.enabled !== false ? "checked" : ""}> ${this.t("Enabled")}</label>`;
      }
    }
    return `<div class="modal"><div class="dlg ${wide ? "wide" : ""}"><h3>${title}</h3>${body}
      ${this.error ? `<div class="err">${esc(this.error)}</div>` : ""}
      <p class="row" style="justify-content:flex-end"><button class="b s" data-act="cancel">${this.t("Cancel")}</button>
      <button class="b" data-act="save">${this.t(kind === "test" ? "Send" : "Save")}</button></p></div></div>`;
  }

  _profileBody(item) {
    const rows = this.sortKeys(Object.keys(item.options)).map((k) => {
      const p = this.param(k);
      const o = item.options[k];
      const field = p.integration
        ? `<span class="muted">${this.t("Handled by the integration")}</span>`
        : `<input type="text" data-o="field" data-key="${k}" value="${esc(o.field)}">`;
      return `<tr class="${o.enabled ? "" : "off"}"><td><input type="checkbox" data-o="enabled" data-key="${k}" ${o.enabled ? "checked" : ""}></td>
        <td title="${esc(this.loc(p.help))}">${esc(this.loc(p.name))}${p.unit ? ` (${p.unit})` : ""}<div class="muted">${esc(this.loc(p.help))}</div></td>
        <td>${field}</td><td>${this._input(p, o.default, `data-o="default" data-key="${k}"`, true)}</td></tr>`;
    }).join("");
    const enabledFields = Object.keys(item.options).filter((k) => item.options[k].enabled && !this.param(k).integration);
    const presets = PRESETS.filter((k) => item.options[k]?.enabled).map((k) =>
      `<h4>${this.t(k === "critical" ? "Preset when critical" : "Preset when persistent")}</h4>${this._params(`presets.${k}`, item.presets[k] || {}, enabledFields)}`).join("");
    return `<label class="f">${this.t("Clear command (message)")}</label><input type="text" data-f="clear_message" value="${esc(item.clear_message)}">
      <div class="muted">${this.t("Empty = device cannot clear messages.")}</div>
      <label class="f">${this.t("TTS placeholder (message)")}</label><input type="text" data-f="tts_message" value="${esc(item.tts_message)}">
      <h4>${this.t("Options")}</h4><div class="muted">${esc(this.t("Field: title, message:prefix (put in front of the message) or data.<name>."))}</div>
      <table class="opts"><tr><th></th><th>${this.t("Option")}</th><th>${this.t("Field")}</th><th>${this.t("Default")}</th></tr>${rows}</table>${presets}`;
  }

  /** Input for one option value. allowUnset: bools become a select with "–" (no default). */
  _input(p, v, attrs, allowUnset = false) {
    if (p.type === "bool" && !allowUnset) return `<input type="checkbox" ${attrs} ${v ? "checked" : ""}>`;
    if (p.type === "bool")
      return `<select ${attrs}><option value="">–</option><option value="true" ${v === true ? "selected" : ""}>${this.t("on")}</option><option value="false" ${v === false ? "selected" : ""}>${this.t("off")}</option></select>`;
    if (p.type === "select")
      return `<select ${attrs}>${allowUnset ? '<option value="">–</option>' : ""}${p.options.map((o) => `<option ${o === v ? "selected" : ""}>${o}</option>`).join("")}</select>`;
    if (p.type === "number") return `<input type="number" ${attrs} ${p.min !== null ? `min="${p.min}"` : ""} ${p.max !== null ? `max="${p.max}"` : ""} value="${esc(v)}">`;
    return `<input type="text" ${attrs} value="${esc(v)}">`;
  }

  /** Editor for a set of option values (category overrides, profile presets), sorted alphabetically. */
  _params(bag, values, allowed) {
    const rows = this.sortKeys(Object.keys(values).filter((k) => allowed.includes(k))).map((k) => {
      const p = this.param(k);
      return `<div class="prow"><span title="${esc(this.loc(p.help))}">${esc(this.loc(p.name))}${p.unit ? ` (${p.unit})` : ""}</span>
        ${this._input(p, values[k], `data-bag="${bag}" data-p="${k}"`)}
        <button class="b sm s" data-act="rmparam" data-bag="${bag}" data-id="${k}">✕</button><div class="help">${esc(this.loc(p.help))}</div></div>`;
    }).join("");
    const free = this.sortKeys(allowed.filter((k) => !(k in values)));
    return rows + (free.length ? `<select data-add="${bag}"><option value="">${this.t("Add option…")}</option>
      ${free.map((k) => `<option value="${k}">${esc(this.pname(k))}</option>`).join("")}</select>` : "");
  }

  // ---- form handling ---------------------------------------------------------------
  _bag(path) {
    return path.split(".").reduce((node, part) => (node[part] ??= {}), this.edit.item);
  }

  _value(el, type) {
    if (el.type === "checkbox") return el.checked;
    if (el.value === "") return null;
    if (type === "bool") return el.value === "true";
    if (type === "number") return Number(el.value);
    return el.value;
  }

  _collect() {
    if (!this.edit) return;
    const root = this.shadowRoot;
    const item = this.edit.item;
    root.querySelectorAll(".dlg [data-f]").forEach((el) => {
      item[el.dataset.f] = el.type === "checkbox" ? el.checked : el.value;
    });
    const bags = {};
    root.querySelectorAll(".dlg [data-p]").forEach((el) => {
      (bags[el.dataset.bag] ??= {})[el.dataset.p] = this._value(el, this.param(el.dataset.p).type);
    });
    root.querySelectorAll(".dlg select[data-add]").forEach((el) => { bags[el.dataset.add] ??= {}; });
    for (const [path, values] of Object.entries(bags)) {
      const parts = path.split(".");
      const parent = parts.length > 1 ? this._bag(parts.slice(0, -1).join(".")) : item;
      parent[parts.at(-1)] = values;
    }
    root.querySelectorAll(".dlg [data-o]").forEach((el) => {
      const o = item.options[el.dataset.key];
      o[el.dataset.o] = el.dataset.o === "default" ? this._value(el, this.param(el.dataset.key).type) : this._value(el, "text");
    });
  }

  _onChange(ev) {
    const el = ev.target;
    if (el.dataset.add && el.value) {
      this._collect();
      const p = this.param(el.value);
      this._bag(el.dataset.add)[p.key] = p.type === "bool" ? true : p.type === "select" ? p.options[0] : p.type === "number" ? p.min ?? 0 : "";
      this._render();
    } else if (el.dataset.o === "enabled") {
      this._collect();
      this._render();
    } else if (el.dataset.act === "sub") {
      this._run(() => this.ws("set_subscription", { key: el.dataset.key, enabled: el.checked }));
    }
  }

  _onClick(ev) {
    const el = ev.target.closest("[data-act]");
    if (!el || el.tagName === "INPUT") return;
    const d = el.dataset;
    const filt = () => {
      const f = {};
      if (d.cid) f.category_id = d.cid;
      if (d.st) { f.subscriber_type = d.st; f.subscriber_id = d.sid; }
      return f;
    };
    switch (d.act) {
      case "tab": this.tab = d.id; this.error = ""; return this._render();
      case "cancel": this.edit = null; this.error = ""; return this._render();
      case "new": return this._open(d.kind);
      case "edit": return this._open(d.kind, d.id);
      case "dup": return this._duplicate(d.id);
      case "test": this.edit = { kind: "test", isNew: true, item: { category_id: d.id, message: "Test", device_id: "" } }; this.error = ""; return this._render();
      case "rmparam": this._collect(); delete this._bag(d.bag)[d.id]; return this._render();
      case "save": return this._save();
      case "del": if (confirm(this.t("Delete this item?"))) this._run(() => this.ws("delete", { kind: d.kind, item_id: d.id })); return;
      case "addsug": return this._addSuggestion(Number(d.id));
      case "bulk": return this._run(() => this.ws("bulk_subscription", { enabled: d.on === "1", ...filt() }));
      case "savesettings": {
        const g = (k) => this.shadowRoot.querySelector(`[data-f="${k}"]`).value;
        return this._run(() => this.ws("update_settings", { settings: { log_level: g("log_level"), history_size: Number(g("history_size")) } }));
      }
    }
  }

  _blankProfile() {
    const options = Object.fromEntries(this.s.meta.params.map((p) => [p.key, { enabled: false, field: p.field, default: null }]));
    return { name: "", options, clear_message: "", tts_message: "", presets: { critical: {}, persistent: {} } };
  }

  _open(kind, id) {
    const isNew = !id;
    const blank = {
      category: () => ({ name: "", icon: "mdi:bell", overrides: {} }),
      profile: () => this._blankProfile(),
      device: () => ({ name: "", notify_service: "", profile_id: this.s.profiles[0]?.id, person_id: "", enabled: true }),
    }[kind];
    const src = isNew ? blank() : this.byId({ category: "categories", profile: "profiles", device: "devices" }[kind], id);
    this.edit = { kind, isNew, item: JSON.parse(JSON.stringify(src)) };
    this.error = "";
    this._render();
  }

  _duplicate(id) {
    const c = this.byId("categories", id);
    this.edit = { kind: "category", isNew: true, item: { name: `${c.name} ${this.t("(copy)")}`, icon: c.icon, overrides: { ...c.overrides } } };
    this.error = "";
    this._render();
  }

  async _save() {
    this._collect();
    const { kind, item } = this.edit;
    try {
      if (kind === "test") {
        const r = await this.ws("test", { category_id: item.category_id, message: item.message, ...(item.device_id ? { device_id: item.device_id } : {}) });
        if (!r.deliveries.length) throw new Error(this.t("0 recipients"));
        this.tab = "history";
      } else {
        await this.ws("upsert", { kind, item });
      }
      this.edit = null;
      this.error = "";
      await this._load();
    } catch (err) {
      this.error = err?.message || String(err);
      this._render();
    }
  }

  async _addSuggestion(i) {
    const x = this.s.meta.suggestions.filter((q) => !q.added)[i];
    const profile = this.s.profiles.find((p) => p.id === "android") || this.s.profiles[0];
    return this._run(() => this.ws("upsert", { kind: "device", item: {
      name: x.name, notify_service: x.notify_service, profile_id: profile.id,
      person_id: x.person_id || "", ha_device_id: x.ha_device_id || "", enabled: true } }));
  }
}

customElements.define("notification-subscription-panel", NotificationSubscriptionPanel);
