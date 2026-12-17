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

// Situation de chaque volet par rapport à la cible, calculée par le moteur.
const COVER_STATUS = {
  a_la_cible: { label: "À la cible", tone: "ok" },
  ordre_envoye: { label: "Ordre envoyé", tone: "info", hint: "Le volet vient de recevoir la cible et devrait se déplacer." },
  en_mouvement: { label: "En mouvement", tone: "info" },
  deplace_manuellement: { label: "Déplacé à la main", tone: "warn", hint: "La cible a déjà été demandée : la position manuelle est respectée jusqu'au prochain changement de règle. « Réappliquer » renvoie la cible." },
  fermeture_bloquee: { label: "Fermeture bloquée", tone: "error", hint: "Une porte ou une fenêtre configurée est ouverte : la fermeture sera envoyée à sa fermeture." },
  indisponible: { label: "Indisponible", tone: "error", hint: "Le volet est absent ou indisponible : aucun ordre ne peut lui être envoyé." },
  sans_ordre: { label: "Aucun ordre", tone: "muted", hint: "Automatisme en pause ou en attente : le volet garde sa position." },
  position_non_geree: { label: "Position non gérée", tone: "warn", hint: "Ce volet sait seulement s'ouvrir ou se fermer : une position partielle ne peut pas lui être envoyée." },
  non_verifiable: { label: "Non vérifiable", tone: "muted", hint: "Le volet ne fournit pas sa position : impossible de vérifier une position partielle." },
  en_attente: { label: "En attente", tone: "muted", hint: "La cible sera envoyée à la prochaine évaluation." },
};

// Description des champs, regroupés par section ; mêmes clés que les options natives.
// `inherit` : drapeau qui fait hériter la section de la configuration commune.
const SECTIONS = [
  {
    title: "Général",
    fields: [
      { key: "title", label: "Nom du groupe", type: "text", required: true },
    ],
  },
  {
    title: "Volets du groupe",
    fields: [
      { key: "covers", label: "Volets à piloter", type: "covers", domain: "cover", required: true },
    ],
  },
  {
    title: "Horaires",
    inherit: "inherit_schedule",
    description: "Les volets ne peuvent être ouverts qu'entre l'heure d'ouverture et l'heure de fermeture ; en dehors, ils sont fermés. "
      + "La méthode jour et nuit peut ouvrir plus tard ou fermer plus tôt, jamais au-delà de cette plage. "
      + "Le samedi et le dimanche, les horaires du week-end remplacent ceux de la semaine s'ils sont renseignés.",
    fields: [
      { key: "open_time", label: "Heure d'ouverture", type: "time", required: true },
      { key: "close_time", label: "Heure de fermeture", type: "time", required: true },
      { key: "open_time_weekend", label: "Ouverture le week-end", type: "time", hint: "Optionnel" },
      { key: "close_time_weekend", label: "Fermeture le week-end", type: "time", hint: "Optionnel" },
    ],
  },
  {
    // Trois façons exclusives de distinguer le jour de la nuit : seuls les
    // réglages de la méthode choisie sont affichés (voir DAYNIGHT_MODES).
    title: "Jour et nuit",
    inherit: "inherit_daynight",
    daynight: true,
    fields: [
      { key: "sun_mode", type: "hidden" },
      { key: "sunrise_offset", mode: "sun", label: "Décalage après le lever", type: "number", min: -240, max: 240, step: 1, unit: "min (négatif = avant)" },
      { key: "sunset_offset", mode: "sun", label: "Décalage après le coucher", type: "number", min: -240, max: 240, step: 1, unit: "min (négatif = avant)" },
      { key: "lux_sensor", mode: "lux", label: "Capteur de luminosité extérieure", type: "entity", domain: "sensor", deviceClass: "illuminance", required: true },
      { key: "lux_open", mode: "lux", label: "Seuil d'ouverture", type: "number", min: 0, max: 100000, step: 10, unit: "lx" },
      { key: "lux_close", mode: "lux", label: "Seuil de fermeture", type: "number", min: 0, max: 100000, step: 10, unit: "lx" },
      { key: "lux_delay", mode: "lux", label: "Délai de confirmation", type: "number", min: 0, max: 120, step: 1, unit: "min" },
    ],
  },
  {
    title: "Chaleur et soleil",
    inherit: "inherit_heat",
    description: "Si la température maximale prévue aujourd'hui atteint le seuil, les volets se ferment à la position choisie "
      + "dès que le soleil est dans l'axe de la façade (voir l'orientation, propre à chaque groupe) et assez haut (élévation minimale). "
      + "Ils se rouvrent quand le soleil quitte la façade. Ne s'applique que de jour, et seulement si une entité météo est choisie.",
    fields: [
      { key: "weather_entity", label: "Prévisions météo", type: "entity", domain: "weather" },
      { key: "heat_threshold", label: "Seuil de journée chaude", type: "number", min: 10, max: 45, step: 0.5, unit: "°C max prévu" },
      { key: "heat_position", label: "Position en cas de chaleur", type: "number", min: 0, max: 100, step: 5, unit: "% ouvert" },
      { key: "min_elevation", label: "Élévation solaire minimale", type: "number", min: 0, max: 90, step: 1, unit: "°" },
    ],
  },
  {
    title: "Orientation de la façade",
    description: "Plage d'azimut du soleil dans laquelle il éclaire cette façade, utilisée par la protection chaleur. "
      + "Repère : 90° est, 180° sud, 270° ouest.",
    fields: [
      { key: "azimuth_min", label: "Azimut solaire min de la façade", type: "number", min: 0, max: 360, step: 1, unit: "°" },
      { key: "azimuth_max", label: "Azimut solaire max de la façade", type: "number", min: 0, max: 360, step: 1, unit: "°" },
    ],
  },
  {
    title: "Sécurité",
    fields: [
      { key: "window_sensors", label: "Capteurs d'ouverture (bloquent la fermeture)", type: "entities", domain: "binary_sensor" },
    ],
  },
];

