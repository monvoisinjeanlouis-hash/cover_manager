/**
 * Panneau de gestion de Cover_Manager.
 *
 * Composant web autonome (aucune étape de compilation) : Home Assistant lui
 * fournit les propriétés `hass`, `narrow`, `route` et `panel`.
 * La configuration passe par l'API WebSocket `cover_manager/*` ; l'état en
 * direct (règle, cible, interrupteur) est lu dans `hass.states`.
 */

const RULES = {
  paused: { label: "En pause", icon: "mdi:pause-circle-outline", color: "var(--disabled-text-color)" },
  waiting: { label: "En attente", icon: "mdi:timer-sand", color: "var(--warning-color, #ffa600)" },
  night: { label: "Nuit", icon: "mdi:weather-night", color: "var(--info-color, #039be5)" },
  day: { label: "Jour", icon: "mdi:white-balance-sunny", color: "var(--success-color, #43a047)" },
  heat: { label: "Chaleur", icon: "mdi:thermometer-high", color: "var(--error-color, #db4437)" },
};

// Description des champs, regroupés par section ; mêmes clés que les options natives.
const SECTIONS = [
  {
    title: "Général",
    fields: [
      { key: "title", label: "Nom du groupe", type: "text", required: true },
      { key: "covers", label: "Volets à piloter", type: "entities", domain: "cover", required: true },
    ],
  },
  {
    title: "Horaires",
    fields: [
      { key: "open_time", label: "Heure d'ouverture", type: "time", required: true },
      { key: "close_time", label: "Heure de fermeture", type: "time", required: true },
      { key: "open_time_weekend", label: "Ouverture le week-end", type: "time", hint: "Optionnel" },
      { key: "close_time_weekend", label: "Fermeture le week-end", type: "time", hint: "Optionnel" },
    ],
  },
  {
    title: "Luminosité",
    fields: [
      { key: "lux_sensor", label: "Capteur de luminosité extérieure", type: "entity", domain: "sensor", deviceClass: "illuminance" },
      { key: "lux_open", label: "Seuil d'ouverture", type: "number", min: 0, max: 100000, step: 10, unit: "lx" },
      { key: "lux_close", label: "Seuil de fermeture", type: "number", min: 0, max: 100000, step: 10, unit: "lx" },
      { key: "lux_delay", label: "Délai de confirmation", type: "number", min: 0, max: 120, step: 1, unit: "min" },
    ],
  },
  {
    title: "Chaleur et soleil",
    fields: [
      { key: "temp_sensor", label: "Capteur de température extérieure", type: "entity", domain: "sensor", deviceClass: "temperature" },
      { key: "heat_threshold", label: "Seuil de chaleur", type: "number", min: 10, max: 45, step: 0.5, unit: "°C" },
      { key: "heat_position", label: "Position en cas de chaleur", type: "number", min: 0, max: 100, step: 5, unit: "% ouvert" },
      { key: "azimuth_min", label: "Azimut solaire min de la façade", type: "number", min: 0, max: 360, step: 1, unit: "°" },
      { key: "azimuth_max", label: "Azimut solaire max de la façade", type: "number", min: 0, max: 360, step: 1, unit: "°" },
      { key: "min_elevation", label: "Élévation solaire minimale", type: "number", min: 0, max: 90, step: 1, unit: "°" },
    ],
  },
  {
    title: "Sécurité",
    fields: [
      { key: "window_sensors", label: "Capteurs d'ouverture (bloquent la fermeture)", type: "entities", domain: "binary_sensor" },
    ],
  },
];

const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

class CoverManagerPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._entries = null;
    this._selected = null;
    this._draft = null;
    this._dirty = false;
    this._settings = null;
    this._message = null;
    this._busy = false;
    this._watched = [];
  }

  // ------------------------------------------------------------ propriétés HA
  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    if (!old) {
      this._load();
      return;
    }
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) menu.hass = hass;
    // Ne redessiner l'état en direct que si une entité suivie a changé.
    if (this._watched.some((id) => old.states[id] !== hass.states[id])) this._renderStatus();
  }

  set narrow(value) {
    this._narrow = value;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) menu.narrow = value;
  }

  // ------------------------------------------------------------- données
  async _load(keepSelection = true) {
    try {
      const [entries, settings] = await Promise.all([
        this._hass.callWS({ type: "cover_manager/entries" }),
        this._hass.callWS({ type: "cover_manager/settings" }),
      ]);
      this._entries = entries;
      this._settings = settings;
      if (!keepSelection || !entries.some((e) => e.entry_id === this._selected)) {
        this._selected = entries[0]?.entry_id ?? null;
      }
      this._resetDraft();
    } catch (err) {
      this._entries = [];
      this._message = { error: true, text: `Chargement impossible : ${err.message || err}` };
    }
    this._render();
  }

  get _entry() {
    return this._entries?.find((e) => e.entry_id === this._selected) ?? null;
  }

  _resetDraft() {
    const entry = this._entry;
    this._draft = entry ? { title: entry.title, ...structuredClone(entry.options) } : null;
    this._dirty = false;
  }

  async _save() {
    const entry = this._entry;
    const { title, ...raw } = this._draft;
    const options = {};
    for (const section of SECTIONS) {
      for (const f of section.fields) {
        if (f.key === "title") continue;
        const v = raw[f.key];
        // Un champ facultatif vide est omis, comme dans le formulaire natif.
        if (v === undefined || v === null || v === "" || (Array.isArray(v) && !v.length && !f.required)) continue;
        options[f.key] = f.type === "time" && /^\d{2}:\d{2}$/.test(v) ? `${v}:00` : v;
      }
    }
    if (!options.covers?.length) {
      this._flash("Sélectionnez au moins un volet.", true);
      return;
    }
    this._busy = true;
    this._render();
    try {
      await this._hass.callWS({ type: "cover_manager/entries/update", entry_id: entry.entry_id, title, options });
      this._message = { text: "Configuration enregistrée, groupe rechargé." };
      // Laisse le temps au groupe de se recharger avant de relire sa configuration.
      setTimeout(() => this._load(), 800);
    } catch (err) {
      this._message = { error: true, text: `Enregistrement refusé : ${err.message || err}` };
    }
    this._busy = false;
    this._render();
  }

  async _reapply() {
    try {
      await this._hass.callWS({ type: "cover_manager/reapply", entry_id: this._selected });
      this._flash("Cible courante renvoyée aux volets.");
    } catch (err) {
      this._flash(`Échec : ${err.message || err}`, true);
    }
  }

  async _toggleSidebar(show) {
    try {
      this._settings = await this._hass.callWS({ type: "cover_manager/settings/update", show_in_sidebar: show });
      this._flash(show ? "Raccourci ajouté au menu latéral." : "Raccourci retiré du menu latéral.");
    } catch (err) {
      this._flash(`Échec : ${err.message || err}`, true);
    }
  }

  _toggleEnabled(on) {
    const id = this._entry?.switch_entity;
    if (id) this._hass.callService("switch", on ? "turn_on" : "turn_off", { entity_id: id });
  }

  _navigate(path) {
    history.pushState(null, "", path);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  _flash(text, error = false) {
    this._message = { text, error };
    this._renderMessage();
  }

  // ----------------------------------------------------------- entités
  _name(id) {
    return this._hass.states[id]?.attributes.friendly_name || id;
  }

  _candidates(field) {
    return Object.values(this._hass.states)
      .filter((s) => s.entity_id.startsWith(`${field.domain}.`))
      .filter((s) => !field.deviceClass || s.attributes.device_class === field.deviceClass)
      .map((s) => s.entity_id)
      .sort((a, b) => this._name(a).localeCompare(this._name(b)));
  }

  // ------------------------------------------------------------- rendu
  _render() {
    const root = this.shadowRoot;
    if (this._entries === null) {
      root.innerHTML = `<style>${STYLE}</style>${this._toolbar()}<div class="content"><p class="muted">Chargement…</p></div>`;
      return;
    }
    const entry = this._entry;
    root.innerHTML = `
      <style>${STYLE}</style>
      ${this._toolbar()}
      <div class="content">
        <div id="message"></div>
        <div class="tabs">
          ${this._entries
            .map((e) => `<button class="tab ${e.entry_id === this._selected ? "active" : ""}" data-entry="${esc(e.entry_id)}">${esc(e.title)}</button>`)
            .join("")}
          <button class="tab add" id="add"><ha-icon icon="mdi:plus"></ha-icon> Ajouter un groupe</button>
        </div>
        ${entry ? this._entryView(entry) : `<div class="card"><p>Aucun groupe configuré. Ajoutez-en un pour commencer.</p></div>`}
      </div>`;
    this._bind();
    this._renderStatus();
    this._renderMessage();
  }

  _toolbar() {
    const show = this._settings?.show_in_sidebar;
    return `
      <div class="toolbar">
        <ha-menu-button></ha-menu-button>
        <div class="main-title">Gestion des volets</div>
        ${this._settings ? `
          <label class="sidebar-toggle" title="Afficher un raccourci vers cette page dans le menu de Home Assistant">
            <ha-icon icon="mdi:menu"></ha-icon>
            <span>Raccourci dans le menu</span>
            <input type="checkbox" id="sidebar" ${show ? "checked" : ""}>
          </label>` : ""}
      </div>`;
  }

  _entryView(entry) {
    if (entry.state !== "loaded") {
      return `<div class="card warn">Ce groupe n'est pas chargé (état : ${esc(entry.state)}). Consultez les journaux de Home Assistant.</div>`;
    }
    return `
      <div class="card" id="status"></div>
      <form id="form">
        ${SECTIONS.map((s) => `
          <div class="card">
            <h2>${esc(s.title)}</h2>
            <div class="grid">${s.fields.map((f) => this._field(f)).join("")}</div>
          </div>`).join("")}
        <div class="actions">
          <button type="button" class="link" id="native">Formulaire natif</button>
          <span class="spacer"></span>
          <button type="button" class="secondary" id="cancel" ${this._dirty ? "" : "disabled"}>Annuler</button>
          <button type="submit" class="primary" ${this._dirty && !this._busy ? "" : "disabled"}>
            ${this._busy ? "Enregistrement…" : "Enregistrer"}
          </button>
        </div>
      </form>`;
  }

  _field(f) {
    const v = this._draft[f.key];
    const label = `<span class="label">${esc(f.label)}${f.required ? " *" : ""}${f.hint ? ` <em>${esc(f.hint)}</em>` : ""}</span>`;
    switch (f.type) {
      case "text":
        return `<label class="field">${label}<input type="text" data-key="${f.key}" value="${esc(v)}" required></label>`;
      case "time":
        return `<label class="field">${label}<input type="time" step="60" data-key="${f.key}" value="${esc((v || "").slice(0, 5))}" ${f.required ? "required" : ""}></label>`;
      case "number":
        return `<label class="field">${label}<span class="with-unit">
          <input type="number" data-key="${f.key}" data-number min="${f.min}" max="${f.max}" step="${f.step}" value="${esc(v)}">
          <span class="unit">${esc(f.unit)}</span></span></label>`;
      case "entity": {
        const options = this._candidates(f);
        if (v && !options.includes(v)) options.unshift(v);
        return `<label class="field wide">${label}<select data-key="${f.key}">
          <option value="">— Aucun —</option>
          ${options.map((id) => `<option value="${esc(id)}" ${id === v ? "selected" : ""}>${esc(this._name(id))} (${esc(id)})</option>`).join("")}
        </select></label>`;
      }
      case "entities": {
        const selected = Array.isArray(v) ? v : [];
        const rest = this._candidates(f).filter((id) => !selected.includes(id));
        return `<div class="field wide">${label}
          <div class="chips">
            ${selected.map((id) => `
              <span class="chip">${esc(this._name(id))}
                <button type="button" data-remove="${f.key}" data-id="${esc(id)}" title="Retirer">×</button></span>`).join("")
            || `<span class="muted">Aucune entité sélectionnée</span>`}
          </div>
          <select data-add="${f.key}">
            <option value="">+ Ajouter…</option>
            ${rest.map((id) => `<option value="${esc(id)}">${esc(this._name(id))} (${esc(id)})</option>`).join("")}
          </select></div>`;
      }
      default:
        return "";
    }
  }

  _renderStatus() {
    const box = this.shadowRoot.getElementById("status");
    const entry = this._entry;
    this._watched = entry ? [entry.switch_entity, entry.sensor_entity, ...(entry.options.covers || [])].filter(Boolean) : [];
    if (!box || !entry) return;
    const sensor = this._hass.states[entry.sensor_entity];
    const sw = this._hass.states[entry.switch_entity];
    const rule = RULES[sensor?.state] || { label: sensor?.state ?? "inconnu", icon: "mdi:help-circle-outline", color: "var(--secondary-text-color)" };
    const target = sensor?.attributes.position_cible;
    const blocked = sensor?.attributes.fermeture_bloquee_par || [];
    const covers = entry.options.covers || [];
    box.innerHTML = `
      <div class="status-head">
        <ha-icon icon="${rule.icon}" style="color:${rule.color}"></ha-icon>
        <div class="status-text">
          <div class="rule">${esc(rule.label)}${target != null ? ` · cible ${esc(target)} %` : ""}</div>
          <div class="muted">${esc(sensor?.attributes.raison || "")}</div>
        </div>
        <label class="switch" title="Automatisme actif">
          <span>Automatisme</span>
          <input type="checkbox" id="enabled" ${sw?.state === "on" ? "checked" : ""} ${sw ? "" : "disabled"}>
        </label>
        <button class="secondary" id="reapply" title="Oublie les cibles mémorisées et renvoie la cible courante, même aux volets déplacés à la main">Réappliquer</button>
      </div>
      ${blocked.length ? `<div class="banner">Fermeture bloquée par : ${blocked.map((id) => esc(this._name(id))).join(", ")}</div>` : ""}
      <div class="covers">
        ${covers.map((id) => {
          const s = this._hass.states[id];
          const pos = s?.attributes.current_position;
          return `<div class="cover"><ha-icon icon="mdi:window-shutter${s?.state === "open" ? "-open" : ""}"></ha-icon>
            <span class="cover-name">${esc(this._name(id))}</span>
            <span class="muted">${s ? esc(pos != null ? `${pos} %` : s.state) : "introuvable"}</span></div>`;
        }).join("")}
      </div>`;
    box.querySelector("#enabled")?.addEventListener("change", (ev) => this._toggleEnabled(ev.target.checked));
    box.querySelector("#reapply")?.addEventListener("click", () => this._reapply());
  }

  _renderMessage() {
    const box = this.shadowRoot.getElementById("message");
    if (!box) return;
    const m = this._message;
    box.innerHTML = m ? `<div class="banner ${m.error ? "error" : "ok"}">${esc(m.text)}<button class="close" title="Fermer">×</button></div>` : "";
    box.querySelector(".close")?.addEventListener("click", () => {
      this._message = null;
      this._renderMessage();
    });
    if (m && !m.error) {
      clearTimeout(this._messageTimer);
      this._messageTimer = setTimeout(() => {
        if (this._message === m) {
          this._message = null;
          this._renderMessage();
        }
      }, 4000);
    }
  }

  _markDirty() {
    this._dirty = true;
    const root = this.shadowRoot;
    root.querySelector("#cancel")?.removeAttribute("disabled");
    if (!this._busy) root.querySelector("button[type=submit]")?.removeAttribute("disabled");
  }

  _bind() {
    const root = this.shadowRoot;
    const menu = root.querySelector("ha-menu-button");
    if (menu) {
      menu.hass = this._hass;
      menu.narrow = this._narrow;
    }
    root.getElementById("sidebar")?.addEventListener("change", (ev) => this._toggleSidebar(ev.target.checked));
    root.getElementById("add")?.addEventListener("click", () => this._navigate("/config/integrations/dashboard/add?domain=cover_manager"));
    root.getElementById("native")?.addEventListener("click", () => this._navigate("/config/integrations/integration/cover_manager"));
    root.querySelectorAll("[data-entry]").forEach((btn) =>
      btn.addEventListener("click", () => {
        if (this._dirty && !confirm("Abandonner les modifications non enregistrées ?")) return;
        this._selected = btn.dataset.entry;
        this._message = null;
        this._resetDraft();
        this._render();
      })
    );
    const form = root.getElementById("form");
    if (!form) return;
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      if (form.reportValidity()) this._save();
    });
    root.getElementById("cancel").addEventListener("click", () => {
      this._resetDraft();
      this._render();
    });
    form.querySelectorAll("[data-key]").forEach((input) =>
      input.addEventListener("input", () => {
        const key = input.dataset.key;
        this._draft[key] = "number" in input.dataset ? (input.value === "" ? "" : Number(input.value)) : input.value;
        this._markDirty();
      })
    );
    form.querySelectorAll("[data-add]").forEach((select) =>
      select.addEventListener("change", () => {
        if (!select.value) return;
        const key = select.dataset.add;
        this._draft[key] = [...(this._draft[key] || []), select.value];
        this._dirty = true;
        this._render();
      })
    );
    form.querySelectorAll("[data-remove]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const key = btn.dataset.remove;
        this._draft[key] = (this._draft[key] || []).filter((id) => id !== btn.dataset.id);
        this._dirty = true;
        this._render();
      })
    );
  }
}

