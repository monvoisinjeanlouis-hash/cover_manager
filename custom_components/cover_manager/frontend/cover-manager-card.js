/**
 * Carte de tableau de bord de Simple Cover Manager.
 *
 * Composant web autonome (aucune étape de compilation), chargé automatiquement
 * par l'intégration sur toutes les pages : `type: custom:cover-manager-card`.
 * Elle lit uniquement `hass.states` (capteur « Règle active » et interrupteur
 * de chaque groupe) : utilisable par tous les utilisateurs, pas seulement les
 * administrateurs.
 */

const CARD_TYPE = "cover-manager-card";
const DOMAIN = "cover_manager";

// Une couleur d'accent par règle : toutes les teintes en sont dérivées (--c).
const RULES = {
  day: { label: "Jour", icon: "mdi:white-balance-sunny", color: "#f59f00" },
  heat: { label: "Chaleur", icon: "mdi:thermometer-high", color: "#e8590c" },
  cold: { label: "Froid, fermé", icon: "mdi:snowflake", color: "#1c7ed6" },
  cold_open: { label: "Froid, plage ouverte", icon: "mdi:clock-check-outline", color: "#37b24d" },
  cold_sun: { label: "Froid ensoleillé", icon: "mdi:weather-sunny-alert", color: "#fab005" },
  night: { label: "Nuit", icon: "mdi:weather-night", color: "#5c7cfa" },
  waiting: { label: "En attente", icon: "mdi:timer-sand", color: "#1098ad" },
  paused: { label: "En pause", icon: "mdi:pause-circle-outline", color: "#868e96" },
};
const UNKNOWN_RULE = { label: "Indisponible", icon: "mdi:help-circle-outline", color: "#868e96" };

// Situation des volets : seules les anomalies sont mises en avant.
const COVER_STATUS = {
  a_la_cible: { label: "À la cible", color: "#2f9e44" },
  ordre_envoye: { label: "Ordre envoyé", color: "#1c7ed6" },
  en_mouvement: { label: "En mouvement", color: "#1c7ed6" },
  deplace_manuellement: { label: "Déplacé à la main", color: "#f08c00" },
  fermeture_bloquee: { label: "Fermeture bloquée", color: "#e03131" },
  indisponible: { label: "Indisponible", color: "#e03131" },
  sans_ordre: { label: "Aucun ordre", color: "#868e96" },
  position_non_geree: { label: "Position non gérée", color: "#f08c00" },
  non_verifiable: { label: "Non vérifiable", color: "#868e96" },
  en_attente: { label: "En attente", color: "#868e96" },
};

// Formats de la carte : complet, une ligne par groupe, ou tuile d'un seul groupe.
const LAYOUTS = { full: "Complet", compact: "Compact", tile: "Tuile" };

const DEFAULTS = { layout: "full", illustration: true, show_timeline: true, show_next: true, show_covers: false };

const LABELS = {
  layout: "Format",
  title: "Titre",
  entities: "Groupes (capteurs « Règle active »)",
  illustration: "Illustration",
  show_timeline: "Frise de la journée",
  show_next: "Prochain changement",
  show_covers: "Détail des volets",
};
const HELPERS = {
  layout: "Compact : une ligne par groupe. Tuile : un seul groupe, le premier de la liste.",
  entities: "Laisser vide pour afficher tous les groupes.",
  illustration: "Format complet uniquement.",
  show_timeline: "Format complet uniquement.",
  show_covers: "Format complet uniquement.",
};

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const minutesOf = (hhmm) => {
  const [h, m] = String(hhmm || "").split(":").map(Number);
  return Number.isFinite(h) && Number.isFinite(m) ? h * 60 + m : null;
};

const pad = (n) => String(n).padStart(2, "0");
const hhmm = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;

/** « dans 2 h 10 », « dans 5 min », « maintenant ». */
function relative(date, now) {
  const mins = Math.round((date - now) / 60000);
  if (mins <= 0) return "maintenant";
  if (mins < 60) return `dans ${mins} min`;
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return `dans ${h} h${m ? ` ${pad(m)}` : ""}`;
}

// Prochain mouvement en clair : heure exacte, estimée d'après les jours précédents
// ou la course du soleil, ou seuil de lumière attendu quand l'heure estimée est
// dépassée. `at` formate une heure ; `luminosite` vient des détails du capteur de règle.
const MOVES = {
  chaleur: { label: (e) => `Fermeture à ${e.cible} %`, hint: "journée chaude, soleil sur la façade" },
  fin_chaleur: { label: () => "Réouverture", hint: "le soleil quitte la façade" },
  soleil_froid: { label: () => "Ouverture", hint: "soleil sur la façade, si le ciel est dégagé" },
  fin_soleil: { label: () => "Fermeture", hint: "le soleil quitte la façade, plus tôt s'il se voile" },
  plage_garantie: { label: () => "Ouverture", hint: "plage garantie" },
  fin_plage_garantie: { label: () => "Fermeture", hint: "fin de la plage garantie" },
};