// Réglages de chaque section héritable, indexés par drapeau d'héritage.
const INHERIT_KEYS = Object.fromEntries(
  SECTIONS.filter((s) => s.inherit).map((s) => [s.inherit, s.fields.map((f) => f.key)]),
);

const DAYNIGHT_MODES = [
  {
    id: "schedule", icon: "mdi:clock-outline", title: "Horaires seuls",
    text: "Ouvre à l'heure d'ouverture, ferme à l'heure de fermeture.",
  },
  {
    id: "sun", icon: "mdi:weather-sunset", title: "Lever et coucher du soleil",
    text: "Ouvre au lever, ferme au coucher du soleil, sans sortir de la plage horaire.",
    note: "Heures calculées d'après l'emplacement de la maison (Paramètres > Système > Général), sans entité à choisir.",
  },
  {
    id: "lux", icon: "mdi:brightness-6", title: "Capteur de luminosité",
    text: "Ouvre quand il fait clair, ferme quand il fait sombre, dans la plage horaire.",
  },
];

// Méthode jour/nuit d'une configuration : le capteur l'emporte sur le soleil.
const dayNightMode = (o) => (o.lux_sensor ? "lux" : o.sun_mode ? "sun" : "schedule");

const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

class CoverManagerPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._entries = null;
    this._selected = null;
    // "edit" : groupe sélectionné ; "create" : formulaire de création d'un groupe ;
    // "central" : configuration commune dont les groupes peuvent hériter.
    this._mode = "edit";
    // Réglages propres mis de côté quand une section passe en héritage.
    this._stash = {};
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
      if (this._mode === "create" && keepSelection) return this._render();
      if (!(this._mode === "central" && keepSelection)) this._mode = "edit";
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

  // Valeurs de la configuration commune, complétées par les valeurs par défaut.
  _centralValues() {
    return { ...(this._settings?.defaults || {}), ...(this._settings?.central || {}) };
  }

  _resetDraft() {
    this._stash = {};
    if (this._mode === "central") {
      this._draft = structuredClone(this._centralValues());
      this._draft._daynight = dayNightMode(this._draft);
      this._luxMemo = this._draft.lux_sensor || "";
      this._original = [];
      this._dirty = false;
      return;
    }
    const entry = this._entry;
    this._draft = entry ? { title: entry.title, ...structuredClone(entry.options) } : null;
    if (this._draft) this._draft._daynight = dayNightMode(this._draft);
    this._luxMemo = this._draft?.lux_sensor || "";
    this._original = entry?.options.covers ? [...entry.options.covers] : [];
    this._dirty = false;
  }

  // Ouvre le formulaire de création, pré-rempli avec les valeurs par défaut.
  _startCreate() {
    if (this._dirty && !confirm("Abandonner les modifications non enregistrées ?")) return;
    this._mode = "create";
    // Un nouveau groupe hérite par défaut de toute la configuration commune.
    this._draft = {
      title: "", covers: [], ...structuredClone(this._settings?.defaults || {}),
      ...Object.fromEntries(Object.keys(INHERIT_KEYS).map((flag) => [flag, true])),
    };
    this._stash = {};
    this._draft._daynight = dayNightMode(this._draft);
    this._luxMemo = "";
    this._original = [];
    this._dirty = false;
    this._message = null;
    this._render();
  }

  _startCentral() {
    if (this._mode === "central") return;
    if (this._dirty && !confirm("Abandonner les modifications non enregistrées ?")) return;
    this._mode = "central";
    this._message = null;
    this._resetDraft();
    this._render();
  }

  // Hérite d'une section ou la personnalise. En personnalisant, on repart des
  // réglages propres mis de côté, sinon des valeurs communes.
  _setInherit(flag, on) {
    const d = this._draft;
    if (!!d[flag] === on) return;
    const keys = INHERIT_KEYS[flag];
    if (on) {
      this._stash[flag] = Object.fromEntries(keys.map((k) => [k, d[k]]));
    } else {
      const central = this._centralValues();
      Object.assign(d, this._stash[flag] ?? Object.fromEntries(keys.map((k) => [k, central[k] ?? ""])));
      if (flag === "inherit_daynight") {
        d._daynight = dayNightMode(d);
        if (d.lux_sensor) this._luxMemo = d.lux_sensor;
      }
    }
    d[flag] = on;
    this._dirty = true;
    this._render();
  }

  _cancelCreate() {
    this._mode = "edit";
    this._resetDraft();
    this._render();
  }

  // Options à envoyer au serveur, au format du formulaire natif.
  _collectOptions() {
    const { title, ...raw } = this._draft;
    const central = this._mode === "central";
    const options = {};
    for (const section of SECTIONS) {
      if (central && !section.inherit) continue;
      for (const f of section.fields) {
        if (f.key === "title") continue;
        const v = raw[f.key];
        // Un champ facultatif vide est omis, comme dans le formulaire natif.
        if (v === undefined || v === null || v === "" || (Array.isArray(v) && !v.length && !f.required)) continue;
        options[f.key] = f.type === "time" && /^\d{2}:\d{2}$/.test(v) ? `${v}:00` : v;
      }
    }
    if (!central) for (const flag of Object.keys(INHERIT_KEYS)) options[flag] = !!raw[flag];
    return { title: (title || "").trim(), options };
  }

  async _saveCentral() {
    const { options } = this._collectOptions();
    if (this._draft._daynight === "lux" && !options.lux_sensor) {
      this._flash("Choisissez le capteur de luminosité, ou une autre méthode jour/nuit.", true);
      return;
    }
    this._busy = true;
    this._render();
    try {
      const result = await this._hass.callWS({ type: "cover_manager/central/update", options });
      this._settings = { ...this._settings, central: result.central };
      this._dirty = false;
      this._message = {
        text: result.reloaded.length
          ? `Configuration commune enregistrée ; groupes rechargés : ${result.reloaded.join(", ")}.`
          : "Configuration commune enregistrée. Aucun groupe n'en hérite pour l'instant.",
      };
      setTimeout(() => this._load(), 800);
    } catch (err) {
      this._message = { error: true, text: `Enregistrement refusé : ${err.message || err}` };
    }
    this._busy = false;
    this._render();
  }

  async _save() {
    if (this._mode === "central") return this._saveCentral();
    const creating = this._mode === "create";
    const { title, options } = this._collectOptions();
    if (!title) {
      this._flash("Donnez un nom au groupe.", true);
      return;
    }
    if (!options.covers?.length) {
      this._flash("Ajoutez au moins un volet au groupe.", true);
      return;
    }
    if (this._draft._daynight === "lux" && !options.inherit_daynight && !options.lux_sensor) {
      this._flash("Choisissez le capteur de luminosité, ou une autre méthode jour/nuit.", true);
      return;
    }
    this._busy = true;
    this._render();
    try {
      if (creating) {
        const { entry_id } = await this._hass.callWS({ type: "cover_manager/entries/create", title, options });
        this._mode = "edit";
        this._selected = entry_id;
        this._dirty = false;
        this._message = { text: `Groupe « ${title} » créé.` };
      } else {
        await this._hass.callWS({ type: "cover_manager/entries/update", entry_id: this._selected, title, options });
        this._dirty = false;
        this._message = { text: "Configuration enregistrée, groupe rechargé." };
      }
      // Laisse le temps au groupe de se (re)charger avant de relire sa configuration.
      setTimeout(() => this._load(), 800);
    } catch (err) {
      this._message = { error: true, text: `${creating ? "Création" : "Enregistrement"} refusé${creating ? "e" : ""} : ${err.message || err}` };
    }
    this._busy = false;
    this._render();
  }

  async _delete() {
    const entry = this._entry;
    if (!entry) return;
    const last = this._entries.length === 1;
    const warning = `Supprimer le groupe « ${entry.title} » ?\n\nSon interrupteur et son capteur seront supprimés ; les volets ne seront plus pilotés.`
      + (last ? "\n\nC'est le dernier groupe : cette page disparaîtra avec lui." : "");
    if (!confirm(warning)) return;
    this._busy = true;
    this._render();
    try {
      await this._hass.callWS({ type: "cover_manager/entries/delete", entry_id: entry.entry_id });
      this._busy = false;
      if (last) {
        this._navigate("/config/integrations/dashboard");
        return;
      }
      this._message = { text: `Groupe « ${entry.title} » supprimé.` };
      await this._load(false);
    } catch (err) {
      this._busy = false;
      this._message = { error: true, text: `Suppression impossible : ${err.message || err}` };
      this._render();
    }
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
      const result = await this._hass.callWS({ type: "cover_manager/settings/update", show_in_sidebar: show });
      this._settings = { ...this._settings, ...result };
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
          <button class="tab central ${this._mode === "central" ? "active" : ""}" id="central" title="Réglages dont les groupes peuvent hériter">
            <ha-icon icon="mdi:file-tree-outline"></ha-icon> Configuration commune</button>
          <span class="tab-sep"></span>
          ${this._entries
            .map((e) => `<button class="tab ${this._mode === "edit" && e.entry_id === this._selected ? "active" : ""}" data-entry="${esc(e.entry_id)}">${esc(e.title)}</button>`)
            .join("")}
          <button class="tab add ${this._mode === "create" ? "active" : ""}" id="add"><ha-icon icon="mdi:plus"></ha-icon> Nouveau groupe</button>
        </div>
        ${this._mode === "central"
          ? this._centralView()
          : this._mode === "create"
          ? this._createView()
          : entry ? this._entryView(entry) : `<div class="card"><p>Aucun groupe configuré. Cliquez sur « Nouveau groupe » pour commencer.</p></div>`}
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

  // Change de méthode jour/nuit ; le capteur choisi est mémorisé pour pouvoir revenir.
  _setDayNight(mode) {
    const d = this._draft;
    if (d._daynight === mode) return;
    if (d.lux_sensor) this._luxMemo = d.lux_sensor;
    d._daynight = mode;
    d.sun_mode = mode === "sun";
    d.lux_sensor = mode === "lux" ? this._luxMemo : "";
    this._dirty = true;
    this._render();
  }

  _dayNightBody(s, src, locked) {
    const mode = locked ? dayNightMode(src) : this._draft._daynight;
    const fields = s.fields.filter((f) => f.mode === mode);
    const choice = DAYNIGHT_MODES.find((m) => m.id === mode);
    return `
        <p class="muted small section-hint">Choisissez <strong>une seule</strong> méthode pour savoir s'il fait jour.
          Dans tous les cas, les volets restent fermés hors de la plage horaire.</p>
        <div class="modes ${locked ? "locked" : ""}" role="radiogroup" aria-label="Méthode jour et nuit">
          ${DAYNIGHT_MODES.map((m) => `
            <label class="mode ${m.id === mode ? "selected" : ""}">
              <input type="radio" name="daynight" value="${m.id}" ${m.id === mode ? "checked" : ""} ${locked ? "disabled" : ""}>
              <ha-icon icon="${m.icon}"></ha-icon>
              <span class="mode-title">${esc(m.title)}</span>
              <span class="muted small">${esc(m.text)}</span>
            </label>`).join("")}
        </div>
        ${fields.length ? `
          <div class="mode-settings">
            <h3>Réglages : ${esc(choice.title.toLowerCase())}</h3>
            ${choice.note ? `<p class="muted small mode-note">${esc(choice.note)}</p>` : ""}
            <div class="grid">${fields.map((f) => this._field(f, src, locked)).join("")}</div>
          </div>` : `<p class="muted small">Aucun autre réglage : seules les heures de la section Horaires comptent.</p>`}`;
  }

  // Section héritée de la configuration commune dans le groupe affiché.
  _locked(s) {
    return this._mode !== "central" && !!s.inherit && !!this._draft[s.inherit];
  }

  _inheritToggle(s) {
    const on = !!this._draft[s.inherit];
    const option = (value, icon, text, title) => `
      <label class="${(value === "1") === on ? "selected" : ""}" title="${esc(title)}">
        <input type="radio" name="${s.inherit}" value="${value}" data-inherit="${s.inherit}" ${(value === "1") === on ? "checked" : ""}>
        <ha-icon icon="${icon}"></ha-icon>${esc(text)}</label>`;
    return `<div class="inherit" role="radiogroup" aria-label="Origine des réglages : ${esc(s.title)}">
      ${option("1", "mdi:link-variant", "Commune", "Reprendre les réglages de la configuration commune")}
      ${option("0", "mdi:pencil-outline", "Propre au groupe", "Régler cette section pour ce groupe uniquement")}
    </div>`;
  }

  _sections() {
    const list = this._mode === "central" ? SECTIONS.filter((s) => s.inherit) : SECTIONS;
    return list.map((s) => {
      const locked = this._locked(s);
      const src = locked ? this._centralValues() : this._draft;
      const count = s.fields[0].type === "covers" ? ` <span class="count">${(this._draft.covers || []).length}</span>` : "";
      const body = s.daynight ? this._dayNightBody(s, src, locked) : `
        ${s.description ? `<p class="muted small section-hint">${esc(s.description)}</p>` : ""}
        <div class="grid">${s.fields.map((f) => this._field(f, src, locked)).join("")}</div>`;
      return `
      <div class="card ${locked ? "inherited" : ""}">
        <div class="card-head">
          <h2>${esc(s.title)}${count}</h2>
          ${this._mode !== "central" && s.inherit ? this._inheritToggle(s) : ""}
        </div>
        ${locked ? `<p class="muted small inherit-note"><ha-icon icon="mdi:link-variant"></ha-icon>
          Valeurs de la configuration commune, en lecture seule ici.
          <button type="button" class="link inline" data-goto-central>Modifier la configuration commune</button></p>` : ""}
        ${body}
      </div>`;
    }).join("");
  }

  _centralView() {
    const usage = SECTIONS.filter((s) => s.inherit).map((s) => {
      const users = this._entries.filter((e) => e.options[s.inherit]).map((e) => e.title);
      return `<li><strong>${esc(s.title)}</strong> : ${users.length ? esc(users.join(", ")) : `<span class="muted">aucun groupe</span>`}</li>`;
    }).join("");
    return `
      <div class="card intro">
        <h2>Configuration commune</h2>
        <p class="muted">Réglages partagés par les groupes. Dans chaque groupe, les sections Horaires, Jour et nuit,
        et Chaleur et soleil peuvent reprendre ces valeurs (« Commune ») ou garder les leurs (« Propre au groupe »).
        Le nom, les volets, l'orientation de la façade et les capteurs d'ouverture restent propres à chaque groupe.</p>
        <h3>Groupes qui en héritent</h3>
        <ul class="usage">${usage}</ul>
      </div>
      <form id="form">
        ${this._sections()}
        <div class="actions">
          <span class="spacer"></span>
          ${this._dirty ? `<span class="muted small">Modifications non enregistrées</span>` : ""}
          <button type="button" class="secondary" id="cancel" ${this._dirty ? "" : "disabled"}>Annuler</button>
          <button type="submit" class="primary" ${this._dirty && !this._busy ? "" : "disabled"}>
            ${this._busy ? "Enregistrement…" : "Enregistrer"}
          </button>
        </div>
      </form>`;
  }

  _createView() {
    return `
      <div class="card intro">
        <h2>Nouveau groupe</h2>
        <p class="muted">Donnez un nom au groupe, ajoutez les volets à piloter ensemble, puis ajustez les règles.
        Les autres réglages peuvent être modifiés plus tard.</p>
      </div>
      <form id="form">
        ${this._sections()}
        <div class="actions">
          <span class="spacer"></span>
          <button type="button" class="secondary" id="cancel-create">Annuler</button>
          <button type="submit" class="primary" ${this._busy ? "disabled" : ""}>
            ${this._busy ? "Création…" : "Créer le groupe"}
          </button>
        </div>
      </form>`;
  }

  _entryView(entry) {
    // Un groupe non chargé reste modifiable et supprimable : c'est souvent
    // ainsi qu'on le répare (volet disparu, option invalide…).
    const status = entry.state === "loaded"
      ? `<div class="card" id="status"></div>`
      : `<div class="card warn">Ce groupe n'est pas chargé (état : ${esc(entry.state)}). Corrigez sa configuration ci-dessous ou consultez les journaux de Home Assistant.</div>`;
    return `
      ${status}
      <form id="form">
        ${this._sections()}
        <div class="actions">
          <button type="button" class="danger" id="delete" ${this._busy ? "disabled" : ""}>
            <ha-icon icon="mdi:delete-outline"></ha-icon> Supprimer le groupe
          </button>
          <button type="button" class="link" id="native">Formulaire natif</button>
          <span class="spacer"></span>
          ${this._dirty ? `<span class="muted small">Modifications non enregistrées</span>` : ""}
          <button type="button" class="secondary" id="cancel" ${this._dirty ? "" : "disabled"}>Annuler</button>
          <button type="submit" class="primary" ${this._dirty && !this._busy ? "" : "disabled"}>
            ${this._busy ? "Enregistrement…" : "Enregistrer"}
          </button>
        </div>
      </form>`;
  }

  // Groupe (autre que celui affiché) qui pilote déjà ce volet.
  _ownerOf(id) {
    return this._entries.find(
      (e) => (this._mode === "create" || e.entry_id !== this._selected) && (e.options.covers || []).includes(id),
    );
  }

  _coversField(f, label) {
    const selected = Array.isArray(this._draft[f.key]) ? this._draft[f.key] : [];
    const rest = this._candidates(f).filter((id) => !selected.includes(id));
    const rows = selected.map((id) => {
      const s = this._hass.states[id];
      const pos = s?.attributes.current_position;
      const owner = this._ownerOf(id);
      const added = !this._original.includes(id);
      return `<li class="cover-row">
        <ha-icon icon="mdi:window-shutter${s?.state === "open" ? "-open" : ""}"></ha-icon>
        <div class="cover-text">
          <div class="cover-name">${esc(this._name(id))}</div>
          <span class="muted small">${esc(id)}</span>
          ${!s ? `<span class="badge error">introuvable</span>` : ""}
          ${added && this._mode === "edit" ? `<span class="badge info">ajouté, à enregistrer</span>` : ""}
          ${owner ? `<span class="badge warn" title="Deux groupes risquent d'envoyer des ordres contradictoires">aussi dans « ${esc(owner.title)} »</span>` : ""}
        </div>
        <span class="muted">${s ? esc(pos != null ? `${pos} %` : s.state) : ""}</span>
        <button type="button" class="icon" data-remove="${f.key}" data-id="${esc(id)}" title="Retirer ce volet du groupe">
          <ha-icon icon="mdi:close"></ha-icon></button>
      </li>`;
    }).join("");
    const removed = this._mode === "edit" ? this._original.filter((id) => !selected.includes(id)) : [];
    return `<div class="field wide">${label}
      <ul class="cover-list">
        ${rows || `<li class="muted empty">Aucun volet dans ce groupe : ajoutez-en au moins un.</li>`}
      </ul>
      ${removed.length ? `<div class="muted small">Retiré${removed.length > 1 ? "s" : ""}, à enregistrer : ${removed.map((id) => esc(this._name(id))).join(", ")}</div>` : ""}
      <div class="add-row">
        <select id="cover-picker" ${rest.length ? "" : "disabled"}>
          <option value="">${rest.length ? "Choisir un volet à ajouter…" : "Tous les volets sont déjà dans ce groupe"}</option>
          ${rest.map((id) => {
            const owner = this._ownerOf(id);
            return `<option value="${esc(id)}">${esc(this._name(id))} (${esc(id)})${owner ? ` — déjà dans « ${esc(owner.title)} »` : ""}</option>`;
          }).join("")}
        </select>
        <button type="button" class="secondary" id="cover-add" data-add-target="${f.key}" disabled>
          <ha-icon icon="mdi:plus"></ha-icon> Ajouter</button>
      </div></div>`;
  }

  _field(f, src = this._draft, locked = false) {
    const v = src[f.key];
    const dis = locked ? "disabled" : "";
    const label = `<span class="label">${esc(f.label)}${f.required ? " *" : ""}${f.hint ? ` <em>${esc(f.hint)}</em>` : ""}</span>`;
    switch (f.type) {
      case "text":
        return `<label class="field">${label}<input type="text" data-key="${f.key}" value="${esc(v)}" required ${dis}></label>`;
      case "time":
        return `<label class="field">${label}<input type="time" step="60" data-key="${f.key}" value="${esc((v || "").slice(0, 5))}" ${f.required ? "required" : ""} ${dis}></label>`;
      case "boolean":
        return `<label class="field wide">${label}<span><input type="checkbox" data-key="${f.key}" data-bool ${v ? "checked" : ""} ${dis}></span></label>`;
      case "number":
        return `<label class="field">${label}<span class="with-unit">
          <input type="number" data-key="${f.key}" data-number min="${f.min}" max="${f.max}" step="${f.step}" value="${esc(v)}" ${dis}>
          <span class="unit">${esc(f.unit)}</span></span></label>`;
      case "entity": {
        const options = this._candidates(f);
        if (v && !options.includes(v)) options.unshift(v);
        return `<label class="field wide">${label}<select data-key="${f.key}" ${dis}>
          <option value="">— Aucun —</option>
          ${options.map((id) => `<option value="${esc(id)}" ${id === v ? "selected" : ""}>${esc(this._name(id))} (${esc(id)})</option>`).join("")}
        </select></label>`;
      }
      case "covers":
        return this._coversField(f, label);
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
    const since = sensor?.attributes.regle_depuis;
    const coverInfo = Object.fromEntries((sensor?.attributes.volets || []).map((c) => [c.entity_id, c]));
    box.innerHTML = `
      <div class="status-head">
        <ha-icon icon="${rule.icon}" style="color:${rule.color}"></ha-icon>
        <div class="status-text">
          <div class="rule">${esc(rule.label)}${target != null ? ` · cible ${esc(target)} %` : ""}</div>
          <div class="muted">${esc(sensor?.attributes.raison || "")}${since ? ` · depuis ${esc(this._time(since))}` : ""}</div>
        </div>
        <label class="switch" title="Automatisme actif">
          <span>Automatisme</span>
          <input type="checkbox" id="enabled" ${sw?.state === "on" ? "checked" : ""} ${sw ? "" : "disabled"}>
        </label>
        <button class="secondary" id="reapply" title="Oublie les cibles mémorisées et renvoie la cible courante, même aux volets déplacés à la main">Réappliquer</button>
      </div>
      ${blocked.length ? `<div class="banner">Fermeture bloquée par : ${blocked.map((id) => esc(this._name(id))).join(", ")}</div>` : ""}
      ${this._why(sensor?.attributes.details || {}, entry.effective || entry.options)}
      <h3>Volets</h3>
      <div class="covers">
        ${covers.map((id) => {
          const s = this._hass.states[id];
          const pos = s?.attributes.current_position;
          const info = coverInfo[id];
          const st = COVER_STATUS[info?.statut];
          return `<div class="cover" ${st?.hint ? `title="${esc(st.hint)}"` : ""}>
            <ha-icon icon="mdi:window-shutter${s?.state === "open" ? "-open" : ""}"></ha-icon>
            <div class="cover-text">
              <div class="cover-name">${esc(this._name(id))}</div>
              ${st ? `<span class="badge ${st.tone}">${esc(st.label)}</span>` : ""}
              ${info?.cible_memorisee != null && info.statut === "deplace_manuellement" ? `<span class="muted small">cible ${esc(info.cible_memorisee)} %</span>` : ""}
            </div>
            <span class="muted">${s ? esc(pos != null ? `${pos} %` : s.state) : "introuvable"}</span></div>`;
        }).join("")}
      </div>`;
    box.querySelector("#enabled")?.addEventListener("change", (ev) => this._toggleEnabled(ev.target.checked));
    box.querySelector("#reapply")?.addEventListener("click", () => this._reapply());
  }

  // Heure locale lisible ; la date n'est ajoutée que si ce n'est pas aujourd'hui.
  _time(iso) {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    const time = d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
    return d.toDateString() === new Date().toDateString() ? time : `${d.toLocaleDateString("fr-FR")} ${time}`;
  }

  // Les trois facteurs de décision : plage horaire, jour/nuit, chaleur.
  _why(d, options) {
    if (!d.plage_horaire) {
      return `<div class="why"><div class="fact"><div class="fact-title">Décision</div>
        <div class="muted">Aucune règle évaluée : l'automatisme est en pause.</div></div></div>`;
    }
    const tile = (icon, title, value, lines, tone = "") => `
      <div class="fact ${tone}">
        <div class="fact-title"><ha-icon icon="${icon}"></ha-icon>${esc(title)}</div>
        <div class="fact-value">${esc(value)}</div>
        ${lines.filter(Boolean).map((l) => `<div class="muted small">${esc(l)}</div>`).join("")}
      </div>`;
    const yes = (v) => (v ? "oui" : "non");

    // --- Plage horaire du jour
    const p = d.plage_horaire;
    const sun = (offset) => `soleil${offset ? ` ${offset > 0 ? "+" : ""}${offset} min` : ""}`;
    const schedule = tile(
      "mdi:clock-outline", "Plage horaire aujourd'hui", `${p.ouverture} → ${p.fermeture}`,
      [
        `Ouverture : ${p.ouverture_soleil ? `lever du ${sun(options.sunrise_offset)}` : "heure configurée"}`,
        `Fermeture : ${p.fermeture_soleil ? `coucher du ${sun(options.sunset_offset)}` : "heure configurée"}`,
        p.week_end ? "Horaires du week-end" : "",
        p.dans_la_plage ? "Maintenant : dans la plage" : "Maintenant : hors plage → nuit",
      ],
      p.dans_la_plage ? "" : "dim",
    );

    // --- Jour / nuit
    const l = d.luminosite;
    const state = d.jour === true ? "Jour" : d.jour === false ? "Nuit" : "Indéterminé";
    let lines;
    if (l) {
      lines = [
        l.valeur == null ? `Capteur ${this._name(l.capteur)} indisponible` : `Luminosité : ${Math.round(l.valeur)} lx`,
        `Ouvre au-dessus de ${l.seuil_ouverture} lx, ferme sous ${l.seuil_fermeture} lx (pendant ${l.delai} min)`,
      ];
      if (d.confirmation) {
        lines.push(`Passage en ${d.confirmation.vers} à ${this._time(d.confirmation.echeance)} si la mesure se maintient`);
      }
    } else {
      lines = [options.sun_mode ? "Sans capteur : d'après le lever et le coucher du soleil" : "Sans capteur : d'après les horaires seuls"];
    }
    const daynight = tile(d.jour ? "mdi:white-balance-sunny" : "mdi:weather-night", "Jour / nuit", state, lines);

    // --- Chaleur
    const c = d.chaleur;
    let heat;
    if (!c) {
      heat = tile("mdi:thermometer", "Protection chaleur", "Non évaluée", ["Seulement en période de jour"], "dim");
    } else if (c.max_prevu == null) {
      heat = tile("mdi:thermometer", "Protection chaleur", "Inactive", [
        options.weather_entity ? "Aucune prévision du jour disponible" : "Aucune entité météo configurée",
      ], "dim");
    } else {
      const facing = c.azimut != null;
      heat = tile(
        "mdi:thermometer", "Protection chaleur",
        c.journee_chaude ? (c.facade_ensoleillee ? "Active : soleil sur la façade" : "Journée chaude, façade à l'ombre") : "Pas de journée chaude",
        [
          `Max prévu ${c.max_prevu} °C (seuil ${c.seuil} °C)`,
          facing ? `Soleil : azimut ${c.azimut}° (façade ${c.azimut_min}–${c.azimut_max}°), élévation ${c.elevation}° (min ${c.elevation_min}°)` : "",
          facing ? `Sur la façade : ${yes(c.facade_ensoleillee)}` : "",
        ],
        c.journee_chaude && c.facade_ensoleillee ? "hot" : "",
      );
    }
    return `<div class="why">${schedule}${daynight}${heat}</div>`;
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
    root.getElementById("add")?.addEventListener("click", () => this._startCreate());
    root.getElementById("central")?.addEventListener("click", () => this._startCentral());
    root.querySelectorAll("[data-goto-central]").forEach((btn) => btn.addEventListener("click", () => this._startCentral()));
    root.querySelectorAll("input[data-inherit]").forEach((radio) =>
      radio.addEventListener("change", () => radio.checked && this._setInherit(radio.dataset.inherit, radio.value === "1"))
    );
    root.getElementById("native")?.addEventListener("click", () => this._navigate("/config/integrations/integration/cover_manager"));
    root.getElementById("delete")?.addEventListener("click", () => this._delete());
    root.querySelectorAll("input[name=daynight]").forEach((radio) =>
      radio.addEventListener("change", () => radio.checked && this._setDayNight(radio.value))
    );
    root.getElementById("cancel-create")?.addEventListener("click", () => this._cancelCreate());
    root.querySelectorAll("[data-entry]").forEach((btn) =>
      btn.addEventListener("click", () => {
        if (this._dirty && !confirm("Abandonner les modifications non enregistrées ?")) return;
        this._mode = "edit";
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
    root.getElementById("cancel")?.addEventListener("click", () => {
      this._resetDraft();
      this._render();
    });
    form.querySelectorAll("[data-key]").forEach((input) =>
      input.addEventListener("input", () => {
        const key = input.dataset.key;
        this._draft[key] = "bool" in input.dataset
          ? input.checked
          : "number" in input.dataset ? (input.value === "" ? "" : Number(input.value)) : input.value;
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
    const picker = form.querySelector("#cover-picker");
    const addBtn = form.querySelector("#cover-add");
    if (picker && addBtn) {
      picker.addEventListener("change", () => (addBtn.disabled = !picker.value));
      addBtn.addEventListener("click", () => {
        if (!picker.value) return;
        const key = addBtn.dataset.addTarget;
        this._draft[key] = [...(this._draft[key] || []), picker.value];
        this._dirty = true;
        this._render();
      });
    }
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
  .tab.add.active { border-style: solid; color: var(--text-primary-color, #fff); }
  .tab ha-icon { --mdc-icon-size: 18px; }
  .tab-sep { width: 1px; align-self: stretch; background: var(--divider-color); margin: 4px 2px; }
  .card-head { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; margin-bottom: 12px; }
  .card-head h2 { margin: 0; flex: 1; }
  .card.inherited { border-style: dashed; }
  .inherit { display: inline-flex; border: 1px solid var(--divider-color); border-radius: 18px; overflow: hidden; }
  .inherit label { position: relative; display: inline-flex; align-items: center; gap: 4px; padding: 4px 12px; font-size: 13px; cursor: pointer; color: var(--secondary-text-color); }
  .inherit label + label { border-left: 1px solid var(--divider-color); }
  .inherit label.selected { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .inherit label:focus-within { outline: 2px solid var(--primary-color); outline-offset: -2px; }
  .inherit input { position: absolute; opacity: 0; pointer-events: none; }
  .inherit ha-icon { --mdc-icon-size: 16px; }
  .inherit-note { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin: -6px 0 12px; }
  .inherit-note ha-icon { --mdc-icon-size: 16px; color: var(--primary-color); }
  button.link.inline { padding: 0; color: var(--primary-color); }
  input:disabled, select:disabled { opacity: .75; cursor: default; }
  .modes.locked .mode { cursor: default; }
  .modes.locked .mode:not(.selected) { opacity: .55; }
  .usage { margin: 6px 0 0; padding-left: 18px; font-size: 14px; display: flex; flex-direction: column; gap: 2px; }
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
  .actions { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 32px; position: sticky; bottom: 0; padding: 12px 0; background: var(--primary-background-color); z-index: 1; }
  .spacer { flex: 1; }
  button.primary, button.secondary, button.link { font: inherit; border-radius: 6px; padding: 8px 16px; cursor: pointer; }
  button.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); border: none; }
  button.secondary { background: none; color: var(--primary-color); border: 1px solid var(--primary-color); }
  button.link { background: none; border: none; color: var(--secondary-text-color); text-decoration: underline; padding: 8px 0; }
  button.danger { font: inherit; border-radius: 6px; padding: 8px 12px; cursor: pointer; background: none; color: var(--error-color, #db4437); border: 1px solid var(--error-color, #db4437); display: inline-flex; align-items: center; gap: 4px; }
  button.danger ha-icon, button.secondary ha-icon { --mdc-icon-size: 18px; }
  button.secondary { display: inline-flex; align-items: center; gap: 4px; }
  button.icon { border: none; background: none; color: var(--secondary-text-color); cursor: pointer; padding: 4px; border-radius: 50%; display: inline-flex; }
  button.icon:hover { color: var(--error-color, #db4437); background: rgba(219, 68, 55, .1); }
  button:disabled { opacity: .45; cursor: default; }
  .count { font-size: 12px; font-weight: 400; padding: 1px 8px; border-radius: 10px; background: var(--secondary-background-color); color: var(--secondary-text-color); vertical-align: middle; }
  .cover-list { list-style: none; margin: 4px 0 8px; padding: 0; display: flex; flex-direction: column; gap: 6px; }
  .cover-row { display: flex; align-items: center; gap: 8px; padding: 6px 8px; border-radius: 8px; background: var(--secondary-background-color); }
  .cover-list .empty { padding: 8px; }
  .add-row { display: flex; gap: 8px; align-items: center; }
  .add-row select { flex: 1; }
  .intro p { margin: 0; }
  .section-hint { margin: -6px 0 12px; }
  .modes { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 8px; }
  .mode { position: relative; display: flex; flex-direction: column; gap: 4px; padding: 12px 12px 12px 40px; border: 2px solid var(--divider-color); border-radius: 10px; cursor: pointer; }
  .mode:hover { border-color: var(--secondary-text-color); }
  .mode.selected { border-color: var(--primary-color); background: rgba(3, 169, 244, .06); }
  .mode input { position: absolute; left: 12px; top: 13px; margin: 0; accent-color: var(--primary-color); }
  .mode ha-icon { position: absolute; right: 12px; top: 10px; --mdc-icon-size: 20px; color: var(--secondary-text-color); }
  .mode.selected ha-icon { color: var(--primary-color); }
  .mode-title { font-weight: 500; padding-right: 24px; }
  .mode-settings { margin-top: 12px; padding: 12px; border-radius: 10px; border: 1px solid var(--primary-color); border-top-width: 3px; }
  .mode-settings h3 { margin: 0 0 10px; }
  .mode-note { margin: -6px 0 10px; }
  .status-head { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  .status-head > ha-icon { --mdc-icon-size: 36px; }
  .status-text { flex: 1; min-width: 180px; }
  .rule { font-size: 18px; font-weight: 500; }
  .switch { display: flex; align-items: center; gap: 6px; font-size: 14px; cursor: pointer; }
  .covers { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 8px; margin-top: 8px; }
  .cover { display: flex; align-items: center; gap: 8px; padding: 6px 8px; border-radius: 8px; background: var(--secondary-background-color); }
  .cover-text { flex: 1; min-width: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 2px 6px; }
  .cover-name { flex-basis: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  h3 { font-size: 14px; font-weight: 500; margin: 16px 0 0; color: var(--secondary-text-color); }
  .small { font-size: 12px; }
  .badge { font-size: 12px; padding: 1px 8px; border-radius: 10px; background: rgba(127, 127, 127, .15); }
  .badge.ok { background: rgba(67, 160, 71, .18); }
  .badge.info { background: rgba(3, 155, 229, .18); }
  .badge.warn { background: rgba(255, 166, 0, .22); }
  .badge.error { background: rgba(219, 68, 55, .2); }
  .why { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 8px; margin-top: 12px; }
  .fact { padding: 10px 12px; border-radius: 8px; border: 1px solid var(--divider-color); display: flex; flex-direction: column; gap: 2px; }
  .fact.dim { opacity: .7; }
  .fact.hot { border-color: var(--error-color, #db4437); }
  .fact-title { display: flex; align-items: center; gap: 6px; font-size: 13px; color: var(--secondary-text-color); }
  .fact-title ha-icon { --mdc-icon-size: 16px; }
  .fact-value { font-size: 16px; font-weight: 500; margin-bottom: 2px; }
  .muted { color: var(--secondary-text-color); font-size: 14px; }
  .banner { display: flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: 8px; margin: 12px 0 0; background: rgba(255, 166, 0, .15); }
  #message .banner { margin: 0 0 16px; }
  .banner.ok { background: rgba(67, 160, 71, .15); }
  .banner.error { background: rgba(219, 68, 55, .15); }
  .banner .close { margin-left: auto; border: none; background: none; cursor: pointer; font-size: 18px; color: inherit; }
  input[type=checkbox] { width: 18px; height: 18px; accent-color: var(--primary-color); cursor: pointer; }
`;

customElements.define("cover-manager-panel", CoverManagerPanel);