const STYLE = `
  :host { display: block; min-height: 100vh; background: var(--primary-background-color); color: var(--primary-text-color); font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif); }
  .toolbar { display: flex; align-items: center; gap: 12px; height: var(--header-height, 56px); padding: 0 12px; background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); border-bottom: var(--app-header-border-bottom, none); box-sizing: border-box; }
  .main-title { flex: 1; font-size: 20px; margin-left: 4px; }
  .sidebar-toggle { display: flex; align-items: center; gap: 6px; font-size: 14px; cursor: pointer; }
  .content { max-width: 960px; margin: 0 auto; padding: 16px; }
  .card { background: var(--card-background-color, #fff); border-radius: var(--ha-card-border-radius, 12px); border: 1px solid var(--divider-color); padding: 16px; margin-bottom: 16px; }
  .card.warn { border-color: var(--warning-color, #ffa600); }
  h2 { font-size: 16px; font-weight: 500; margin: 0 0 12px; }
  .tabs { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }
  .tab { border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); border-radius: 18px; padding: 6px 14px; cursor: pointer; font: inherit; display: inline-flex; align-items: center; gap: 4px; }
  .tab.active { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .tab.add { border-style: dashed; color: var(--primary-color); }
  .tab ha-icon { --mdc-icon-size: 18px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px 16px; }
  .field { display: flex; flex-direction: column; gap: 4px; }
  .field.wide { grid-column: 1 / -1; }
  .label { font-size: 13px; color: var(--secondary-text-color); }
  .label em { font-style: normal; opacity: .7; }
  input[type=text], input[type=time], input[type=number], select { font: inherit; padding: 8px 10px; border-radius: 6px; border: 1px solid var(--divider-color); background: var(--input-fill-color, var(--secondary-background-color)); color: var(--primary-text-color); box-sizing: border-box; width: 100%; }
  input:focus, select:focus { outline: 2px solid var(--primary-color); outline-offset: -1px; }
  .with-unit { display: flex; align-items: center; gap: 6px; }
  .unit { font-size: 13px; color: var(--secondary-text-color); white-space: nowrap; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 2px 0 6px; }
  .chip { display: inline-flex; align-items: center; gap: 4px; background: var(--secondary-background-color); border-radius: 14px; padding: 4px 4px 4px 10px; font-size: 14px; }
  .chip button { border: none; background: none; color: var(--secondary-text-color); cursor: pointer; font-size: 16px; line-height: 1; padding: 0 4px; }
  .actions { display: flex; align-items: center; gap: 8px; margin-bottom: 32px; }
  .spacer { flex: 1; }
  button.primary, button.secondary, button.link { font: inherit; border-radius: 6px; padding: 8px 16px; cursor: pointer; }
  button.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); border: none; }
  button.secondary { background: none; color: var(--primary-color); border: 1px solid var(--primary-color); }
  button.link { background: none; border: none; color: var(--secondary-text-color); text-decoration: underline; padding: 8px 0; }
  button:disabled { opacity: .45; cursor: default; }
  .status-head { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  .status-head > ha-icon { --mdc-icon-size: 36px; }
  .status-text { flex: 1; min-width: 180px; }
  .rule { font-size: 18px; font-weight: 500; }
  .switch { display: flex; align-items: center; gap: 6px; font-size: 14px; cursor: pointer; }
  .covers { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 8px; margin-top: 12px; }
  .cover { display: flex; align-items: center; gap: 8px; padding: 6px 8px; border-radius: 8px; background: var(--secondary-background-color); }
  .cover-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .muted { color: var(--secondary-text-color); font-size: 14px; }
  .banner { display: flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: 8px; margin: 12px 0 0; background: rgba(255, 166, 0, .15); }
  #message .banner { margin: 0 0 16px; }
  .banner.ok { background: rgba(67, 160, 71, .15); }
  .banner.error { background: rgba(219, 68, 55, .15); }
  .banner .close { margin-left: auto; border: none; background: none; cursor: pointer; font-size: 18px; color: inherit; }
  input[type=checkbox] { width: 18px; height: 18px; accent-color: var(--primary-color); cursor: pointer; }
`;

customElements.define("cover-manager-panel", CoverManagerPanel);
