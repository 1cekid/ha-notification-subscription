/* Notification Subscription admin panel. Plain web component, no build step. */

const DE = {
  Categories: "Kategorien", Devices: "Geräte", Profiles: "Profile", Subscriptions: "Abos", History: "Verlauf",
  Settings: "Einstellungen", Name: "Name", Icon: "Symbol", Add: "Hinzufügen", Edit: "Bearbeiten", Delete: "Löschen",
  Save: "Speichern", Cancel: "Abbrechen", "Clear all": "Alle löschen", Test: "Test", Type: "Typ", Profile: "Profil",
  Owner: "Besitzer", "Standalone device": "Eigenständiges Gerät", Enabled: "Aktiv", "Notify action": "Notify-Action",
  "Add parameter…": "Parameter hinzufügen…", Overrides: "Überschreibungen", Defaults: "Standardwerte",
  Suggestions: "Vorschläge (Companion-App)", "Log level": "Log-Level", "History size": "Verlaufsgröße",
  "No entries": "Keine Einträge", Message: "Nachricht", "Delete this item?": "Eintrag löschen?",
  Active: "Aktiv gemerkt", Subscribers: "Abonnenten", Hide: "Ausblenden", Show: "Einblenden", "All on": "Alle an",
  "All off": "Alle aus", "Hidden toggles keep working but disappear from auto-generated dashboards.":
    "Ausgeblendete Schalter funktionieren weiter, verschwinden aber aus automatisch erzeugten Dashboards.",
  "Subscribe a person or standalone device to a category. Persons get every message on all their enabled devices.":
    "Eine Person oder ein eigenständiges Gerät für eine Kategorie abonnieren. Personen erhalten jede Nachricht auf allen aktiven Geräten.",
  "Create devices first (tab Devices).": "Zuerst Geräte anlegen (Tab Geräte).",
  "Sent test message": "Testnachricht gesendet", Delivered: "Zugestellt",
  "Overrides apply to every device that supports the parameter. Order: profile < category < call.":
    "Überschreibungen gelten für jedes Gerät, das den Parameter unterstützt. Rangfolge: Profil < Kategorie < Aufruf.",
};