function describeChange(e, luminosite, at) {
  const up = e.type === "ouverture";
  const date = new Date(e.heure);
  const clock = (iso) => new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  const around = at(date).replace(/\d+:\d+$/, "vers $&");
  const move = MOVES[e.motif];
  const hints = [];
  let when = at(date);
  if (e.statut === "retard") {
    when = `${up ? "dès" : "sous"} ${luminosite?.[up ? "seuil_ouverture" : "seuil_fermeture"]} lx`;
    hints.push(e.inhabituel ? `plus ${up ? "sombre" : "clair"} que d'habitude à cette heure` : "attendue d'un moment à l'autre");
  } else if (e.statut === "estime") {
    when = around;
    hints.push(e.jours_observes
      ? `entre ${clock(e.au_plus_tot)} et ${clock(e.au_plus_tard)}, d'après ${e.jours_observes} jours`
      : `approximatif, d'après le ${up ? "lever" : "coucher"} du soleil`);
  } else if (e.statut === "borne") {
    when = `${at(date)} ${up ? "au plus tôt" : "au plus tard"}`;
    hints.push("selon la luminosité");
  } else if (e.statut === "calcule") {
    when = around;
  } else if (e.statut === "confirme") {
    hints.push(move ? "changement d'ensoleillement confirmé" : "seuil de lumière franchi");
  }
  if (move && e.statut !== "confirme") hints.push(move.hint);
  if (e.sauf_soleil) hints.push("sauf si le soleil est sur la façade");
  if (e.si_froid) hints.push("s'il fait encore froid");
  return { label: move ? move.label(e) : up ? "Ouverture" : "Fermeture", when, hint: hints.join(", ") };
}

// Ordre d'arrivée : un changement attendu d'un moment à l'autre passe en premier.
const changeOrder = (e) => (e.statut === "retard" ? 0 : new Date(e.heure).getTime());

/** « 17:05 », « demain 08:30 » ou « sam. 10:00 ». */
function dayTime(date, now) {
  const days = Math.round(
    (new Date(date).setHours(0, 0, 0, 0) - new Date(now).setHours(0, 0, 0, 0)) / 86400000,
  );
  if (days === 0) return hhmm(date);
  if (days === 1) return `demain ${hhmm(date)}`;
  return `${date.toLocaleDateString("fr-FR", { weekday: "short" })} ${hhmm(date)}`;
}

class CoverManagerCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
    this._signature = "";
  }

  // ------------------------------------------------------------ API Lovelace
  static getConfigForm() {
    return {
      schema: [
        {
          name: "layout",
          selector: { select: {
            mode: "dropdown",
            options: Object.entries(LAYOUTS).map(([value, label]) => ({ value, label })),
          } },
        },
        { name: "title", selector: { text: {} } },
        {
          name: "entities",
          selector: { entity: { multiple: true, filter: { integration: DOMAIN, domain: "sensor" } } },
        },
        {
          type: "grid",
          name: "",
          schema: ["illustration", "show_timeline", "show_next", "show_covers"].map(
            (name) => ({ name, selector: { boolean: {} } }),
          ),
        },
      ],
      computeLabel: (s) => LABELS[s.name],
      computeHelper: (s) => HELPERS[s.name],
    };
  }

  static getStubConfig() {
    return { ...DEFAULTS };
  }

  setConfig(config) {
    if (config.entities != null && !Array.isArray(config.entities)) {
      throw new Error("« entities » doit être une liste de capteurs « Règle active ».");
    }
    if (config.layout != null && !Object.hasOwn(LAYOUTS, config.layout)) {
      throw new Error(`« layout » doit valoir ${Object.keys(LAYOUTS).join(", ")}.`);
    }
    this._config = { ...DEFAULTS, ...config };
    this._signature = "";
    if (this._hass) this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    if (this._config?.layout === "tile") return 1;
    if (this._config?.layout === "compact") return Math.max(1, this._groups().length);
    return 2 + this._groups().length * (this._config?.show_covers ? 3 : 2);
  }

  getGridOptions() {
    if (this._config?.layout === "tile") return { columns: 6, rows: 1, min_columns: 4, min_rows: 1 };
    if (this._config?.layout === "compact") return { columns: 12, min_columns: 6, min_rows: 1 };
    return { columns: 12, min_columns: 6, min_rows: 3 };
  }

  connectedCallback() {
    // Le compte à rebours avance même sans changement d'état.
    this._timer = setInterval(() => this._render(), 30000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  // ---------------------------------------------------------------- données
  /** Groupes affichés : capteur « Règle active », interrupteur et nom de l'appareil. */
  _groups() {
    const hass = this._hass;
    if (!hass) return [];
    const registry = Object.values(hass.entities || {}).filter((e) => e.platform === DOMAIN);
    const sensors = this._config?.entities?.length
      ? this._config.entities
      : registry.filter((e) => e.entity_id.startsWith("sensor.")).map((e) => e.entity_id);
    const groups = sensors.map((id) => {
      const entry = hass.entities?.[id];
      const device = entry?.device_id ? hass.devices?.[entry.device_id] : undefined;
      // L'appareil a aussi les interrupteurs Journée chaude et Journée froide.
      const switches = registry.filter(
        (e) => e.device_id && e.device_id === entry?.device_id && e.entity_id.startsWith("switch."),
      );
      const sw = switches.find((e) => e.entity_id.includes("automatisme")) || switches[0];
      const state = hass.states[id];
      return {
        id,
        name: device?.name_by_user || device?.name || state?.attributes.friendly_name || id,
        state,
        switchId: sw?.entity_id,
        switchState: sw ? hass.states[sw.entity_id] : undefined,
      };
    });
    // Ordre choisi dans la configuration, sinon alphabétique.
    return this._config?.entities?.length
      ? groups
      : groups.sort((a, b) => a.name.localeCompare(b.name, "fr"));
  }

  _coverName(id) {
    const st = this._hass.states[id];
    return st?.attributes.friendly_name || id;
  }

  // ---------------------------------------------------------------- rendu
  _render() {
    if (!this._hass || !this._config) return;
    const groups = this._groups();
    const now = new Date();
    const sun = this._hass.states["sun.sun"];
    const dark = !!this._hass.themes?.darkMode;
    // Ne redessiner qu'en cas de changement visible : états, minute, thème.
    const signature = JSON.stringify([
      groups.map((g) => [g.state?.state, g.state?.attributes, g.switchState?.state]),
      sun?.state, dark, hhmm(now),
      this._config.show_covers
        ? groups.flatMap((g) => (g.state?.attributes.volets || []).map((v) => this._coverName(v.entity_id)))
        : 0,
    ]);
    if (signature === this._signature) return;
    this._signature = signature;

    const night = sun ? sun.state === "below_horizon" : now.getHours() < 7 || now.getHours() >= 20;
    // Le <ha-card> est créé une seule fois : le recréer à chaque rendu lui ferait
    // perdre les styles que le thème (ou card-mod) lui a appliqués.
    if (!this._card) {
      this.shadowRoot.innerHTML = `<style>${STYLES}</style><ha-card></ha-card>`;
      this._card = this.shadowRoot.querySelector("ha-card");
    }
    this._card.classList.toggle("dark", dark);
    const layout = this._config.layout;
    this._card.classList.toggle("tile", layout === "tile");
    if (layout !== "full") {
      this._card.innerHTML = !groups.length ? `<div class="groups">${this._empty()}</div>`
        : layout === "tile" ? this._tile(groups[0], now) : this._compact(groups, now);
      return;
    }
    this._card.innerHTML = `
        ${this._header(groups, now, night)}
        <div class="groups">
          ${groups.length ? groups.map((g) => this._group(g, now)).join("") : this._empty()}
        </div>`;
  }

  _empty() {
    return `<div class="empty"><ha-icon icon="mdi:window-shutter-alert"></ha-icon>
      <span>Aucun groupe Simple Cover Manager trouvé.</span></div>`;
  }

  /** Bandeau illustré : synthèse, prochain changement et scène jour/nuit. */
  _header(groups, now, night) {
    const cfg = this._config;
    const title = cfg.title ?? "Volets";
    const counts = {};
    groups.forEach((g) => { counts[g.state?.state] = (counts[g.state?.state] || 0) + 1; });
    const parts = [`${groups.length} groupe${groups.length > 1 ? "s" : ""}`];
    for (const key of ["heat", "cold", "cold_sun", "cold_open", "paused", "waiting"]) {
      if (counts[key]) parts.push(`${counts[key]} ${RULES[key].label.toLowerCase()}`);
    }
    // Prochain changement, tous groupes confondus.
    const changes = groups
      .filter((g) => g.state?.state !== "paused")
      .flatMap((g) => (g.state?.attributes.prochains_changements || []).map((e) => ({ ...e, group: g.name, lux: g.state.attributes.details?.luminosite })))
      .map((e) => ({ ...e, date: new Date(e.heure) }))
      .filter((e) => e.date > now)
      .sort((a, b) => changeOrder(a) - changeOrder(b))
      .map((e) => ({ ...e, text: describeChange(e, e.lux, (d) => dayTime(d, now)) }));
    const [next] = changes;
    // Groupes concernés par ce même mouvement, à la même heure.
    const same = changes.filter((e) => e.text.label === next.text.label && e.text.when === next.text.when);
    const who = same.length < 2 ? next?.group : same.length === groups.length ? "Tous les groupes" : `${same.length} groupes`;

    // La scène montre l'ouverture moyenne des volets pilotés.
    const targets = groups.map((g) => g.state?.attributes.position_cible).filter((t) => t != null);
    const avg = targets.length ? targets.reduce((a, b) => a + b, 0) / targets.length : night ? 0 : 100;
    const hot = !!counts.heat;
    const art = cfg.illustration !== false;

    return `<div class="hdr ${art ? "art" : "plain"} ${night ? "night" : "day"}">
      <div class="title">
        <div class="badge" style="--c:${hot ? RULES.heat.color : night ? RULES.night.color : RULES.day.color}">
          <ha-icon icon="mdi:window-shutter-auto"></ha-icon></div>
        <div class="txt">
          ${title ? `<div class="name">${esc(title)}</div>` : ""}
          <div class="sub">${esc(parts.join(" · "))}</div>
          ${next ? `<div class="next"><ha-icon icon="${next.type === "ouverture" ? "mdi:arrow-up" : "mdi:arrow-down"}"></ha-icon>
            ${esc(who)} · ${esc(next.text.label.toLowerCase())} ${esc(next.text.when)}</div>` : ""}
        </div>
      </div>
      ${art ? this._scene(avg, night, hot) : ""}
      ${art ? '<div class="ground"></div>' : ""}
    </div>`;
  }

  /** Façade avec un volet qui descend selon l'ouverture moyenne, soleil ou lune. */
  _scene(avg, night, hot) {
    const closed = Math.max(0, Math.min(1, 1 - avg / 100));
    const slats = Array.from({ length: 9 }, (_, i) =>
      `<line x1="58" x2="96" y1="${41 + i * 4}" y2="${41 + i * 4}"/>`).join("");
    const sky = night
      ? `<g class="moon"><path d="M30 14a11 11 0 1 0 9 17a9 9 0 1 1 -9 -17z"/></g>
         <g class="stars"><circle cx="12" cy="12" r="1.2"/><circle cx="46" cy="8" r="1"/><circle cx="20" cy="34" r="0.9"/></g>`
      : `<g class="sun ${hot ? "hot" : ""}" transform="translate(26 24)">
           <g class="rays">${Array.from({ length: 8 }, (_, i) =>
             `<line x1="0" y1="-14" x2="0" y2="-19" transform="rotate(${i * 45})"/>`).join("")}</g>
           <circle r="10"/></g>`;
    return `<svg class="scene" viewBox="0 0 120 90" aria-hidden="true">
      ${sky}
      <polygon class="roof" points="44,30 77,10 112,30"/>
      <rect class="wall" x="48" y="29" width="60" height="61"/>
      <rect class="glass" x="58" y="40" width="38" height="36" rx="1.5"/>
      <clipPath id="win"><rect x="58" y="40" width="38" height="36" rx="1.5"/></clipPath>
      <g clip-path="url(#win)">
        <g class="shutter" style="transform: translateY(${(-36 * (1 - closed)).toFixed(1)}px)">
          <rect x="58" y="40" width="38" height="36"/>${slats}
        </g>
      </g>
      <rect class="box" x="56" y="36" width="42" height="5" rx="1"/>
      <rect class="frame" x="58" y="40" width="38" height="36" rx="1.5"/>
      <rect class="sill" x="55" y="76" width="44" height="3" rx="1"/>
    </svg>`;
  }

  _group(g, now) {
    const st = g.state;
    if (!st || st.state === "unavailable" || st.state === "unknown") {
      return `<div class="group" style="--c:${UNKNOWN_RULE.color}">
        <div class="row">${this._badge(UNKNOWN_RULE)}
          <div class="grow"><div class="gname">${esc(g.name)}</div>
          <div class="reason">Groupe indisponible</div></div></div></div>`;
    }
    const a = st.attributes;
    const rule = RULES[st.state] || UNKNOWN_RULE;
    const paused = st.state === "paused";
    const target = a.position_cible;
    const covers = a.volets || [];
    const known = covers.map((v) => v.position).filter((p) => p != null);
    const avg = known.length ? Math.round(known.reduce((x, y) => x + y, 0) / known.length) : null;
    const pill = `${rule.label}${target != null ? ` · ${target} %` : ""}`;
    const toggle = g.switchId ? `<button class="round" data-action="toggle" data-entity="${esc(g.switchId)}"
        title="${paused ? "Réactiver l'automatisme" : "Mettre en pause"}" aria-label="${paused ? "Réactiver" : "Pause"}">
        <ha-icon icon="${paused ? "mdi:play" : "mdi:pause"}"></ha-icon></button>` : "";

    return `<div class="group ${paused ? "is-paused" : ""}" style="--c:${rule.color}">
      <div class="row">
        <button class="hit" data-action="more-info" data-entity="${esc(g.id)}" aria-label="Détails ${esc(g.name)}">
          ${this._badge(rule, st.state)}
          <span class="grow">
            <span class="gname">${esc(g.name)}</span>
            <span class="reason" title="${esc(a.raison)}">${esc(a.raison || "")}</span>
          </span>
        </button>
        <span class="pill">${esc(pill)}</span>
        ${toggle}
      </div>
      ${paused ? "" : this._position(avg, target)}
      ${!paused && this._config.show_timeline ? this._timeline(a, now) : ""}
      ${this._chips(a, now, paused)}
      ${this._config.show_covers ? this._covers(covers) : ""}
    </div>`;
  }

  /** Résumé d'un groupe pour les formats réduits. */
  _summary(g, now) {
    const a = g.state?.attributes || {};
    const rule = RULES[g.state?.state] || UNKNOWN_RULE;
    const paused = g.state?.state === "paused";
    const known = (a.volets || []).map((v) => v.position).filter((p) => p != null);
    const position = known.length
      ? Math.round(known.reduce((x, y) => x + y, 0) / known.length) : a.position_cible ?? null;
    const event = this._config.show_next && !paused
      ? (a.prochains_changements || []).find((e) => new Date(e.heure) > now) : null;
    let next = "";
    if (event) {
      const { label, when, hint } = describeChange(event, a.details?.luminosite, (d) => dayTime(d, now));
      const title = `${label} ${when}${hint ? ` : ${hint}` : ""}`;
      next = `<span class="move" title="${esc(title)}"><ha-icon role="img" aria-label="${esc(label)}"
        icon="mdi:arrow-${event.type === "ouverture" ? "up" : "down"}"></ha-icon>${esc(when)}</span>`;
    }
    const names = (a.fermeture_bloquee_par || []).map((id) => this._coverName(id)).join(", ");
    // Une ouverture n'est un problème que si elle retient vraiment un volet.
    const held = (a.volets || []).some((v) => v.statut === "fermeture_bloquee");
    return {
      rule, paused, position, next,
      blocked: held ? `Fermeture bloquée${names ? ` par ${names}` : ""}` : "",
      reason: a.raison || "",
    };
  }

  _pauseButton(g, paused) {
    if (!g.switchId) return "";
    const label = `${paused ? "Réactiver l'automatisme" : "Mettre en pause"} : ${g.name}`;
    return `<button class="round" data-action="toggle" data-entity="${esc(g.switchId)}" title="${esc(label)}" aria-label="${esc(label)}">
      <ha-icon icon="${paused ? "mdi:play" : "mdi:pause"}"></ha-icon></button>`;
  }

  /** Format compact : une ligne par groupe. */
  _compact(groups, now) {
    const title = this._config.title;
    return `${title ? `<div class="c-title">${esc(title)}</div>` : ""}
      <div class="c-list">${groups.map((g) => {
        const s = this._summary(g, now);
        return `<div class="c-row" style="--c:${s.rule.color}">
          <button class="hit" data-action="more-info" data-entity="${esc(g.id)}" title="${esc(s.reason)}">
            ${this._badge(s.rule, g.state?.state)}
            <span class="c-main"><span class="gname">${esc(g.name)}</span>${s.next}</span>
            ${s.blocked ? `<ha-icon class="alert" icon="mdi:window-open-variant" role="img" aria-label="${esc(s.blocked)}" title="${esc(s.blocked)}"></ha-icon>` : ""}
            <span class="pill"><span class="${s.position != null ? "lbl" : ""}">${esc(s.rule.label)}${s.position != null ? " ·&nbsp;" : ""}</span>${s.position != null ? `${s.position} %` : ""}</span>
          </button>
          ${this._pauseButton(g, s.paused)}
        </div>`;
      }).join("")}</div>`;
  }

  /** Format tuile : un groupe, à la taille des tuiles de Home Assistant. */
  _tile(g, now) {
    const s = this._summary(g, now);
    const label = s.paused || s.position == null || g.state?.state === "waiting" ? s.rule.label : "";
    const state = [label, s.position != null ? `${s.position} %` : ""].filter(Boolean).join(" · ");
    return `<div class="t-row" style="--c:${s.rule.color}">
      <button class="hit" data-action="more-info" data-entity="${esc(g.id)}" title="${esc(s.blocked || s.reason)}">
        ${this._badge(s.rule, g.state?.state)}
        <span class="grow"><span class="gname">${esc(this._config.title || g.name)}</span>
          <span class="t-state">${s.blocked ? `<span class="alert">Fermeture bloquée</span>`
            : `<span>${esc(state)}</span>${s.next}`}</span></span>
      </button>
      ${this._pauseButton(g, s.paused)}
    </div>`;
  }

  _badge(rule, state) {
    return `<span class="badge ${state === "heat" ? "pulse" : ""}"><ha-icon icon="${rule.icon}"></ha-icon></span>`;
  }

  /** Position moyenne réelle (barre) et position cible (repère). */
  _position(avg, target) {
    if (avg == null && target == null) return "";
    const shown = avg ?? target;
    return `<div class="pos" title="Ouverture moyenne ${shown} %${target != null ? `, cible ${target} %` : ""}">
      <div class="track"><i style="width:${shown}%"></i>
        ${target != null && target !== shown ? `<b style="left:${target}%"></b>` : ""}</div>
      <span class="pct">${shown} %</span>
    </div>`;
  }

  /**
   * Journée sur 24 h : plage d'ouverture, soleil sur la façade et plage garantie,
   * mouvements passés (pleins) et prévus (creux), repère de l'heure actuelle.
   */
  _timeline(a, now) {
    const { plage_horaire: plage, frise, luminosite } = a.details || {};
    const open = minutesOf(plage?.ouverture);
    const close = minutesOf(plage?.fermeture);
    if (open == null || close == null) return "";
    const pct = (m) => ((m / 1440) * 100).toFixed(2);
    // Étiquettes gardées dans la carte, même pour une plage qui touche minuit.
    const lbl = (m) => Math.min(92, Math.max(8, (m / 1440) * 100)).toFixed(2);
    const cur = now.getHours() * 60 + now.getMinutes();
    const valid = close > open;
    const strip = (spans, cls) => spans.map(([from, to]) => {
      const start = minutesOf(from);
      return `<i class="${cls}" style="left:${pct(start)}%;width:${pct(minutesOf(to) - start)}%"></i>`;
    }).join("");
    const sun = frise?.soleil || [];
    const held = frise?.garantie ? [frise.garantie] : [];
    const today = (e) => new Date(e.heure).toDateString() === now.toDateString();
    const mark = (e, title, cls) => {
      const d = new Date(e.heure);
      return `<span class="tl-mark ${cls}" style="left:${pct(d.getHours() * 60 + d.getMinutes())}%;--k:${e.type === "ouverture" ? RULES.day.color : RULES.night.color}"
        role="img" aria-label="${esc(title)}" title="${esc(title)}"></span>`;
    };
    const marks = [
      ...(a.journal || []).filter((e) => (e.type === "ouverture" || e.type === "fermeture") && today(e))
        .map((e) => mark(e, `${hhmm(new Date(e.heure))} : ${e.type} à ${e.cible} %, ${e.raison}`, "done")),
      // « retard » : l'heure n'est qu'une borne, rien à placer sur la frise.
      ...(a.prochains_changements || []).filter((e) => e.statut !== "retard" && today(e) && new Date(e.heure) > now)
        .map((e) => {
          const { label, when } = describeChange(e, luminosite, (d) => dayTime(d, now));
          return mark(e, `Prévu : ${label.toLowerCase()} ${when}`, "");
        }),
    ].join("");
    const key = (cls, text, spans) => (spans.length
      ? `<span><i class="${cls}"></i>${esc(text)} ${spans.map((s) => esc(s.join("–"))).join(", ")}</span>` : "");
    return `<div class="tl" aria-label="Plage d'ouverture ${esc(plage.ouverture)}–${esc(plage.fermeture)}">
      <div class="tl-bar">
        ${valid ? `<i class="tl-day" style="left:${pct(open)}%;width:${pct(close - open)}%"></i>` : ""}
        ${marks}
        <b class="tl-now" style="left:${pct(cur)}%"></b>
      </div>
      ${sun.length || held.length ? `<div class="tl-strips">${strip(sun, "k-sun")}${strip(held, "k-open")}</div>` : ""}
      <div class="tl-lbl">
        ${valid ? `<span style="left:${lbl(open)}%">${plage.ouverture_soleil ? '<ha-icon icon="mdi:weather-sunset-up"></ha-icon>' : ""}${esc(plage.ouverture)}</span>
        <span style="left:${lbl(close)}%">${plage.fermeture_soleil ? '<ha-icon icon="mdi:weather-sunset-down"></ha-icon>' : ""}${esc(plage.fermeture)}</span>`
          : "<span class=\"none\">Fermés toute la journée</span>"}
      </div>
      ${sun.length || held.length ? `<div class="tl-key">${key("k-sun", "Soleil sur la façade", sun)}${key("k-open", "Ouverture garantie", held)}</div>` : ""}
    </div>`;
  }

  /** Prochains changements, confirmation lumineuse, chaleur et blocages. */
  _chips(a, now, paused) {
    const chips = [];
    const chip = (icon, text, color, title = "") =>
      `<span class="chip" style="${color ? `--k:${color}` : ""}" ${title ? `title="${esc(title)}"` : ""}>
        <ha-icon icon="${icon}"></ha-icon>${esc(text)}</span>`;

    if (a.fermeture_bloquee_par?.length) {
      const names = a.fermeture_bloquee_par.map((id) => this._coverName(id)).join(", ");
      chips.push(chip("mdi:window-open-variant", `Fermeture bloquée · ${names}`, "#e03131"));
    }
    if (paused) {
      chips.push(chip("mdi:hand-back-left-outline", "Aucun ordre tant que l'automatisme est en pause", ""));
      return `<div class="chips">${chips.join("")}</div>`;
    }
    const d = a.details || {};
    if (d.confirmation?.echeance) {
      const due = new Date(d.confirmation.echeance);
      chips.push(chip(
        d.confirmation.vers === "jour" ? "mdi:weather-sunny" : "mdi:weather-night",
        `Passage ${d.confirmation.vers === "jour" ? "au jour" : "à la nuit"} ${relative(due, now)}`, "#1098ad",
        `Confirmation lumineuse en cours, prévue à ${hhmm(due)}`,
      ));
    }
    if (this._config.show_next) {
      for (const e of a.prochains_changements || []) {
        const date = new Date(e.heure);
        if (!(date > now)) continue;
        const up = e.type === "ouverture";
        const icon = e.soleil ? (up ? "mdi:weather-sunset-up" : "mdi:weather-sunset-down")
          : (up ? "mdi:arrow-up-bold" : "mdi:arrow-down-bold");
        const { label, when, hint } = describeChange(e, d.luminosite, (t) => dayTime(t, now));
        chips.push(chip(
          icon, `${label} ${when}`,
          up ? RULES.day.color : RULES.night.color,
          [e.statut === "retard" ? "" : relative(date, now), hint].filter(Boolean).join(" — "),
        ));
      }
    }
    const heat = d.chaleur;
    if (heat?.journee_chaude) {
      chips.push(chip(
        "mdi:thermometer-high",
        `Journée chaude · ${Math.round(heat.max_prevu)} °C${heat.facade_ensoleillee ? " · soleil sur la façade" : ""}`,
        RULES.heat.color,
        `Seuil ${heat.seuil} °C`,
      ));
    }
    const cold = d.froid;
    if (cold?.journee_froide) {
      chips.push(chip(
        "mdi:snowflake",
        `Froid${cold.temperature != null ? ` · ${Math.round(cold.temperature)} °C` : ""}${cold.facade_ensoleillee ? " · soleil sur la façade" : ""}`,
        RULES.cold.color,
        `Seuil ${cold.seuil} °C (température actuelle) · fermeture ${d.luminosite ? "à la nuit (luminosité)" : "au coucher du soleil"}${cold.plage_ouverte ? ` · ouvert ${cold.plage_ouverte}` : ""}`,
      ));
    }
    return chips.length ? `<div class="chips">${chips.join("")}</div>` : "";
  }

  _covers(covers) {
    if (!covers.length) return "";
    return `<div class="covers">${covers.map((v) => {
      const s = COVER_STATUS[v.statut] || { label: v.statut || "", color: "#868e96" };
      return `<button class="cover" data-action="more-info" data-entity="${esc(v.entity_id)}" style="--k:${s.color}">
        <span class="cname">${esc(this._coverName(v.entity_id))}</span>
        <span class="mini"><i style="width:${v.position ?? 0}%"></i></span>
        <span class="cpos">${v.position != null ? `${v.position} %` : "—"}</span>
        <span class="dot" title="${esc(s.label)}"></span>
      </button>`;
    }).join("")}</div>`;
  }

  // ---------------------------------------------------------------- actions
  _onClick(ev) {
    const el = ev.composedPath().find((n) => n.dataset?.action);
    if (!el || !this._hass) return;
    const entityId = el.dataset.entity;
    if (el.dataset.action === "toggle") {
      this._hass.callService("switch", "toggle", { entity_id: entityId });
    } else if (el.dataset.action === "more-info") {
      this.dispatchEvent(new CustomEvent("hass-more-info", {
        detail: { entityId }, bubbles: true, composed: true,
      }));
    }
  }
}

const STYLES = `
  :host { display: block; min-width: 0; }
  ha-card {
    display: block; overflow: hidden; container-type: inline-size;
    --muted: var(--secondary-text-color, #727272);
    --tile: var(--secondary-background-color, rgba(127,127,127,.13));
  }
  [style*="--c"] {
    --ink: color-mix(in srgb, var(--c) 70%, var(--primary-text-color, #212121));
    --wash: color-mix(in srgb, var(--c) 15%, var(--card-background-color, #fff));
  }
  ha-icon { --mdc-icon-size: 16px; display: inline-flex; }
  button { font: inherit; color: inherit; background: none; border: 0; padding: 0; cursor: pointer; text-align: left; }
  button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; border-radius: 8px; }

  /* ---- Bandeau illustré */
  .hdr { position: relative; min-height: 96px; overflow: hidden; }
  .hdr.plain { min-height: 0; }
  .hdr.art.day { background: linear-gradient(#dcecf9, #f6efe2); }
  .hdr.art.night { background: linear-gradient(#34426a, #222b45); color: #eef1fb; --muted: rgba(238,241,251,.72); }
  .dark .hdr.art.day { background: linear-gradient(#2a3b52, #3a3328); color: #eef1fb; --muted: rgba(238,241,251,.72); }
  .dark .hdr.art.night { background: linear-gradient(#18202e, #10151f); color: #eef1fb; --muted: rgba(238,241,251,.68); }
  .title { position: relative; z-index: 1; display: flex; gap: 12px; align-items: flex-start; padding: 14px 130px 18px 14px; }
  .hdr.plain .title { padding-right: 14px; padding-bottom: 6px; }
  .badge {
    flex: none; width: 40px; height: 40px; border-radius: 50%;
    display: grid; place-items: center; background: var(--wash); color: var(--ink);
  }
  .badge ha-icon { --mdc-icon-size: 22px; }
  .hdr .badge { box-shadow: 0 1px 3px rgba(0,0,0,.12); }
  .name { font-size: 16px; font-weight: 700; line-height: 20px; }
  .sub { font-size: 12px; line-height: 19px; color: var(--muted); }
  .next { display: flex; gap: 4px; align-items: center; margin-top: 2px; font-size: 12px; font-weight: 600; line-height: 18px; }
  .next ha-icon { --mdc-icon-size: 14px; }
  .scene { position: absolute; right: 6px; bottom: 6px; width: 118px; height: 88px; filter: drop-shadow(0 2px 2px rgba(0,0,0,.14)); }
  .ground { position: absolute; left: 0; right: 0; bottom: 0; height: 7px; background: linear-gradient(#9cc27a, #7aa35a); }
  .night .ground, .dark .ground { background: linear-gradient(#3d5232, #2c3c25); }
  .wall { fill: #f1e2cc; } .roof { fill: #c46d3b; }
  .glass { fill: #bfe2f5; } .frame { fill: none; stroke: #fff; stroke-width: 2; }
  .box, .sill { fill: #e2d2b9; }
  .shutter rect { fill: #d8dde3; } .shutter line { stroke: #b4bcc6; stroke-width: 1; }
  .night .wall, .dark .wall { fill: #4a4f5a; } .night .roof, .dark .roof { fill: #7a4329; }
  .night .glass { fill: #ffd27a; } .night .frame, .dark .frame { stroke: #c9ced8; }
  .night .box, .night .sill, .dark .box, .dark .sill { fill: #5d636f; }
  .night .shutter rect, .dark .shutter rect { fill: #7d8592; } .night .shutter line, .dark .shutter line { stroke: #646b78; }
  .sun circle { fill: #ffc533; } .sun .rays line { stroke: #ffc533; stroke-width: 2.4; stroke-linecap: round; }
  .sun.hot circle { fill: #ff8a2b; } .sun.hot .rays line { stroke: #ff8a2b; }
  .moon path { fill: #f4f1dc; } .stars circle { fill: #fff; }

  /* ---- Groupes */
  .groups { display: grid; gap: 8px; padding: 12px; grid-template-columns: repeat(auto-fill, minmax(min(100%, 280px), 1fr)); }
  .group { background: var(--tile); border-radius: 10px; padding: 10px 12px; display: grid; gap: 8px; min-width: 0; }
  .group.is-paused { opacity: .85; }
  .row { display: flex; gap: 8px; align-items: center; min-width: 0; }
  .hit { display: flex; gap: 10px; align-items: center; flex: 1; min-width: 0; }
  .group .badge { width: 36px; height: 36px; }
  .group .badge ha-icon { --mdc-icon-size: 20px; }
  .grow { flex: 1; min-width: 0; display: grid; }
  .gname { font-size: 14px; font-weight: 700; line-height: 18px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .reason { font-size: 12px; line-height: 16px; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .pill {
    flex: none; box-sizing: border-box; padding: 3px 9px; border-radius: 20px;
    color: var(--ink); background: var(--wash);
    border: 1px solid color-mix(in srgb, var(--c) 35%, transparent);
    font-size: 12px; font-weight: 600; line-height: 16px; white-space: nowrap;
  }
  .pill::before { content: ""; display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: var(--c); margin-right: 6px; vertical-align: 1px; }
  .round {
    flex: none; width: 32px; height: 32px; border-radius: 50%; display: grid; place-items: center;
    border: 1px solid color-mix(in srgb, var(--c) 45%, transparent);
    background: color-mix(in srgb, var(--c) 9%, transparent); color: var(--ink);
  }
  .round:hover { background: color-mix(in srgb, var(--c) 18%, transparent); }

  .pos { display: flex; gap: 10px; align-items: center; }
  .track { position: relative; flex: 1; height: 6px; border-radius: 5px; background: color-mix(in srgb, currentColor 10%, transparent); }
  .track i { display: block; height: 100%; border-radius: 5px; background: var(--c); }
  .track b { position: absolute; top: -3px; width: 2px; height: 12px; margin-left: -1px; border-radius: 1px; background: var(--ink); }
  .pct { font-size: 12px; font-weight: 600; color: var(--muted); min-width: 36px; text-align: right; font-variant-numeric: tabular-nums; }

  .tl-bar { position: relative; height: 10px; border-radius: 5px; background: color-mix(in srgb, #5c7cfa 16%, transparent); }
  .tl-day { position: absolute; top: 0; bottom: 0; border-radius: 5px; background: linear-gradient(90deg, color-mix(in srgb, #f59f00 55%, transparent), color-mix(in srgb, #f59f00 35%, transparent)); }
  .tl-now { position: absolute; top: -3px; width: 4px; height: 16px; margin-left: -2px; border-radius: 2px; background: var(--primary-text-color, #212121); box-shadow: 0 0 0 2px var(--tile); }
  .tl-mark { position: absolute; top: 1px; width: 8px; height: 8px; margin-left: -4px; box-sizing: border-box; border-radius: 50%; border: 2px solid var(--k); background: var(--card-background-color, #fff); }
  .tl-mark.done { background: var(--k); }
  .tl-strips { position: relative; height: 7px; margin-top: 3px; }
  .tl-strips i { position: absolute; height: 3px; border-radius: 2px; }
  .tl-strips .k-open { top: 4px; }
  .k-sun { background: #f76707; } .k-open { background: #37b24d; }
  .tl-key { display: flex; flex-wrap: wrap; gap: 2px 12px; margin-top: 3px; font-size: 11px; line-height: 16px; color: var(--muted); font-variant-numeric: tabular-nums; }
  .tl-key i { display: inline-block; width: 10px; height: 3px; border-radius: 2px; margin-right: 5px; vertical-align: 3px; }
  .tl-lbl { position: relative; height: 16px; margin-top: 3px; font-size: 11px; color: var(--muted); font-variant-numeric: tabular-nums; }
  .tl-lbl span { position: absolute; transform: translateX(-50%); display: inline-flex; gap: 2px; align-items: center; white-space: nowrap; }
  .tl-lbl span.none { position: static; transform: none; }
  .tl-lbl ha-icon { --mdc-icon-size: 12px; }

  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
  .chip {
    --k: var(--muted); display: inline-flex; gap: 5px; align-items: center; padding: 3px 9px 3px 7px; border-radius: 20px;
    font-size: 12px; font-weight: 600; line-height: 16px;
    color: color-mix(in srgb, var(--k) 70%, var(--primary-text-color, #212121));
    background: color-mix(in srgb, var(--k) 12%, var(--card-background-color, #fff));
    border: 1px solid color-mix(in srgb, var(--k) 28%, transparent);
  }
  .chip ha-icon { --mdc-icon-size: 14px; color: var(--k); }

  .covers { display: grid; gap: 4px; border-top: 1px solid color-mix(in srgb, currentColor 10%, transparent); padding-top: 8px; }
  .cover { display: grid; grid-template-columns: minmax(0, 1fr) 60px 38px 8px; gap: 8px; align-items: center; font-size: 12px; padding: 2px 0; }
  .cname { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .mini { height: 4px; border-radius: 3px; background: color-mix(in srgb, currentColor 10%, transparent); overflow: hidden; }
  .mini i { display: block; height: 100%; background: var(--c); border-radius: 3px; }
  .cpos { text-align: right; color: var(--muted); font-variant-numeric: tabular-nums; }
  .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--k); }

  /* ---- Formats compact et tuile */
  .c-title { padding: 12px 14px 0; font-size: 16px; font-weight: 700; line-height: 20px; }
  .c-list { padding: 6px 12px; }
  .c-row { display: flex; gap: 10px; align-items: center; min-height: 48px; }
  .c-row + .c-row { border-top: 1px solid color-mix(in srgb, currentColor 9%, transparent); }
  .c-row .badge, .t-row .badge { width: 36px; height: 36px; }
  .c-row .badge ha-icon, .t-row .badge ha-icon { --mdc-icon-size: 20px; }
  .c-main { flex: 1; min-width: 0; display: flex; gap: 2px 12px; align-items: center; justify-content: space-between; }
  .move { flex: none; display: inline-flex; gap: 2px; align-items: center; font-size: 12px; line-height: 16px; color: var(--muted); white-space: nowrap; font-variant-numeric: tabular-nums; }
  .move ha-icon { --mdc-icon-size: 14px; }
  .alert { color: var(--error-color, #e03131); }
  ha-icon.alert { --mdc-icon-size: 18px; flex: none; }
  ha-card.tile { height: 100%; box-sizing: border-box; }
  .t-row { display: flex; gap: 8px; align-items: center; height: 100%; min-height: 56px; box-sizing: border-box; padding: 0 10px; }
  .t-state { display: flex; gap: 8px; align-items: center; min-width: 0; overflow: hidden; font-size: 12px; line-height: 16px; white-space: nowrap; }

  .empty { display: flex; gap: 8px; align-items: center; color: var(--muted); font-size: 13px; padding: 4px 2px; }

  /* ---- Animations, désactivées si l'utilisateur limite les mouvements */
  @media (prefers-reduced-motion: no-preference) {
    .sun .rays { animation: cm-spin 24s linear infinite; }
    .sun.hot .rays { animation-duration: 8s; }
    .sun.hot circle { animation: cm-glow 2s ease-in-out infinite; }
    .stars circle { animation: cm-twinkle 3s ease-in-out infinite; }
    .stars circle:nth-child(2) { animation-delay: 1s; } .stars circle:nth-child(3) { animation-delay: 2s; }
    .badge.pulse { animation: cm-pulse 2s ease-in-out infinite; }
    .tl-now { animation: cm-breathe 3s ease-in-out infinite; }
  }
  @keyframes cm-spin { to { transform: rotate(360deg); } }
  @keyframes cm-glow { 50% { opacity: .75; } }
  @keyframes cm-twinkle { 50% { opacity: .25; } }
  @keyframes cm-pulse { 50% { box-shadow: 0 0 0 5px color-mix(in srgb, var(--c) 18%, transparent); } }
  @keyframes cm-breathe { 50% { opacity: .55; } }

  /* ---- Largeur de la carte, pas de l'écran */
  @container (max-width: 360px) {
    .title { padding-right: 96px; }
    .scene { width: 88px; height: 66px; }
    .hdr .badge { display: none; }
    /* L'étiquette de règle passe sous le nom pour lui laisser la place. */
    .row { flex-wrap: wrap; }
    .hit { flex-basis: calc(100% - 40px); }
    .pill { order: 3; margin-left: 46px; }
  }
  @container (max-width: 440px) {
    /* Compact étroit : prochain mouvement sous le nom, position sans la règle. */
    .c-main { flex-direction: column; align-items: flex-start; }
    .c-main .gname, .c-main .move { max-width: 100%; }
    .c-main .move { overflow: hidden; }
    .c-row .pill { order: 0; margin-left: 0; padding: 0; border: 0; background: none; }
    .c-row .pill::before { display: none; }
    .c-row .pill .lbl { display: none; }
  }
  @container (max-width: 190px) { .t-row .round { display: none; } }
  @container (max-width: 280px) {
    .scene { opacity: .2; }
    .title { padding-right: 14px; }
    .pill { margin-left: 0; }
  }
`;

if (!customElements.get(CARD_TYPE)) {
  customElements.define(CARD_TYPE, CoverManagerCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: CARD_TYPE,
    name: "Simple Cover Manager",
    description: "Règle active, position et prochains changements de chaque groupe de volets.",
    preview: true,
    documentationURL: "https://github.com/monvoisinjeanlouis-hash/cover_manager",
  });
}