const CSS = `
:host{display:block;background:var(--primary-background-color);color:var(--primary-text-color);min-height:100vh;
  font-family:var(--paper-font-body1_-_font-family,Roboto,sans-serif)}
header{background:var(--app-header-background-color,var(--primary-color));color:var(--app-header-text-color,#fff);padding:12px 16px;
  font-size:20px;display:flex;align-items:center;gap:12px}
header ha-menu-button,header ha-icon-button{color:inherit}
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
input,select{background:var(--card-background-color,#fff);color:var(--primary-text-color);border:1px solid var(--divider-color);border-radius:6px;padding:8px;font-size:14px;box-sizing:border-box}
input[type=text],input[type=number],select{width:100%}
label.f{display:block;margin:10px 0 2px;font-size:13px;color:var(--secondary-text-color)}
table{border-collapse:collapse;width:100%}th,td{padding:6px 8px;text-align:center;border-bottom:1px solid var(--divider-color);font-size:13px}
th:first-child,td:first-child{text-align:left}
.chip{display:inline-block;border-radius:10px;padding:1px 8px;font-size:12px;margin:2px;background:var(--secondary-background-color)}
.chip.sent{background:#2e7d32;color:#fff}.chip.failed{background:var(--error-color,#c00);color:#fff}
.modal{position:fixed;inset:0;background:rgba(0,0,0,.5);display:flex;align-items:center;justify-content:center;z-index:10;padding:12px}
.dlg{background:var(--card-background-color,#fff);border-radius:12px;padding:20px;width:560px;max-width:100%;max-height:90vh;overflow:auto}
.prow{display:grid;grid-template-columns:130px 1fr 32px;gap:8px;align-items:center;margin:6px 0}
.help{font-size:12px;color:var(--secondary-text-color);grid-column:2/3;margin-top:-4px}
.err{color:var(--error-color,#c00);margin-top:8px}
`;

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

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
  ptype(key) { return this.s.meta.profile_types.find((p) => p.key === key); }
  byId(list, id) { return this.s[list].find((x) => x.id === id); }
  personName(id) { return this.s.meta.persons.find((p) => p.id === id)?.name || id; }

  // ---- render ----------------------------------------------------------------------
  _render() {
    if (!this.s) return (this.shadowRoot.innerHTML = `<style>${CSS}</style><main>…</main>`);
    const tabs = ["categories", "devices", "profiles", "subscriptions", "history", "settings"];
    const label = { categories: "Categories", devices: "Devices", profiles: "Profiles", subscriptions: "Subscriptions", history: "History", settings: "Settings" };
    this.shadowRoot.innerHTML = `<style>${CSS}</style>
      <header><ha-menu-button></ha-menu-button><span>Notification Subscription</span></header>
      <nav>${tabs.map((k) => `<button data-act="tab" data-id="${k}" class="${k === this.tab ? "on" : ""}">${this.t(label[k])}</button>`).join("")}</nav>
      <main>${this.error && !this.edit ? `<div class="card err">${esc(this.error)}</div>` : ""}${this[`_tab_${this.tab}`]()}</main>
      ${this.edit ? this._modal() : ""}`;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) { menu.hass = this._hass; menu.narrow = this._narrow; }
  }

  _tab_categories() {
    const rows = this.s.categories.map((c) => {
      const n = this.s.active.filter((a) => a.category_id === c.id).length;
      const ov = Object.entries(c.overrides).map(([k, v]) => `<span class="chip">${esc(k)}=${esc(v)}</span>`).join("");
      return `<div class="card"><div class="row"><div class="grow"><b>${esc(c.name)}</b> <span class="muted">${esc(c.id)}</span>
        <div>${ov}</div><div class="muted">${this.t("Active")}: ${n}</div></div>
        <button class="b sm s" data-act="test" data-id="${esc(c.id)}">${this.t("Test")}</button>
        <button class="b sm s" data-act="clearcat" data-id="${esc(c.id)}">${this.t("Clear all")}</button>
        <button class="b sm s" data-act="edit" data-kind="category" data-id="${esc(c.id)}">${this.t("Edit")}</button>
        <button class="b sm d" data-act="del" data-kind="category" data-id="${esc(c.id)}">${this.t("Delete")}</button></div></div>`;
    });
    return `<div class="row" style="margin-bottom:12px"><button class="b" data-act="new" data-kind="category">${this.t("Add")}</button></div>${rows.join("")}`;
  }

  _tab_profiles() {
    const rows = this.s.profiles.map((p) => {
      const d = Object.entries(p.defaults).map(([k, v]) => `<span class="chip">${esc(k)}=${esc(v)}</span>`).join("");
      return `<div class="card"><div class="row"><div class="grow"><b>${esc(p.name)}</b>
        <span class="muted">${esc(this.loc(this.ptype(p.type)?.name))}</span><div>${d}</div></div>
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
    const { subscribers: subs, categories: cats, subscriptions } = this.s;
    if (!subs.length) return `<div class="card">${this.t("Create devices first (tab Devices).")}</div>`;
    const cell = (cid, s) => {
      const x = subscriptions.find((q) => q.category_id === cid && q.subscriber_type === s.type && q.subscriber_id === s.id);
      return `<td><input type="checkbox" data-act="sub" data-key="${esc(x.key)}" ${x.enabled ? "checked" : ""}>
        <button class="b sm s" title="${this.t(x.hidden ? "Show" : "Hide")}" data-act="vis1" data-cid="${esc(cid)}" data-st="${s.type}" data-sid="${esc(s.id)}" data-hidden="${x.hidden ? 0 : 1}">${x.hidden ? "🙈" : "👁"}</button></td>`;
    };
    const bulk = (attrs) => `<div>
      <button class="b sm s" data-act="bulk" data-on="1" ${attrs}>${this.t("All on")}</button>
      <button class="b sm s" data-act="bulk" data-on="0" ${attrs}>${this.t("All off")}</button>
      <button class="b sm s" data-act="bulkvis" data-hidden="1" ${attrs}>${this.t("Hide")}</button>
      <button class="b sm s" data-act="bulkvis" data-hidden="0" ${attrs}>${this.t("Show")}</button></div>`;
    return `<p class="muted">${this.t("Subscribe a person or standalone device to a category. Persons get every message on all their enabled devices.")}
      ${this.t("Hidden toggles keep working but disappear from auto-generated dashboards.")}</p>
      <div class="card" style="overflow:auto"><table><tr><th>${this.t("Subscribers")}</th>
      ${cats.map((c) => `<th>${esc(c.name)}${bulk(`data-cid="${esc(c.id)}"`)}</th>`).join("")}</tr>
      ${subs.map((s) => `<tr><td><b>${esc(s.name)}</b><div class="muted">${s.type === "person" ? "👤" : "📺"}</div>${bulk(`data-st="${s.type}" data-sid="${esc(s.id)}"`)}</td>${cats.map((c) => cell(c.id, s)).join("")}</tr>`).join("")}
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
    let body = `<label class="f">${this.t("Name")}</label><input type="text" data-f="name" value="${esc(item.name)}">`;
    if (kind === "category") {
      body += `<label class="f">${this.t("Icon")}</label><input type="text" data-f="icon" value="${esc(item.icon || "mdi:bell")}">
        <h4>${this.t("Overrides")}</h4><div class="muted">${this.t("Overrides apply to every device that supports the parameter. Order: profile < category < call.")}</div>
        ${this._params(item.overrides, this.s.meta.params.map((p) => p.key))}`;
    } else if (kind === "profile") {
      const types = this.s.meta.profile_types;
      body += `<label class="f">${this.t("Type")}</label><select data-f="type" ${isNew ? "" : "disabled"}>
        ${types.map((t) => `<option value="${t.key}" ${t.key === item.type ? "selected" : ""}>${esc(this.loc(t.name))}</option>`).join("")}</select>
        <h4>${this.t("Defaults")}</h4>${this._params(item.defaults, this.ptype(item.type).supported)}`;
    } else {
      body += `<label class="f">${this.t("Notify action")}</label><input type="text" list="nsvc" data-f="notify_service" value="${esc(item.notify_service)}">
        <datalist id="nsvc">${this.s.meta.notify_services.map((s) => `<option value="${esc(s)}">`).join("")}</datalist>
        <label class="f">${this.t("Profile")}</label><select data-f="profile_id">${this.s.profiles.map((p) => `<option value="${esc(p.id)}" ${p.id === item.profile_id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select>
        <label class="f">${this.t("Owner")}</label><select data-f="person_id"><option value="">${this.t("Standalone device")}</option>
        ${this.s.meta.persons.map((p) => `<option value="${esc(p.id)}" ${p.id === item.person_id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select>
        <label class="f"><input type="checkbox" data-f="enabled" ${item.enabled !== false ? "checked" : ""}> ${this.t("Enabled")}</label>`;
    }
    return `<div class="modal"><div class="dlg"><h3>${this.t(isNew ? "Add" : "Edit")}</h3>${body}
      ${this.error ? `<div class="err">${esc(this.error)}</div>` : ""}
      <p class="row" style="justify-content:flex-end"><button class="b s" data-act="cancel">${this.t("Cancel")}</button>
      <button class="b" data-act="save">${this.t("Save")}</button></p></div></div>`;
  }

  _params(values, allowed) {
    const rows = Object.keys(values).filter((k) => allowed.includes(k)).map((k) => {
      const p = this.param(k);
      const v = values[k];
      let input;
      if (p.type === "bool") input = `<input type="checkbox" data-p="${k}" ${v ? "checked" : ""}>`;
      else if (p.type === "select") input = `<select data-p="${k}">${p.options.map((o) => `<option ${o === v ? "selected" : ""}>${o}</option>`).join("")}</select>`;
      else if (p.type === "number") input = `<input type="number" data-p="${k}" min="${p.min}" max="${p.max}" value="${esc(v)}">`;
      else input = `<input type="text" data-p="${k}" value="${esc(v)}">`;
      return `<div class="prow"><span title="${esc(this.loc(p.help))}">${esc(this.loc(p.name))}${p.unit ? ` (${p.unit})` : ""}</span>${input}
        <button class="b sm s" data-act="rmparam" data-id="${k}">✕</button><div class="help">${esc(this.loc(p.help))}</div></div>`;
    }).join("");
    const free = allowed.filter((k) => !(k in values));
    return rows + (free.length ? `<select data-add="1"><option value="">${this.t("Add parameter…")}</option>
      ${free.map((k) => `<option value="${k}">${esc(this.loc(this.param(k).name))}</option>`).join("")}</select>` : "");
  }

  // ---- form handling ---------------------------------------------------------------
  _collect() {
    if (!this.edit) return;
    const root = this.shadowRoot;
    const item = this.edit.item;
    root.querySelectorAll(".dlg [data-f]").forEach((el) => {
      item[el.dataset.f] = el.type === "checkbox" ? el.checked : el.value;
    });
    const bag = this.edit.kind === "category" ? "overrides" : this.edit.kind === "profile" ? "defaults" : null;
    if (bag) {
      const out = {};
      root.querySelectorAll(".dlg [data-p]").forEach((el) => {
        const type = this.param(el.dataset.p).type;
        out[el.dataset.p] = type === "bool" ? el.checked : type === "number" ? Number(el.value) : el.value;
      });
      item[bag] = out;
    }
  }

  _onChange(ev) {
    const el = ev.target;
    if (el.dataset.add && el.value) {
      this._collect();
      const p = this.param(el.value);
      const bag = this.edit.kind === "category" ? "overrides" : "defaults";
      this.edit.item[bag][p.key] = p.type === "bool" ? true : p.type === "select" ? p.options[0] : p.type === "number" ? p.min ?? 1 : "";
      this._render();
    } else if (el.dataset.f === "type" && this.edit) {
      this._collect();
      this.edit.item.defaults = {};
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
      case "rmparam": this._collect(); delete this.edit.item[this.edit.kind === "category" ? "overrides" : "defaults"][d.id]; return this._render();
      case "save": return this._save();
      case "del": if (confirm(this.t("Delete this item?"))) this._run(() => this.ws("delete", { kind: d.kind, item_id: d.id })); return;
      case "clearcat": return this._run(() => this.ws("clear", { category_id: d.id }));
      case "test": return this._test(d.id);
      case "addsug": return this._addSuggestion(Number(d.id));
      case "bulk": return this._run(() => this.ws("bulk_subscription", { enabled: d.on === "1", ...filt() }));
      case "bulkvis": return this._run(() => this.ws("set_visibility", { hidden: d.hidden === "1", ...filt() }));
      case "vis1": return this._run(() => this.ws("set_visibility", { hidden: d.hidden === "1", ...filt() }));
      case "savesettings": {
        const g = (k) => this.shadowRoot.querySelector(`[data-f="${k}"]`).value;
        return this._run(() => this.ws("update_settings", { settings: { log_level: g("log_level"), history_size: Number(g("history_size")) } }));
      }
    }
  }

  _open(kind, id) {
    const isNew = !id;
    const blank = {
      category: { name: "", icon: "mdi:bell", overrides: {} },
      profile: { name: "", type: this.s.meta.profile_types[0].key, defaults: {} },
      device: { name: "", notify_service: "", profile_id: this.s.profiles[0]?.id, person_id: "", enabled: true },
    }[kind];
    const src = isNew ? blank : this.byId({ category: "categories", profile: "profiles", device: "devices" }[kind], id);
    this.edit = { kind, isNew, item: JSON.parse(JSON.stringify(src)) };
    this.error = "";
    this._render();
  }

  async _save() {
    this._collect();
    const { kind, item } = this.edit;
    try {
      await this.ws("upsert", { kind, item });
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
    const profile = this.s.profiles.find((p) => p.type === "android") || this.s.profiles[0];
    return this._run(() => this.ws("upsert", { kind: "device", item: {
      name: x.name, notify_service: x.notify_service, profile_id: profile.id,
      person_id: x.person_id || "", ha_device_id: x.ha_device_id || "", enabled: true } }));
  }

  async _test(categoryId) {
    const message = prompt(this.t("Message"), "Test");
    if (!message) return;
    return this._run(async () => {
      const r = await this.ws("test", { category_id: categoryId, message });
      this.tab = "history";
      if (!r.deliveries.length) throw new Error("0 recipients");
    });
  }
}

customElements.define("notification-subscription-panel", NotificationSubscriptionPanel);
