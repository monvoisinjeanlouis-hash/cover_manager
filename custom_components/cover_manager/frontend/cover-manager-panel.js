/**
 * Panneau de gestion de Simple Cover Manager.
 *
 * Composant web autonome (aucune étape de compilation) : Home Assistant lui
 * fournit les propriétés `hass`, `narrow`, `route` et `panel`.
 * La configuration passe par l'API WebSocket `cover_manager/*` ; l'état en
 * direct (règle, cible, interrupteur) est lu dans `hass.states`.
 */

const RULES = {
  paused: { label: "En pause", icon: "mdi:pause-circle-outline", tone: "grey" },
  waiting: { label: "En attente", icon: "mdi:timer-sand", tone: "amber" },
  night: { label: "Nuit", icon: "mdi:weather-night", tone: "indigo" },
  day: { label: "Jour", icon: "mdi:white-balance-sunny", tone: "green" },
  heat: { label: "Chaleur", icon: "mdi:thermometer-high", tone: "red" },
  cold: { label: "Froid, fermé", icon: "mdi:snowflake", tone: "blue" },
  cold_open: { label: "Froid, plage ouverte", icon: "mdi:clock-check-outline", tone: "green" },
  cold_sun: { label: "Froid ensoleillé", icon: "mdi:weather-sunny-alert", tone: "amber" },
};

// Situation de chaque volet par rapport à la cible, calculée par le moteur.
const COVER_STATUS = {
  a_la_cible: { label: "À la cible", tone: "green" },
  ordre_envoye: { label: "Ordre envoyé", tone: "blue", hint: "Le volet vient de recevoir la cible et devrait se déplacer." },
  en_mouvement: { label: "En mouvement", tone: "blue" },
  deplace_manuellement: { label: "Déplacé à la main", tone: "amber", hint: "La cible a déjà été demandée : la position manuelle est respectée jusqu'au prochain changement de règle. « Réappliquer » renvoie la cible." },
  fermeture_bloquee: { label: "Fermeture bloquée", tone: "red", hint: "Une porte ou une fenêtre configurée est ouverte : la fermeture sera envoyée à sa fermeture." },
  indisponible: { label: "Indisponible", tone: "red", hint: "Le volet est absent ou indisponible : aucun ordre ne peut lui être envoyé." },
  sans_ordre: { label: "Aucun ordre", tone: "grey", hint: "Automatisme en pause ou en attente : le volet garde sa position." },
  position_non_geree: { label: "Position non gérée", tone: "amber", hint: "Ce volet sait seulement s'ouvrir ou se fermer : une position partielle ne peut pas lui être envoyée." },
  non_verifiable: { label: "Non vérifiable", tone: "grey", hint: "Le volet ne fournit pas sa position : impossible de vérifier une position partielle." },
  en_attente: { label: "En attente", tone: "grey", hint: "La cible sera envoyée à la prochaine évaluation." },
};

const CARDINALS = ["N", "NE", "E", "SE", "S", "SO", "O", "NO"];

// États météo dont l'icône ne suit pas la forme « mdi:weather-<état> ».
const WEATHER_ICONS = {
  "clear-night": "mdi:weather-night",
  partlycloudy: "mdi:weather-partly-cloudy",
  exceptional: "mdi:alert-circle-outline",
  unavailable: "mdi:cloud-off-outline",
  unknown: "mdi:cloud-off-outline",
};

// Situations de volets signalées dans l'en-tête, seulement si elles se présentent.
const COVER_ALERTS = [
  { status: "fermeture_bloquee", icon: "mdi:window-open-variant", label: "Fermeture bloquée" },
  { status: "indisponible", icon: "mdi:lan-disconnect", label: "Volets indisponibles" },
  { status: "deplace_manuellement", icon: "mdi:hand-back-right-outline", label: "Déplacés à la main" },
];

// Mesure numérique d'un état ou d'un attribut, sinon null.
const num = (v) => (v == null || v === "" || !Number.isFinite(Number(v)) ? null : Number(v));

// Description des champs, regroupés par section ; mêmes clés que les options natives.
// `inherit` : drapeau qui fait hériter la section de la configuration commune.
const SECTIONS = [
  {
    title: "Général", icon: "mdi:tag-outline",
    fields: [
      { key: "title", label: "Nom du groupe", type: "text", required: true },
    ],
  },
  {
    title: "Volets du groupe", icon: "mdi:window-shutter",
    fields: [
      { key: "covers", label: "Volets à piloter", type: "covers", domain: "cover", required: true },
    ],
  },
  {
    title: "Orientation de la façade", icon: "mdi:compass-outline",
    foldable: true,
    summary: (o) => `soleil entre ${o.azimuth_min}° et ${o.azimuth_max}°`,
    description: "Plage d'azimut du soleil dans laquelle il éclaire cette façade, utilisée par la protection chaleur et le mode froid. "
      + "Repère : 90° est, 180° sud, 270° ouest.",
    fields: [
      { key: "azimuth_min", label: "Azimut solaire min de la façade", type: "number", min: 0, max: 360, step: 1, unit: "°" },
      { key: "azimuth_max", label: "Azimut solaire max de la façade", type: "number", min: 0, max: 360, step: 1, unit: "°" },
    ],
  },
  {
    title: "Horaires", icon: "mdi:clock-outline",
    inherit: "inherit_schedule",
    // `foldable` : section repliable ; `summary` résume ses réglages quand elle est repliée.
    foldable: true,
    summary: (o) => {
      const hm = (t) => (t || "").slice(0, 5);
      const we = o.open_time_weekend || o.close_time_weekend
        ? ` · week-end ${hm(o.open_time_weekend || o.open_time)}–${hm(o.close_time_weekend || o.close_time)}` : "";
      return `${hm(o.open_time)}–${hm(o.close_time)}${we}`;
    },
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
    title: "Jour et nuit", icon: "mdi:theme-light-dark",
    inherit: "inherit_daynight",
    foldable: true,
    summary: (o) => DAYNIGHT_MODES.find((m) => m.id === dayNightMode(o))?.title || "",
    daynight: true,
    fields: [
      { key: "sun_mode", type: "hidden" },
      { key: "sunrise_offset", mode: "sun", label: "Décalage après le lever", type: "number", min: -240, max: 240, step: 1, unit: "min (négatif = avant)" },
      { key: "sunset_offset", mode: "sun", label: "Décalage après le coucher", type: "number", min: -240, max: 240, step: 1, unit: "min (négatif = avant)" },
      // `rerender` : le seuil de soleil de la journée froide dépend de ce capteur.
      { key: "lux_sensor", mode: "lux", label: "Capteur de luminosité extérieure", type: "entity", domain: "sensor", deviceClass: "illuminance", required: true, rerender: true },
      { key: "lux_open", mode: "lux", label: "Seuil d'ouverture", type: "number", min: 0, max: 100000, step: 10, unit: "lx" },
      { key: "lux_close", mode: "lux", label: "Seuil de fermeture", type: "number", min: 0, max: 100000, step: 10, unit: "lx" },
      { key: "lux_delay", mode: "lux", label: "Délai de confirmation", type: "number", min: 0, max: 120, step: 1, unit: "min" },
    ],
  },
  {
    title: "Météo et soleil", icon: "mdi:weather-partly-cloudy",
    inherit: "inherit_heat",
    foldable: true,
    summary: (o) => {
      if (!o.weather_entity) return "aucune entité météo";
      const modes = [
        o.heat_enabled ? `chaleur dès ${o.heat_threshold} °C` : "",
        o.cold_enabled ? `froid sous ${o.cold_threshold} °C` : "",
      ].filter(Boolean);
      return modes.length ? modes.join(" · ") : "journées chaude et froide désactivées";
    },
    description: "L'entité météo fournit la température maximale prévue aujourd'hui, qui décide d'une journée chaude, "
      + "et la température actuelle, qui décide du mode froid. Sans entité météo, aucun des deux modes ne s'applique.",
    // Sous-blocs affichés séparément ; les champs restent ceux de la section (même héritage).
    groups: [
      {
        title: "Journée chaude", icon: "mdi:thermometer-high", tone: "red", toggle: "heat_enabled",
        keys: ["heat_threshold", "heat_position", "min_elevation"],
        description: "Les jours de forte chaleur, les volets se ferment quand le soleil tape sur la façade, pour garder la maison au frais. "
          + "Ne s'applique que de jour, et passe avant la journée froide.",
        steps: [
          {
            title: "Quand fait-il chaud ?", icon: "mdi:thermometer-high",
            description: "La journée est chaude quand la température maximale prévue aujourd'hui atteint le seuil.",
            keys: ["heat_threshold"],
          },
          {
            title: "Quand le soleil gêne-t-il ?", icon: "mdi:weather-sunny",
            description: "Les volets se ferment quand le soleil éclaire la façade (voir l'orientation, propre à chaque groupe) "
              + "et qu'il est assez haut dans le ciel.",
            keys: ["min_elevation"],
          },
          {
            title: "Jusqu'où fermer ?", icon: "mdi:window-shutter",
            description: "Position des volets pendant la protection, pour garder la fraîcheur tout en laissant passer un peu de lumière. "
              + "Ils se rouvrent quand le soleil quitte la façade.",
            keys: ["heat_position"],
          },
        ],
      },
      {
        title: "Journée froide (bêta)", icon: "mdi:snowflake", tone: "blue", toggle: "cold_enabled",
        keys: ["cold_threshold", "outdoor_temp_sensor", "cold_lux_sensor", "cold_lux", "cold_open_enabled", "cold_open_start", "cold_open_end"],
        description: "Par temps froid, les volets restent fermés pour garder la chaleur, et ne s'ouvrent que pour laisser entrer le soleil. "
          + "Ils se ferment le soir au coucher du soleil.",
        // Étapes numérotées, chacune avec son explication ; `toggle` place l'interrupteur dans leur titre.
        steps: [
          {
            title: "Quand fait-il froid ?", icon: "mdi:thermometer-low",
            description: "Le mode froid s'active quand la température actuelle passe sous le seuil.",
            keys: ["cold_threshold", "outdoor_temp_sensor"],
          },
          {
            title: "Quand y a-t-il du soleil ?", icon: "mdi:weather-sunny",
            description: "Les volets s'ouvrent quand le soleil éclaire la façade par ciel dégagé. "
              + "Avec un capteur de luminosité, vous pouvez fixer un seuil en lux à la place. "
              + "Un capteur de soleil dédié, exposé comme la façade, remplace celui du jour et nuit.",
            // Sans aucun capteur de luminosité, le seuil de soleil est sans effet : seule la météo compte.
            descriptionNoLux: "Les volets s'ouvrent quand le soleil éclaire la façade et que la météo annonce un ciel dégagé. "
              + "Choisissez un capteur de soleil pour fixer un seuil en lux à la place.",
            keys: ["cold_lux_sensor", "cold_lux"],
          },
          {
            title: "Ouverture garantie", icon: "mdi:clock-check-outline", toggle: "cold_open_enabled",
            description: "Ouvre les volets sur cette plage, même par temps gris, pour profiter de la lumière.",
            keys: ["cold_open_start", "cold_open_end"], cols: 4,
          },
        ],
      },
    ],
    fields: [
      { key: "weather_entity", label: "Prévisions météo", type: "entity", domain: "weather" },
      // Interrupteurs affichés dans l'en-tête de leur bloc. `own` : propres au
      // groupe, jamais hérités ni réglés dans la configuration commune.
      { key: "heat_enabled", type: "hidden", own: true },
      { key: "cold_enabled", type: "hidden", own: true },
      { key: "heat_threshold", label: "Seuil de journée chaude", type: "number", min: 10, max: 45, step: 0.5, unit: "°C max prévu" },
      { key: "heat_position", label: "Position en cas de chaleur", type: "number", min: 0, max: 100, step: 5, unit: "% ouvert" },
      { key: "min_elevation", label: "Élévation solaire minimale", type: "number", min: 0, max: 90, step: 1, unit: "°" },
      { key: "cold_threshold", label: "Seuil de froid", type: "number", min: -20, max: 15, step: 0.5, unit: "°C actuels" },
      { key: "outdoor_temp_sensor", label: "Sonde de température extérieure", hint: "Facultative, sinon l'entité météo",
        type: "entity", domain: "sensor", deviceClass: "temperature" },
      // Capteur de soleil dédié ; vide, celui de la méthode jour et nuit sert.
      { key: "cold_lux_sensor", label: "Capteur de soleil", type: "entity", domain: "sensor", deviceClass: "illuminance",
        rerender: true, hint: "Facultatif, sinon celui du jour et nuit", hintNoLux: "Facultatif" },
      // Remplace l'état du ciel de l'entité météo ; sans effet sans capteur de luminosité.
      { key: "cold_lux", label: "Seuil de soleil", type: "number", min: 0, max: 200000, step: 100, unit: "lx",
        hint: "Facultatif", needsLux: true,
        hintNoLux: "Nécessite un capteur de soleil ou la méthode Capteur de luminosité (Jour et nuit)" },
      // Plage garantie facultative : interrupteur dans le titre de son étape, horaires grisés quand elle est désactivée.
      { key: "cold_open_enabled", type: "hidden" },
      { key: "cold_open_start", label: "Début", type: "time", requires: "cold_open_enabled" },
      { key: "cold_open_end", label: "Fin", type: "time", requires: "cold_open_enabled" },
    ],
  },
  {
    title: "Sécurité", icon: "mdi:shield-check-outline",
    foldable: true,
    summary: (o) => {
      const n = (o.window_sensors || []).length;
      return n ? `${n} capteur${n > 1 ? "s" : ""} d'ouverture` : "aucun capteur d'ouverture";
    },
    fields: [
      { key: "window_sensors", label: "Capteurs d'ouverture (bloquent la fermeture)", type: "entities", domain: "binary_sensor" },
    ],
  },
  {
    title: "Alertes du groupe", icon: "mdi:bell-outline",
    foldable: true,
    summary: (o) => (o.notify_enabled ? "activées" : "désactivées"),
    description: "Les destinataires et les types d'alerte se choisissent dans la configuration commune, section Notifications. "
      + "Désactivez les alertes ici pour une pièce dont la fenêtre reste souvent ouverte, par exemple.",
    fields: [
      { key: "notify_enabled", label: "Prévenir pour ce groupe", type: "boolean" },
    ],
  },
  {
    // Réglages globaux, sans surcharge par groupe (`global`).
    title: "Notifications", icon: "mdi:bell-outline",
    global: true, foldable: true, notifyTest: true,
    summary: (o) => {
      const n = (o.notify_targets || []).length;
      return n ? plural(n, "destinataire") : "aucun destinataire";
    },
    description: "Communes à tous les groupes ; chaque groupe peut couper les siennes. Sans destinataire, rien n'est envoyé. "
      + "Chaque alerte donne un seul message. Avec Telegram, il est mis à jour quand la situation est réglée.",
    groups: [
      {
        title: "Fermeture bloquée", icon: "mdi:window-open-variant", tone: "red", toggle: "notify_blocked",
        description: "Une porte ou une fenêtre ouverte empêche des volets de descendre, le soir comme en journée chaude ou froide.",
        keys: ["notify_blocked_delay"],
      },
      {
        title: "Volet indisponible", icon: "mdi:cloud-off-outline", tone: "amber", toggle: "notify_unavailable",
        description: "Un volet ne répond plus dans Home Assistant.",
        keys: ["notify_unavailable_delay"],
      },
      {
        title: "Journées chaudes et froides", icon: "mdi:thermometer", tone: "blue", toggle: "notify_modes",
        description: "À l'entrée et à la sortie de chaque mode. Un passage au froid pendant la nuit est annoncé au matin.",
        keys: [],
      },
    ],
    fields: [
      { key: "notify_targets", label: "Destinataires", type: "entities", domain: "notify" },
      { key: "notify_blocked", type: "hidden" },
      { key: "notify_blocked_delay", label: "Prévenir après", type: "number", min: 0, max: 240, step: 1, unit: "min" },
      { key: "notify_unavailable", type: "hidden" },
      { key: "notify_unavailable_delay", label: "Prévenir après", type: "number", min: 1, max: 1440, step: 1, unit: "min" },
      { key: "notify_modes", type: "hidden" },
    ],
  },
  {
    // Réglages globaux, propres à la configuration commune : ils s'appliquent à
    // tous les groupes, sans surcharge possible. Section repliée par défaut.
    title: "Réglages avancés", icon: "mdi:tune-variant",
    advanced: true,
    description: "Communs à tous les groupes. Réactivité des journées chaudes et froides. Les hystérésis et délais de confirmation évitent les allers-retours "
      + "des volets quand une mesure oscille autour d'un seuil. Les valeurs par défaut conviennent à la plupart des installations.",
    groups: [
      {
        title: "Journée chaude", icon: "mdi:thermometer-high", tone: "red",
        keys: ["heat_hysteresis"],
      },
      {
        title: "Journée froide", icon: "mdi:snowflake", tone: "blue",
        keys: ["cold_hysteresis", "cold_temp_delay", "cold_min_elevation", "cold_sun_delay", "cold_lux_hysteresis", "sunny_conditions"],
      },
      {
        title: "Prévisions météo", icon: "mdi:weather-partly-cloudy", tone: "indigo",
        keys: ["forecast_refresh"],
      },
    ],
    fields: [
      { key: "heat_hysteresis", label: "Hystérésis de sortie", type: "number", min: 0, max: 10, step: 0.5, unit: "°C sous le seuil" },
      { key: "cold_hysteresis", label: "Hystérésis de sortie", type: "number", min: 0, max: 10, step: 0.5, unit: "°C au-dessus du seuil" },
      { key: "cold_temp_delay", label: "Confirmation d'un changement de température", type: "number", min: 0, max: 240, step: 1, unit: "min" },
      { key: "cold_min_elevation", label: "Élévation solaire minimale", type: "number", min: 0, max: 45, step: 1, unit: "°" },
      { key: "cold_sun_delay", label: "Confirmation d'un changement d'ensoleillement", type: "number", min: 0, max: 120, step: 1, unit: "min" },
      { key: "cold_lux_hysteresis", label: "Soleil perdu sous", type: "number", min: 10, max: 100, step: 5, unit: "% du seuil de soleil" },
      { key: "sunny_conditions", label: "États météo considérés comme ensoleillés", type: "multi",
        hint: "Sans seuil de soleil",
        options: [
          ["sunny", "Ensoleillé"], ["partlycloudy", "Partiellement nuageux"], ["cloudy", "Nuageux"],
          ["windy", "Venteux"], ["windy-variant", "Venteux et nuageux"], ["fog", "Brouillard"], ["exceptional", "Exceptionnel"],
        ] },
      { key: "forecast_refresh", label: "Intervalle de lecture", type: "number", min: 5, max: 240, step: 1, unit: "min" },
    ],
  },
];

// Champ de la liste des volets, aussi édité depuis la carte d'état du groupe.
const COVERS_FIELD = SECTIONS.flatMap((s) => s.fields).find((f) => f.type === "covers");

// Réglages de chaque section héritable, indexés par drapeau d'héritage.
const INHERIT_KEYS = Object.fromEntries(
  SECTIONS.filter((s) => s.inherit).map((s) => [s.inherit, s.fields.filter((f) => !f.own).map((f) => f.key)]),
);
// Réglages propres au groupe placés dans une section héritable.
const OWN_KEYS = new Set(SECTIONS.flatMap((s) => s.fields.filter((f) => f.own).map((f) => f.key)));

// Réglages avancés : comparés aux valeurs par défaut pour signaler ceux qui ont été modifiés.
const ADVANCED_SECTION = SECTIONS.find((s) => s.advanced);
const sameValue = (a, b) => Array.isArray(a) || Array.isArray(b)
  ? [...(a || [])].sort().join() === [...(b || [])].sort().join()
  : Number(a) === Number(b);

const FOLD_STORAGE = "cover-manager-folded-sections";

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

const plural = (n, word) => `${n} ${word}${n > 1 ? "s" : ""}`;

// Tons [texte, fond] des pastilles et icônes, en thème clair et sombre (charte des cartes ha-*).
const TONES = {
  light: {
    red: ["#B91C1C", "#FEE2E2"], amber: ["#B45309", "#FEF3C7"], blue: ["#1D4ED8", "#DBEAFE"],
    green: ["#15803D", "#DCFCE7"], grey: ["#4B5563", "#E5E7EB"], indigo: ["#4338CA", "#E0E7FF"],
  },
  dark: {
    red: ["#FCA5A5", "#7F1D1D"], amber: ["#FBBF24", "#5B3A0A"], blue: ["#93C5FD", "#1E3A8A"],
    green: ["#4ADE80", "#14532D"], grey: ["#D1D5DB", "#374151"], indigo: ["#A5B4FC", "#312E81"],
  },
};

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

// Événements du journal : icône et ton. Ouvertures et fermetures sont des ordres envoyés.
const EVENTS = {
  ouverture: { icon: "mdi:arrow-up-bold", tone: "amber" },
  fermeture: { icon: "mdi:arrow-down-bold", tone: "indigo" },
  manuel: { icon: "mdi:hand-back-right-outline", tone: "grey" },
  bloque: { icon: "mdi:window-open-variant", tone: "red" },
  pause: { icon: "mdi:pause", tone: "grey" },
  reprise: { icon: "mdi:play", tone: "green" },
};
// Nombre d'événements affichés avant « Tout afficher ».
const JOURNAL_SHORT = 6;

// « 17:20 » → minutes depuis minuit.
const minutesOf = (text) => {
  const [h, m] = String(text || "").split(":").map(Number);
  return Number.isFinite(h) && Number.isFinite(m) ? h * 60 + m : null;
};

class CoverManagerPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._entries = null;
    this._selected = null;
    // "edit" : groupe sélectionné ; "create" : formulaire de création d'un groupe ;
    // "central" : configuration commune dont les groupes peuvent hériter,
    // onglet affiché à l'ouverture du panneau.
    this._mode = "central";
    // Réglages propres mis de côté quand une section passe en héritage.
    this._stash = {};
    this._draft = null;
    this._dirty = false;
    this._settings = null;
    this._message = null;
    this._busy = false;
    this._watched = [];
    // Entités suivies par les badges de l'en-tête, tous groupes confondus.
    this._glanceWatched = [];
    // Section des réglages avancés dépliée (repliée par défaut).
    this._advancedOpen = false;
    // Journal déplié : tous les événements conservés.
    this._journalAll = false;
    // Sections repliables repliées, par titre ; mémorisées dans le navigateur.
    try {
      this._foldedSections = new Set(JSON.parse(localStorage.getItem(FOLD_STORAGE) || "[]"));
    } catch {
      this._foldedSections = new Set();
    }
  }

  _toggleFold(title) {
    const set = this._foldedSections;
    if (!set.delete(title)) set.add(title);
    try { localStorage.setItem(FOLD_STORAGE, JSON.stringify([...set])); } catch { /* stockage indisponible */ }
    this._render();
  }

  // Home Assistant peint le conteneur du panneau avec la couleur de page : on le rend
  // transparent pour laisser voir le fond défini par le thème.
  connectedCallback() {
    const wrapper = this.parentElement;
    if (wrapper?.localName === "ha-panel-custom") wrapper.style.backgroundColor = "transparent";
  }

  // ------------------------------------------------------------ propriétés HA
  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    this.classList.toggle("dark", this._dark);
    if (!old) {
      this._load();
      return;
    }
    if (!!old.themes?.darkMode !== this._dark) {
      this._render();
      return;
    }
    // Ne redessiner l'état en direct que si une entité suivie a changé.
    if (this._watched.some((id) => old.states[id] !== hass.states[id])) {
      this._renderStatus();
      this._renderTopStatus();
    } else if (this._glanceWatched.some((id) => old.states[id] !== hass.states[id])) {
      this._renderTopStatus();
    }
  }

  set narrow(value) {
    this._narrow = value;
    this.shadowRoot.querySelector(".page")?.classList.toggle("narrow", !!value);
  }

  get _dark() {
    return Boolean(this._hass?.themes?.darkMode);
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
      // Configuration commune : sections héritables et réglages globaux ; groupe : tout sauf ces derniers.
      if (central ? !section.inherit && !section.advanced && !section.global : section.advanced || section.global) continue;
      for (const f of section.fields) {
        if (f.key === "title" || (central && f.own)) continue;
        const v = raw[f.key];
        // Un champ facultatif vide est omis, comme dans le formulaire natif.
        if (v === undefined || v === null || v === "" || (Array.isArray(v) && !v.length && !f.required && f.type !== "multi")) continue;
        options[f.key] = f.type === "time" && /^\d{2}:\d{2}$/.test(v) ? `${v}:00` : v;
      }
    }
    if (!central) for (const flag of Object.keys(INHERIT_KEYS)) options[flag] = !!raw[flag];
    return { title: (title || "").trim(), options };
  }

  async _saveCentral() {
    const { options } = this._collectOptions();
    if (this._draft._daynight === "lux" && !options.lux_sensor) {
      if (this._foldedSections.has("Jour et nuit")) this._toggleFold("Jour et nuit");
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
          : "Configuration commune enregistrée.",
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
      if (this._foldedSections.has("Jour et nuit")) this._toggleFold("Jour et nuit");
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

  // Essai vers les destinataires affichés, même s'ils ne sont pas encore enregistrés.
  async _testNotification() {
    try {
      const { errors } = await this._hass.callWS({ type: "cover_manager/notify/test", targets: this._draft.notify_targets });
      const failed = Object.entries(errors);
      if (failed.length) this._flash(`Échec : ${failed.map(([id, e]) => `${this._name(id)} (${e})`).join(", ")}`, true);
      else this._flash("Message d'essai envoyé.");
    } catch (err) {
      this._flash(`Échec : ${err.message || err}`, true);
    }
  }

  async _toggleSidebar(show) {
    try {
      const result = await this._hass.callWS({ type: "cover_manager/settings/update", show_in_sidebar: show });
      this._settings = { ...this._settings, ...result };
      const btn = this.shadowRoot.getElementById("sidebar");
      btn?.classList.toggle("on", show);
      btn?.setAttribute("aria-pressed", String(show));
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
  _tone(name) {
    const set = TONES[this._dark ? "dark" : "light"];
    return set[name] || set.grey;
  }

  // Pastille ronde teintée portant une icône.
  _icon(icon, tone, size = 40) {
    const [fg, bg] = this._tone(tone);
    return `<div class="ico" style="width:${size}px;height:${size}px;background:${bg};color:${fg}"><ha-icon icon="${icon}"></ha-icon></div>`;
  }

  _pill(text, tone, title = "") {
    const [fg, bg] = this._tone(tone);
    return `<span class="pill" style="background:${bg};color:${fg}" ${title ? `title="${esc(title)}"` : ""}><span class="dot"></span>${esc(text)}</span>`;
  }

  _vars() {
    const n = this._dark;
    const [red, redBg] = this._tone("red");
    const [green, greenBg] = this._tone("green");
    return `--cm-sky:${n ? "#1E2533" : "#EEF2F8"};--cm-ground:${n ? "#4B5563" : "#C9CED6"};`
      + `--cm-tile:${n ? "color-mix(in srgb, #fff 5%, var(--primary-background-color, #111))" : "#F7F8FA"};`
      + `--cm-red:${red};--cm-red-bg:${redBg};--cm-green:${green};--cm-green-bg:${greenBg};`;
  }

  _render() {
    const root = this.shadowRoot;
    const page = (inner) => `<style>${STYLE}</style>
      <div class="page ${this._narrow ? "narrow" : ""}" style="${this._vars()}">${this._top()}${inner}</div>`;
    if (this._entries === null) {
      root.innerHTML = page(`<main><p class="sub">Chargement…</p></main>`);
      this._bindTop();
      return;
    }
    const entry = this._entry;
    const view = this._mode === "central"
      ? this._centralView()
      : this._mode === "create"
      ? this._createView()
      : entry
      ? this._entryView(entry)
      : `<section class="card pad empty">${this._icon("mdi:window-shutter-cog", "grey")}
          <div class="sub">Aucun groupe configuré. Cliquez sur « Nouveau groupe » pour commencer.</div></section>`;
    root.innerHTML = page(`${this._tabs()}<main><div id="message"></div>${view}</main>`);
    this._bind();
    this._renderStatus();
    this._renderMessage();
  }

  // En-tête illustré : ciel, façade aux volets, sol ; titre, état global et boutons ronds.
  _top() {
    const entries = this._entries || [];
    const covers = entries.reduce((n, e) => n + (e.options.covers || []).length, 0);
    const sub = this._entries === null ? "Chargement…" : `${plural(entries.length, "groupe")} · ${plural(covers, "volet")}`;
    const show = !!this._settings?.show_in_sidebar;
    return `
      <header class="hdr">${this._scene()}<div class="ground"></div>
        <div class="hdrc">
          <button class="rbtn menu" id="menu" aria-label="Menu"><ha-icon icon="mdi:menu"></ha-icon></button>
          ${this._icon("mdi:window-shutter-auto", "indigo")}
          <div class="grow"><div class="ttl big">Gestion des volets</div><div class="sub">${esc(sub)}</div></div>
          <div class="row hdr-actions">
            <div class="glance" id="top-status">${this._glance()}</div>
            ${this._settings ? `
              <button class="rbtn ${show ? "on" : ""}" id="sidebar" aria-pressed="${show}"
                title="Afficher un raccourci vers cette page dans le menu de Home Assistant"
                aria-label="Raccourci dans le menu"><ha-icon icon="mdi:dock-left"></ha-icon></button>` : ""}
          </div>
        </div>
      </header>`;
  }

  // Badge de l'en-tête : `title` le détaille au survol, `entity` ouvre sa fiche au clic.
  _badge({ icon, text, title, tone = "grey", entity, rotate }) {
    const [fg, bg] = this._tone(tone);
    const tag = entity ? "button" : "span";
    return `<${tag} class="pill gbadge" style="background:${bg};color:${fg}" title="${esc(title)}" aria-label="${esc(title)}"
      ${entity ? `type="button" data-more-info="${esc(entity)}"` : 'role="img"'}><ha-icon icon="${esc(icon)}"
      ${rotate != null ? `style="transform:rotate(${rotate}deg)"` : ""}></ha-icon>${esc(text)}</${tag}>`;
  }

  // Badges de l'en-tête : conditions extérieures, puis état de l'ensemble des groupes.
  _glance() {
    const entries = this._entries || [];
    if (!entries.length || !this._hass) return "";
    const states = this._hass.states;
    const effective = (e) => e.effective || e.options;
    const details = (e) => states[e.sensor_entity]?.attributes.details || {};
    // Entité du premier groupe qui en utilise une, sinon celle de la configuration commune.
    const pick = (key) => entries.map((e) => effective(e)[key]).find(Boolean) || this._centralValues()[key];
    const weatherId = pick("weather_entity");
    const probeId = pick("outdoor_temp_sensor");
    const luxId = pick("lux_sensor") || pick("cold_lux_sensor");
    this._glanceWatched = [
      "sun.sun", weatherId, probeId, luxId, ...entries.flatMap((e) => [e.sensor_entity, e.switch_entity]),
    ].filter(Boolean);
    const outside = [];
    const groups = [];

    // --- Soleil : direction et hauteur ; une fois couché, heure du prochain lever
    const sun = states["sun.sun"]?.attributes;
    const down = states["sun.sun"]?.state === "below_horizon";
    const azimuth = num(sun?.azimuth);
    const elevation = num(sun?.elevation);
    if (down && sun.next_rising) {
      const rise = new Date(sun.next_rising).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
      outside.push(this._badge({
        icon: "mdi:weather-sunset-up", entity: "sun.sun", tone: "indigo", text: rise,
        title: `Prochain lever du soleil : ${rise}`,
      }));
    } else if (!down && azimuth != null && elevation != null) {
      const az = Math.round(azimuth) % 360;
      // Légèrement négative au ras de l'horizon.
      const el = Math.max(0, Math.round(elevation));
      // Mêmes critères que le moteur : soleil dans l'axe de la façade et assez haut.
      const sunny = entries.filter((e) => {
        const o = effective(e);
        const { azimuth_min: lo, azimuth_max: hi } = o;
        const facing = lo <= hi ? azimuth >= lo && azimuth <= hi : azimuth >= lo || azimuth <= hi;
        const min = details(e).froid?.journee_froide ? o.cold_min_elevation ?? o.min_elevation : o.min_elevation;
        return facing && elevation >= min;
      }).map((e) => e.title);
      outside.push(this._badge({
        icon: "mdi:navigation", rotate: az, entity: "sun.sun", tone: sunny.length ? "amber" : "grey",
        text: `${az}° ${CARDINALS[Math.round(az / 45) % 8]}`,
        title: `Azimut du soleil : ${az}° · ${sunny.length ? `façades dans l'axe : ${sunny.join(", ")}` : "aucune façade dans l'axe"}`,
      }));
      outside.push(this._badge({
        icon: "mdi:sun-angle-outline", entity: "sun.sun",
        text: `${el}° ${sun.rising ? "↑" : "↓"}`,
        title: `Élévation du soleil : ${el}° (${sun.rising ? "monte" : "descend"})`,
      }));
    }

    // --- Température actuelle : sonde si elle répond, sinon météo, comme le moteur
    if (weatherId || probeId) {
      const w = states[weatherId];
      const probe = num(states[probeId]?.state);
      const temp = probe ?? num(w?.attributes.temperature);
      const source = probe != null || !weatherId ? probeId : weatherId;
      const unit = (probe != null ? states[probeId].attributes.unit_of_measurement : w?.attributes.temperature_unit) || "°C";
      const cold = entries.some((e) => details(e).froid?.journee_froide);
      const sky = w?.state ?? "unavailable";
      outside.push(this._badge({
        icon: weatherId ? WEATHER_ICONS[sky] || `mdi:weather-${sky}` : "mdi:thermometer", entity: source,
        tone: temp == null ? "red" : cold ? "blue" : "grey",
        text: temp == null ? "—" : `${Math.round(temp)}°`,
        title: temp == null ? `${this._name(source)} : température indisponible`
          : `Température extérieure : ${temp} ${unit} (${this._name(source)})${cold ? " · journée froide" : ""}`,
      }));
    }

    // --- Maximum prévu, lu par les groupes actifs
    const reading = entries.find((e) => effective(e).weather_entity === weatherId
      && states[e.sensor_entity]?.state !== "paused" && states[e.sensor_entity]?.attributes.temperature_max_prevue != null);
    if (weatherId && reading) {
      const max = states[reading.sensor_entity].attributes.temperature_max_prevue;
      const hot = entries.some((e) => effective(e).weather_entity === weatherId && details(e).chaleur?.journee_chaude);
      outside.push(this._badge({
        icon: "mdi:thermometer-chevron-up", entity: weatherId, tone: hot ? "red" : "grey", text: `${Math.round(max)}°`,
        title: `Maximum prévu aujourd'hui : ${max} °C${hot ? " · journée chaude" : ""}`,
      }));
    }

    // --- Luminosité, si un capteur est utilisé
    if (luxId) {
      const lux = num(states[luxId]?.state);
      outside.push(this._badge({
        icon: "mdi:brightness-6", entity: luxId, tone: lux == null ? "red" : "grey",
        text: lux == null ? "—" : `${lux.toLocaleString("fr-FR", { notation: "compact", maximumFractionDigits: 1 })} lx`,
        title: lux == null ? `${this._name(luxId)} : mesure indisponible` : `Luminosité : ${Math.round(lux)} lx`,
      }));
    }

    // --- Volets à surveiller ; un volet présent dans deux groupes n'est compté qu'une fois
    const covers = entries.flatMap((e) => states[e.sensor_entity]?.attributes.volets || []);
    for (const a of COVER_ALERTS) {
      const ids = [...new Set(covers.filter((c) => c.statut === a.status).map((c) => c.entity_id))];
      if (ids.length) {
        groups.push(this._badge({
          icon: a.icon, text: ids.length, tone: COVER_STATUS[a.status].tone,
          title: `${a.label} : ${ids.map((id) => this._name(id)).join(", ")}`,
        }));
      }
    }
    return `<div class="glance-row">${outside.join("")}</div><div class="glance-row">${groups.join("")}${this._topStatus()}</div>`;
  }

  _topStatus() {
    const entries = this._entries || [];
    if (!entries.length || !this._hass) return "";
    const broken = entries.filter((e) => e.state !== "loaded").length;
    if (broken) return this._pill(`${plural(broken, "groupe")} non chargé${broken > 1 ? "s" : ""}`, "red");
    const active = entries.filter((e) => this._hass.states[e.switch_entity]?.state === "on").length;
    if (active === entries.length) return this._pill(entries.length > 1 ? "Tous actifs" : "Actif", "green");
    return this._pill(active ? `${active}/${entries.length} actifs` : "En pause", active ? "amber" : "grey");
  }

  _renderTopStatus() {
    const root = this.shadowRoot;
    const box = root.getElementById("top-status");
    if (box) box.innerHTML = this._glance();
    const scene = root.querySelector(".hr-scene");
    if (scene) scene.outerHTML = this._scene();
  }

  // Façade aux deux fenêtres : soleil et volets entrouverts le jour,
  // lune, étoiles et volets presque fermés sur une fenêtre éclairée la nuit.
  _scene() {
    const n = this._dark;
    const up = this._hass?.states["sun.sun"]?.state !== "below_horizon";
    const sky = n ? "#1E2533" : "#EEF2F8";
    const facade = n ? "#2B3444" : "#FFFFFF";
    const edge = n ? "#4B5563" : "#C9CED6";
    const slat = n ? "#64748B" : "#94A3B8";
    const glass = up ? (n ? "#334155" : "#BFDBFE") : "#FDE68A";
    const closed = up ? 0.3 : 0.75;
    const win = (x) => {
      const h = Math.round(34 * closed);
      const lines = Array.from({ length: Math.floor(h / 4) }, (_, i) => `<line x1="${x}" x2="${x + 34}" y1="${24 + i * 4}" y2="${24 + i * 4}" stroke="${edge}" stroke-width="1"/>`).join("");
      return `<rect x="${x}" y="20" width="34" height="34" rx="2" fill="${glass}" stroke="${edge}"/>
        <rect x="${x}" y="20" width="34" height="${h}" fill="${slat}"/>${lines}
        <rect x="${x - 3}" y="15" width="40" height="6" rx="2" fill="${edge}"/>
        <rect x="${x - 3}" y="54" width="40" height="3" rx="1" fill="${edge}"/>`;
    };
    const celestial = up
      ? `<circle class="cm-glow" cx="28" cy="24" r="11" fill="#FBBF24"/>`
      : `<circle cx="28" cy="22" r="10" fill="#E5E7EB"/><circle cx="33" cy="18" r="9" fill="${sky}"/>
         <circle class="cm-blink" cx="52" cy="12" r="1.2" fill="#E5E7EB"/><circle cx="12" cy="38" r="1" fill="#E5E7EB"/>`;
    return `<svg class="hr-scene" width="200" height="70" viewBox="0 0 200 70" aria-hidden="true">
      ${celestial}
      <rect x="72" y="6" width="122" height="66" rx="3" fill="${facade}" stroke="${edge}"/>
      ${win(88)}${win(144)}
    </svg>`;
  }

  _tabs() {
    const tab = (attrs, active, content) =>
      `<button class="tab ${active ? "on" : ""}" role="tab" aria-selected="${active}" ${attrs}>${content}</button>`;
    return `<nav class="tabs" role="tablist">
      ${tab('id="central" title="Réglages dont les groupes peuvent hériter"', this._mode === "central",
        '<ha-icon icon="mdi:file-tree-outline"></ha-icon>Configuration commune')}
      <span class="tab-sep"></span>
      ${this._entries.map((e) => tab(
        `data-entry="${esc(e.entry_id)}"`, this._mode === "edit" && e.entry_id === this._selected,
        `${esc(e.title)}${e.state !== "loaded" ? '<span class="tdot" title="Groupe non chargé"></span>' : ""}`,
      )).join("")}
      ${tab('id="add"', this._mode === "create", '<ha-icon icon="mdi:plus"></ha-icon>Nouveau groupe')}
    </nav>`;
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
        <p class="sub small section-hint">Choisissez <strong>une seule</strong> méthode pour savoir s'il fait jour.
          Dans tous les cas, les volets restent fermés hors de la plage horaire.</p>
        <div class="modes ${locked ? "locked" : ""}" role="radiogroup" aria-label="Méthode jour et nuit">
          ${DAYNIGHT_MODES.map((m) => `
            <label class="mode ${m.id === mode ? "selected" : ""}">
              <input type="radio" name="daynight" value="${m.id}" ${m.id === mode ? "checked" : ""} ${locked ? "disabled" : ""}>
              ${this._icon(m.icon, m.id === mode ? "blue" : "grey", 32)}
              <span class="mode-text">
                <span class="tname wrap">${esc(m.title)}</span>
                <span class="sub small">${esc(m.text)}</span>
              </span>
            </label>`).join("")}
        </div>
        ${fields.length ? `
          <div class="mode-settings">
            <div class="lname">Réglages : ${esc(choice.title.toLowerCase())}</div>
            ${choice.note ? `<p class="sub small mode-note">${esc(choice.note)}</p>` : ""}
            <div class="grid">${fields.map((f) => this._field(f, src, locked)).join("")}</div>
          </div>` : `<p class="sub small">Aucun autre réglage : seules les heures de la section Horaires comptent.</p>`}`;
  }

  // Capteur de luminosité de la méthode jour et nuit qui s'applique : celui de
  // la configuration commune si le groupe affiché en hérite, sinon le sien.
  _luxSensor() {
    const d = this._draft || {};
    return this._mode !== "central" && d.inherit_daynight ? this._centralValues().lux_sensor : d.lux_sensor;
  }

  // Capteur qui mesure le soleil des journées froides : le capteur dédié
  // (`src`, valeurs affichées de la section), sinon celui du jour et nuit.
  _sunSensor(src = this._draft) {
    return (src || {}).cold_lux_sensor || this._luxSensor();
  }

  // Valeurs affichées d'une section : celles de la configuration commune si
  // elle est héritée, sauf les réglages propres au groupe (`own`). Dans la
  // configuration commune, les blocs qu'ils activent restent dépliés.
  _sectionValues(s, locked) {
    const own = s.fields.filter((f) => f.own).map((f) => f.key);
    if (this._mode === "central") return { ...this._draft, ...Object.fromEntries(own.map((k) => [k, true])) };
    if (!locked) return this._draft;
    return { ...this._centralValues(), ...Object.fromEntries(own.map((k) => [k, this._draft[k]])) };
  }

  // Section héritée de la configuration commune dans le groupe affiché.
  _locked(s) {
    return this._mode !== "central" && !!s.inherit && !!this._draft[s.inherit];
  }

  _inheritToggle(s) {
    const on = !!this._draft[s.inherit];
    const option = (value, icon, text, title) => `
      <label class="${(value === "1") === on ? "on" : ""}" title="${esc(title)}">
        <input type="radio" name="${s.inherit}" value="${value}" data-inherit="${s.inherit}" ${(value === "1") === on ? "checked" : ""}>
        <ha-icon icon="${icon}"></ha-icon>${esc(text)}</label>`;
    return `<div class="seg" role="radiogroup" aria-label="Origine des réglages : ${esc(s.title)}">
      ${option("1", "mdi:link-variant", "Commune", "Reprendre les réglages de la configuration commune")}
      ${option("0", "mdi:pencil-outline", "Propre au groupe", "Régler cette section pour ce groupe uniquement")}
    </div>`;
  }

  // Texte d'aide : une chaîne, ou un tableau de paragraphes dont les tableaux
  // imbriqués deviennent des listes à puces.
  _hint(desc) {
    if (!desc) return "";
    const parts = Array.isArray(desc) ? desc : [desc];
    return `<div class="sub small section-hint">${parts.map((p) => Array.isArray(p)
      ? `<ul>${p.map((li) => `<li>${esc(li)}</li>`).join("")}</ul>`
      : `<p>${esc(p)}</p>`).join("")}</div>`;
  }

  // Étape numérotée d'un sous-bloc : titre, interrupteur éventuel, explication, champs.
  _step(st, n, fieldsHtml, src, locked, tone) {
    const [fg, bg] = this._tone(locked ? "grey" : tone);
    const sw = st.toggle ? `<span class="sw"><input type="checkbox" data-key="${st.toggle}" data-bool data-rerender
        aria-label="${esc(st.title)} : activer" ${src[st.toggle] ? "checked" : ""} ${locked ? "disabled" : ""}><span></span></span>` : "";
    return `
      <div class="step">
        <div class="step-head"><span class="step-num" style="background:${bg};color:${fg}">${n}</span><ha-icon icon="${st.icon}"></ha-icon>
          <span class="lname grow">${esc(st.title)}</span>${sw}</div>
        ${this._hint(st.descriptionNoLux && !this._sunSensor(src) ? st.descriptionNoLux : st.description)}
        <div class="grid cols-${st.cols || 2}">${fieldsHtml}</div>
      </div>`;
  }

  // Champs d'une section, avec ses éventuels sous-blocs titrés (`groups`).
  _fieldsBody(s, src, locked) {
    const grid = (fields) => `<div class="grid">${fields.map((f) => this._field(f, src, locked)).join("")}</div>`;
    const grouped = new Set((s.groups || []).flatMap((g) => g.keys));
    const loose = s.fields.filter((f) => !grouped.has(f.key) && f.type !== "hidden");
    return `
      ${this._hint(s.description)}
      ${loose.length ? grid(loose) : ""}
      ${(s.groups || []).map((g) => {
        // Un bloc désactivé est replié sur son titre : ses réglages restent dans le brouillon
        // (et sont enregistrés), pour les retrouver à la réactivation.
        const on = !g.toggle || !!src[g.toggle];
        // Un interrupteur propre au groupe reste modifiable dans une section héritée,
        // et n'apparaît pas dans la configuration commune.
        const own = OWN_KEYS.has(g.toggle);
        const toggle = g.toggle && !(own && this._mode === "central");
        const sw = toggle ? `<span class="sw" title="${on ? "Activé" : "Désactivé"}">
            <input type="checkbox" data-key="${g.toggle}" data-bool data-rerender aria-label="${esc(g.title)} : activer"
              ${on ? "checked" : ""} ${locked && !own ? "disabled" : ""}><span></span></span>` : "";
        const fieldsOf = (keys) => s.fields.filter((f) => keys.includes(f.key))
          .map((f) => this._field(f, src, locked || !on)).join("");
        const gridHtml = g.steps ? g.steps.map((st, i) => this._step(st, i + 1, fieldsOf(st.keys), src, locked || !on, g.tone)).join("")
          : `<div class="grid">${fieldsOf(g.keys)}</div>`;
        return `
        <div class="subgroup ${on ? "" : "off"}">
          <div class="subgroup-head">${this._icon(g.icon, locked || !on ? "grey" : g.tone, 28)}
            <span class="lname grow">${esc(g.title)}</span>
            ${toggle ? `<span class="sub small">${on ? "Activé" : "Désactivé"}</span>` : ""}${sw}</div>
          ${on ? `${this._hint(g.description)}${gridHtml}` : ""}
        </div>`;
      }).join("")}`;
  }

  _sections() {
    const list = this._mode === "central"
      ? SECTIONS.filter((s) => s.inherit || s.advanced || s.global)
      : SECTIONS.filter((s) => !s.advanced && !s.global && !(this._coversInStatus && s.fields.some((f) => f.type === "covers")));
    return list.map((s) => {
      const locked = this._locked(s);
      const src = this._sectionValues(s, locked);
      const count = s.fields[0].type === "covers" ? `<span class="count">${(this._draft.covers || []).length}</span>` : "";
      const folded = s.advanced ? !this._advancedOpen : !!s.foldable && this._foldedSections.has(s.title);
      const body = folded ? "" : s.daynight ? this._dayNightBody(s, src, locked) : this._fieldsBody(s, src, locked);
      const changed = s.advanced ? this._advancedChanged(src) : [];
      return `
      <section class="card pad ${locked ? "inherited" : ""} ${s.advanced ? "advanced" : ""}">
        <div class="card-head">
          ${this._icon(s.icon, locked ? "grey" : "blue", 36)}
          ${s.advanced ? `
          <button type="button" class="fold grow" id="advanced-toggle" aria-expanded="${!folded}">
            <span class="ttl">${esc(s.title)}</span>
            ${changed.length ? this._pill(`${changed.length} valeur${changed.length > 1 ? "s modifiées" : " modifiée"}`, "amber")
              : `<span class="sub small">valeurs par défaut</span>`}
            <ha-icon icon="mdi:chevron-${folded ? "down" : "up"}"></ha-icon>
          </button>` : s.foldable ? `
          <button type="button" class="fold grow" data-fold="${esc(s.title)}" aria-expanded="${!folded}">
            <span class="ttl">${esc(s.title)}</span>
            ${folded ? `<span class="sub small">${esc(s.summary(this._summarySource(s, src)))}</span>` : ""}
            <ha-icon icon="mdi:chevron-${folded ? "down" : "up"}"></ha-icon>
          </button>` : `<div class="ttl grow">${esc(s.title)}${count}</div>`}
          ${this._mode !== "central" && s.inherit ? this._inheritToggle(s) : ""}
        </div>
        ${!folded && locked ? `<div class="note"><ha-icon icon="mdi:link-variant"></ha-icon>
          <span class="grow">Valeurs de la configuration commune, en lecture seule ici${s.fields.some((f) => f.own)
            ? ", sauf l'activation des journées chaude et froide, propre à chaque groupe" : ""}.</span>
          <button type="button" class="link" data-goto-central>Modifier la configuration commune</button></div>` : ""}
        ${body}
        ${!folded && s.notifyTest ? `<div class="row wrap">
          <button type="button" class="btn" id="notify-test" ${(src.notify_targets || []).length ? "" : "disabled"}>
            <ha-icon icon="mdi:send-outline"></ha-icon>Envoyer un message d'essai</button></div>` : ""}
        ${!folded && s.advanced ? `<div class="row wrap">
          <button type="button" class="btn" id="advanced-reset" ${locked || !changed.length ? "disabled" : ""}>
            <ha-icon icon="mdi:restore"></ha-icon>Rétablir les valeurs par défaut</button></div>` : ""}
      </section>`;
    }).join("");
  }

  // Valeurs à résumer : celles affichées, avec la méthode jour et nuit en cours de choix.
  _summarySource(s, src) {
    if (!s.daynight || src !== this._draft) return src;
    const mode = this._draft._daynight;
    return { ...src, sun_mode: mode === "sun", lux_sensor: mode === "lux" ? src.lux_sensor || "?" : "" };
  }

  // Réglages avancés qui s'écartent des valeurs par défaut.
  _advancedChanged(src) {
    const defaults = this._settings?.defaults || {};
    return ADVANCED_SECTION.fields.filter((f) => f.key in defaults && !sameValue(src[f.key], defaults[f.key]));
  }

  // Réglage avancé modifié : rappelle sa valeur par défaut à côté du libellé.
  _defaultHint(f, v) {
    const defaults = this._settings?.defaults || {};
    if (!ADVANCED_SECTION.fields.includes(f) || !(f.key in defaults) || sameValue(v, defaults[f.key])) return "";
    const d = defaults[f.key];
    const text = Array.isArray(d)
      ? d.map((x) => f.options?.find(([value]) => value === x)?.[1] ?? x).join(", ")
      : `${d} ${f.unit.split(" ")[0]}`;
    return ` <span class="changed" title="Valeur modifiée">défaut : ${esc(text)}</span>`;
  }

  _resetAdvanced() {
    const defaults = this._settings?.defaults || {};
    for (const f of ADVANCED_SECTION.fields) {
      if (f.key in defaults) this._draft[f.key] = structuredClone(defaults[f.key]);
    }
    this._dirty = true;
    this._render();
  }

  // Formulaire d'un groupe : rappel des réglages avancés, communs à tous les groupes.
  _advancedNote() {
    if (this._mode === "central") return "";
    const n = this._advancedChanged(this._centralValues()).length;
    return `<div class="note"><ha-icon icon="mdi:tune-variant"></ha-icon>
      <span class="grow">Réglages avancés (hystérésis, délais de confirmation…) : communs à tous les groupes,
        ${n ? `${n} valeur${n > 1 ? "s modifiées" : " modifiée"}` : "valeurs par défaut"}.</span>
      <button type="button" class="link" data-goto-central>Configuration commune</button></div>`;
  }

  // Barre d'enregistrement collante en bas de page, mise en avant dès qu'il y a des modifications.
  _saveBar({ left = "", cancelId = "cancel", submit = "Enregistrer", busy = "Enregistrement…", always = false } = {}) {
    const live = always || this._dirty;
    const text = always ? "" : this._dirty ? "Modifications non enregistrées" : "Aucune modification";
    return `
      <div class="savebar ${live ? "dirty" : ""}" role="region" aria-label="Enregistrement">
        ${left}
        <span class="grow" id="dirty-text">${text}</span>
        <button type="button" class="btn" id="${cancelId}" ${live ? "" : "disabled"}>Annuler</button>
        <button type="submit" class="btn primary" ${live && !this._busy ? "" : "disabled"}>
          <ha-icon icon="mdi:content-save-outline"></ha-icon>${this._busy ? busy : submit}</button>
      </div>`;
  }

  _centralView() {
    const usage = SECTIONS.filter((s) => s.inherit).map((s) => {
      const users = this._entries.filter((e) => e.options[s.inherit]).map((e) => e.title);
      return `<li><span class="lname">${esc(s.title)}</span>
        <span class="row wrap">${users.length ? users.map((u) => this._pill(u, "indigo")).join("") : `<span class="sub small">aucun groupe</span>`}</span></li>`;
    }).join("");
    return `
      <section class="card pad">
        <div class="card-head">
          ${this._icon("mdi:file-tree-outline", "indigo")}
          <div class="grow"><div class="ttl">Configuration commune</div>
            <div class="sub">Réglages partagés par les groupes. Dans chaque groupe, les sections Horaires, Jour et nuit et Météo et soleil
            peuvent reprendre ces valeurs (« Commune ») ou garder les leurs (« Propre au groupe »).
            Le nom, les volets, l'orientation de la façade et les capteurs d'ouverture restent propres à chaque groupe.
            Les réglages avancés, eux, s'appliquent à tous les groupes.</div></div>
        </div>
        <h2>Groupes qui en héritent</h2>
        <ul class="usage">${usage}</ul>
      </section>
      <form id="form" class="stack">
        ${this._sections()}
        ${this._saveBar()}
      </form>`;
  }

  _createView() {
    return `
      <section class="card pad">
        <div class="card-head">
          ${this._icon("mdi:plus", "indigo")}
          <div class="grow"><div class="ttl">Nouveau groupe</div>
            <div class="sub">Donnez un nom au groupe, ajoutez les volets à piloter ensemble, puis ajustez les règles.
            Les autres réglages peuvent être modifiés plus tard.</div></div>
        </div>
      </section>
      <form id="form" class="stack">
        ${this._sections()}
        ${this._saveBar({ cancelId: "cancel-create", submit: "Créer le groupe", busy: "Création…", always: true })}
      </form>`;
  }

  _entryView(entry) {
    // Un groupe non chargé reste modifiable et supprimable : c'est souvent
    // ainsi qu'on le répare (volet disparu, option invalide…).
    // Groupe chargé : la carte d'état sert aussi de liste des volets (retrait
    // sur chaque tuile, ajout en dessous) ; la section du formulaire est masquée.
    // La zone d'ajout reste hors de #status, redessiné à chaque changement d'état,
    // pour ne pas fermer le menu déroulant pendant qu'on choisit.
    const status = entry.state === "loaded"
      ? `<section class="card pad"><div id="status" class="contents"></div>${this._coverAdder(COVERS_FIELD)}</section>
        <section class="card pad" id="journal"></section>`
      : `<div class="note red"><ha-icon icon="mdi:alert-circle-outline"></ha-icon><span class="grow">Ce groupe n'est pas chargé
          (état : ${esc(entry.state)}). Corrigez sa configuration ci-dessous ou consultez les journaux de Home Assistant.</span></div>`;
    const left = `
      <button type="button" class="btn red" id="delete" ${this._busy ? "disabled" : ""}>
        <ha-icon icon="mdi:delete-outline"></ha-icon>Supprimer</button>
      <button type="button" class="link" id="native">Formulaire natif</button>`;
    return `
      <div class="stack">
        ${status}
        <form id="form" class="stack">
          ${this._sections()}
          ${this._advancedNote()}
          ${this._saveBar({ left })}
        </form>
      </div>`;
  }

  // Groupe (autre que celui affiché) qui pilote déjà ce volet.
  _ownerOf(id) {
    return this._entries.find(
      (e) => (this._mode === "create" || e.entry_id !== this._selected) && (e.options.covers || []).includes(id),
    );
  }

  _coverIcon(s) {
    return `mdi:window-shutter${s?.state === "open" ? "-open" : ""}`;
  }

  // Volets du brouillon (ce qui sera enregistré).
  get _draftCovers() {
    return Array.isArray(this._draft?.covers) ? this._draft.covers : [];
  }

  // Volets dont la liste est éditée dans la carte d'état plutôt que dans le formulaire.
  get _coversInStatus() {
    return this._mode === "edit" && this._entry?.state === "loaded";
  }

  // Pastilles d'un volet : introuvable, ajouté non enregistré, piloté par un autre groupe.
  _coverPills(id) {
    const owner = this._ownerOf(id);
    return [
      !this._hass.states[id] ? this._pill("introuvable", "red") : "",
      this._mode === "edit" && !this._original.includes(id) ? this._pill("ajouté, à enregistrer", "blue") : "",
      owner ? this._pill(`aussi dans « ${owner.title} »`, "amber", "Deux groupes risquent d'envoyer des ordres contradictoires") : "",
    ].join("");
  }

  _coverRemoveBtn(key, id) {
    return `<button type="button" class="rbtn plain" data-remove="${key}" data-id="${esc(id)}" title="Retirer ce volet du groupe"
      aria-label="Retirer ${esc(this._name(id))}"><ha-icon icon="mdi:close"></ha-icon></button>`;
  }

  _coversRemovedNote() {
    const selected = this._draftCovers;
    const removed = this._mode === "edit" ? this._original.filter((id) => !selected.includes(id)) : [];
    return removed.length
      ? `<div class="sub small">Retiré${removed.length > 1 ? "s" : ""}, à enregistrer : ${removed.map((id) => esc(this._name(id))).join(", ")}</div>`
      : "";
  }

  _coversField(f, label) {
    const rows = this._draftCovers.map((id) => {
      const s = this._hass.states[id];
      const pos = s?.attributes.current_position;
      const pills = this._coverPills(id);
      return `<li class="rrow">
        ${this._icon(this._coverIcon(s), s ? (s.state === "open" ? "blue" : "grey") : "red", 36)}
        <div class="grow">
          <div class="tname">${esc(this._name(id))}</div>
          <div class="sub small">${esc(id)}</div>
          ${pills ? `<div class="row wrap pills">${pills}</div>` : ""}
        </div>
        <span class="pos">${s ? esc(pos != null ? `${pos} %` : s.state) : ""}</span>
        ${this._coverRemoveBtn(f.key, id)}
      </li>`;
    }).join("");
    return `<div class="field wide">${label}
      <ul class="rows">
        ${rows || `<li class="sub empty">Aucun volet dans ce groupe : ajoutez-en au moins un.</li>`}
      </ul>
      ${this._coversRemovedNote()}
      ${this._coverAdder(f)}</div>`;
  }

  _coverAdder(f) {
    const selected = this._draftCovers;
    const rest = this._candidates(f).filter((id) => !selected.includes(id));
    return `
      <div class="add-row">
        <select id="cover-picker" ${rest.length ? "" : "disabled"}>
          <option value="">${rest.length ? "Choisir un volet à ajouter…" : "Tous les volets sont déjà dans ce groupe"}</option>
          ${rest.map((id) => {
            const owner = this._ownerOf(id);
            return `<option value="${esc(id)}">${esc(this._name(id))} (${esc(id)})${owner ? ` — déjà dans « ${esc(owner.title)} »` : ""}</option>`;
          }).join("")}
        </select>
        <button type="button" class="btn" id="cover-add" data-add-target="${f.key}" disabled>
          <ha-icon icon="mdi:plus"></ha-icon>Ajouter</button>
      </div>`;
  }

  _field(f, src = this._draft, locked = false) {
    const v = src[f.key];
    // `requires` : réglage sans effet tant que l'interrupteur nommé est désactivé.
    // `needsLux` : réglage sans effet sans capteur de soleil ni capteur du jour et nuit.
    const noLux = f.needsLux && !this._sunSensor(src);
    const dis = locked || noLux || (f.requires && !src[f.requires]) ? "disabled" : "";
    // `hintNoLux` d'un champ sans `needsLux` : indication quand aucun capteur jour et nuit ne sert de repli.
    const hint = noLux || (!f.needsLux && f.hintNoLux && !this._luxSensor()) ? f.hintNoLux : f.hint;
    const label = `<span class="label">${esc(f.label)}${f.required ? " *" : ""}${hint ? ` <em>${esc(hint)}</em>` : ""}${this._defaultHint(f, v)}</span>`;
    switch (f.type) {
      case "text":
        return `<label class="field">${label}<input type="text" data-key="${f.key}" value="${esc(v)}" required ${dis}></label>`;
      case "time":
        return `<label class="field">${label}<input type="time" step="60" data-key="${f.key}" value="${esc((v || "").slice(0, 5))}" ${f.required ? "required" : ""} ${dis}></label>`;
      case "boolean":
        return `<label class="field wide">${label}<span class="sw"><input type="checkbox" data-key="${f.key}" data-bool ${f.rerender ? "data-rerender" : ""} ${v ? "checked" : ""} ${dis}><span></span></span></label>`;
      case "number":
        return `<label class="field ${noLux ? "dim" : ""}">${label}<span class="with-unit">
          <input type="number" data-key="${f.key}" data-number min="${f.min}" max="${f.max}" step="${f.step}" value="${esc(v)}" ${dis}>
          <span class="unit">${esc(f.unit)}</span></span></label>`;
      case "entity": {
        const options = this._candidates(f);
        if (v && !options.includes(v)) options.unshift(v);
        return `<label class="field wide">${label}<select data-key="${f.key}" ${f.rerender ? "data-rerender" : ""} ${dis}>
          <option value="">— Aucun —</option>
          ${options.map((id) => `<option value="${esc(id)}" ${id === v ? "selected" : ""}>${esc(this._name(id))} (${esc(id)})</option>`).join("")}
        </select></label>`;
      }
      case "multi": {
        const selected = Array.isArray(v) ? v : [];
        return `<div class="field wide">${label}
          <div class="seg" role="group" aria-label="${esc(f.label)}">
            ${f.options.map(([value, text]) => {
              const on = selected.includes(value);
              return `<label class="${on ? "on" : ""} ${dis ? "dis" : ""}">
                <input type="checkbox" data-multi="${f.key}" value="${esc(value)}" ${on ? "checked" : ""} ${dis}>
                <ha-icon icon="${on ? "mdi:check" : "mdi:plus"}"></ha-icon>${esc(text)}</label>`;
            }).join("")}
          </div></div>`;
      }
      case "covers":
        return this._coversField(f, label);
      case "entities": {
        const selected = Array.isArray(v) ? v : [];
        const rest = this._candidates(f).filter((id) => !selected.includes(id));
        return `<div class="field wide">${label}
          <div class="chips">
            ${selected.map((id) => `
              <span class="chip on">${esc(this._name(id))}
                <button type="button" data-remove="${f.key}" data-id="${esc(id)}" title="Retirer" aria-label="Retirer ${esc(this._name(id))}">
                  <ha-icon icon="mdi:close"></ha-icon></button></span>`).join("")
            || `<span class="sub small">Aucune entité sélectionnée</span>`}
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
    this._watched = [
      "sun.sun",
      ...(this._entries || []).map((e) => e.switch_entity),
      ...(entry ? [entry.sensor_entity, ...(entry.options.covers || []), ...this._draftCovers] : []),
    ].filter(Boolean);
    if (!box || !entry) return;
    const sensor = this._hass.states[entry.sensor_entity];
    const sw = this._hass.states[entry.switch_entity];
    const rule = RULES[sensor?.state] || { label: sensor?.state ?? "inconnu", icon: "mdi:help-circle-outline", tone: "grey" };
    const target = sensor?.attributes.position_cible;
    const blocked = sensor?.attributes.fermeture_bloquee_par || [];
    const covers = this._draftCovers;
    const since = sensor?.attributes.regle_depuis;
    const coverInfo = Object.fromEntries((sensor?.attributes.volets || []).map((c) => [c.entity_id, c]));
    box.innerHTML = `
      <div class="status-head">
        ${this._icon(rule.icon, rule.tone, 48)}
        <div class="grow status-text">
          <div class="row wrap"><span class="ttl big">${esc(rule.label)}</span>${target != null ? this._pill(`cible ${target} %`, rule.tone) : ""}</div>
          <div class="sub">${esc(sensor?.attributes.raison || "")}${since ? ` · depuis ${esc(this._time(since))}` : ""}</div>
          ${this._nextChanges(sensor)}
        </div>
        <div class="row">
          <label class="swl" title="Automatisme actif">
            <span class="lname">Automatisme</span>
            <span class="sw"><input type="checkbox" id="enabled" ${sw?.state === "on" ? "checked" : ""} ${sw ? "" : "disabled"}><span></span></span>
          </label>
          <button class="btn" id="reapply" title="Oublie les cibles mémorisées et renvoie la cible courante, même aux volets déplacés à la main">
            <ha-icon icon="mdi:replay"></ha-icon>Réappliquer</button>
        </div>
      </div>
      ${blocked.length ? `<div class="note red"><ha-icon icon="mdi:window-open-variant"></ha-icon>
        <span class="grow">Fermeture bloquée par : ${blocked.map((id) => esc(this._name(id))).join(", ")}</span></div>` : ""}
      ${this._dayline(sensor?.attributes)}
      ${this._why(sensor?.attributes.details || {}, entry.effective || entry.options)}
      <h2>Volets <span class="count">${covers.length}</span></h2>
      <div class="tiles">
        ${covers.length ? "" : `<div class="sub empty">Aucun volet dans ce groupe : ajoutez-en au moins un.</div>`}
        ${covers.map((id) => {
          const s = this._hass.states[id];
          const pos = s?.attributes.current_position;
          const info = coverInfo[id];
          const st = COVER_STATUS[info?.statut];
          const tone = st?.tone || (s ? "grey" : "red");
          const pills = this._coverPills(id);
          return `<div class="tile" ${st?.hint ? `title="${esc(st.hint)}"` : ""}>
            ${this._icon(this._coverIcon(s), tone, 36)}
            <div class="grow">
              <div class="tname">${esc(this._name(id))}</div>
              ${st ? `<div class="tstate" style="color:${this._tone(st.tone)[0]}">${esc(st.label)}</div>` : ""}
              ${info?.cible_memorisee != null && info.statut === "deplace_manuellement" ? `<div class="sub small">cible ${esc(info.cible_memorisee)} %</div>` : ""}
              ${pills ? `<div class="row wrap pills">${pills}</div>` : ""}
            </div>
            <span class="pos">${s ? esc(pos != null ? `${pos} %` : s.state) : ""}</span>
            ${this._coverRemoveBtn(COVERS_FIELD.key, id)}</div>`;
        }).join("")}
      </div>
      ${this._coversRemovedNote()}`;
    box.querySelector("#enabled")?.addEventListener("change", (ev) => this._toggleEnabled(ev.target.checked));
    box.querySelector("#reapply")?.addEventListener("click", () => this._reapply());
    this._bindRemove(box);
    this._renderJournal(sensor?.attributes.journal || []);
  }

  // Frise de la journée, de 0 h à 24 h : une ligne par facteur, puis les
  // mouvements passés (journal) et prévus, avec l'heure actuelle en travers.
  _dayline(attributes) {
    const { details: d, journal, prochains_changements: changes } = attributes || {};
    const p = d?.plage_horaire;
    if (!p || !d.frise) return "";
    const pct = (m) => ((m / 1440) * 100).toFixed(2);
    const now = new Date();
    const minutes = (date) => date.getHours() * 60 + date.getMinutes();
    const today = (iso) => new Date(iso).toDateString() === now.toDateString();
    const bar = ([from, to], cls) => {
      const a = minutesOf(from), b = minutesOf(to);
      if (a == null || b == null || b <= a) return "";
      const text = `${from}–${to}`;
      // Une période courte affiche ses heures à côté, du côté où il y a la place.
      // Une longue les affiche dedans, du côté opposé à l'heure actuelle.
      const side = b - a >= 200 ? (minutes(now) < (a + b) / 2 ? "right" : "left") : b < 1140 ? "after" : "before";
      return `<i class="${cls}" style="left:${pct(a)}%;width:${pct(b - a)}%" title="${esc(text)}"><span class="${side}">${esc(text)}</span></i>`;
    };
    const lane = (label, content, cls = "") =>
      `<div class="dl-label">${esc(label)}</div><div class="dl-lane ${cls}">${content}</div>`;

    const past = (journal || []).filter((e) => (e.type === "ouverture" || e.type === "fermeture") && today(e.heure))
      .map((e) => ({ type: e.type, at: new Date(e.heure), done: true,
        title: `${this._time(e.heure)} : ${this._eventTitle(e)} (${e.raison})` }));
    // « retard » : l'heure n'est qu'une borne, rien à placer sur la frise.
    const next = (changes || []).filter((e) => e.statut !== "retard" && today(e.heure) && new Date(e.heure) > now)
      .map((e) => {
        const { label, when, hint } = describeChange(e, d.luminosite, (x) => this._dayTime(x));
        return { type: e.type, at: new Date(e.heure), title: `Prévu : ${label} ${when}${hint ? ` (${hint})` : ""}` };
      });
    const marks = [...past.reverse(), ...next].map((m) => {
      const { icon, tone } = EVENTS[m.type];
      const [fg, bg] = this._tone(tone);
      return `<span class="dl-mark ${m.done ? "" : "planned"}" role="img" aria-label="${esc(m.title)}" title="${esc(m.title)}"
        style="left:${pct(minutes(m.at))}%;--fg:${fg};--bg:${bg}"><ha-icon icon="${icon}"></ha-icon></span>`;
    }).join("");
    const sun = d.frise.soleil || [];
    const hours = [0, 6, 12, 18, 24];
    return `<div class="dayline">
      <h2>Journée</h2>
      <div class="dl-grid">
        ${lane("Plage horaire", bar([p.ouverture, p.fermeture], "day") || `<span class="dl-none">Fermés toute la journée</span>`, "night")}
        ${lane("Soleil sur la façade", sun.map((s) => bar(s, "sun")).join("") || `<span class="dl-none">Pas de soleil aujourd'hui</span>`)}
        ${d.frise.garantie ? lane("Ouverture garantie", bar(d.frise.garantie, "open")) : ""}
        ${lane("Mouvements", marks || `<span class="dl-none">Aucun aujourd'hui</span>`, "moves")}
        <div class="dl-label"></div>
        <div class="dl-hours">${hours.map((h) => `<span style="left:${pct(h * 60)}%">${h} h</span>`).join("")}</div>
        <div class="dl-over"><b style="left:${pct(minutes(now))}%" title="Maintenant, ${esc(this._time(now))}"></b></div>
      </div>
      <div class="sub small">Mouvements : pastille pleine, ordre envoyé ; en pointillés, mouvement prévu.
        Le soleil est calculé d'après sa course, sans tenir compte des nuages.</div>
    </div>`;
  }

  // ------------------------------------------------------------- journal
  _eventTitle(e) {
    if (e.type === "pause") return "Automatisme mis en pause";
    if (e.type === "reprise") return "Automatisme réactivé";
    if (e.type === "manuel") return `Déplacé à la main${e.position != null ? ` à ${e.position} %` : ""}`;
    if (e.type === "bloque") return "Fermeture bloquée";
    const partial = e.cible > 0 && e.cible < 100 ? ` à ${e.cible} %` : "";
    return `${e.type === "ouverture" ? "Ouverture" : "Fermeture"}${partial}`;
  }

  _renderJournal(events) {
    const box = this.shadowRoot.getElementById("journal");
    if (!box) return;
    const shown = this._journalAll ? events : events.slice(0, JOURNAL_SHORT);
    const day = (iso) => {
      const date = new Date(iso);
      const yesterday = new Date();
      yesterday.setDate(yesterday.getDate() - 1);
      if (date.toDateString() === new Date().toDateString()) return "Aujourd'hui";
      if (date.toDateString() === yesterday.toDateString()) return "Hier";
      return date.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
    };
    const total = (this._entry?.options.covers || []).length;
    let current = null;
    const rows = shown.map((e) => {
      const { icon, tone } = EVENTS[e.type] || { icon: "mdi:help-circle-outline", tone: "grey" };
      const names = (e.volets || []).map((id) => this._name(id));
      const who = names.length > 1 && names.length === total ? "Tous les volets" : names.join(", ");
      const why = e.type === "bloque" ? `par ${(e.ouvertures || []).map((id) => this._name(id)).join(", ")}`
        : e.type === "manuel" ? (e.cible != null ? `cible ${e.cible} %` : "")
        : [RULES[e.regle]?.label, e.raison].filter(Boolean).join(" : ");
      const head = day(e.heure);
      const title = head === current ? "" : `<li class="jday">${esc(head)}</li>`;
      current = head;
      const clock = new Date(e.heure).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
      return `${title}<li class="jrow"><time datetime="${esc(e.heure)}">${esc(clock)}</time>
        ${this._icon(icon, tone, 28)}
        <div class="grow"><div><strong>${esc(this._eventTitle(e))}</strong>${who ? ` · ${esc(who)}` : ""}</div>
          ${why ? `<div class="sub small">${esc(why)}</div>` : ""}
          ${e.renvoi ? `<div class="sub small">Cible renvoyée : démarrage, réglage modifié, reprise ou réapplication</div>` : ""}
        </div></li>`;
    }).join("");
    box.innerHTML = `
      <div class="card-head">${this._icon("mdi:history", "blue", 36)}
        <div class="grow"><div class="ttl">Journal</div>
          <div class="sub small">Derniers mouvements du groupe et leur raison</div></div></div>
      ${events.length ? `<ul class="journal">${rows}</ul>`
        : `<div class="sub">Aucun mouvement enregistré pour l'instant.</div>`}
      ${events.length > JOURNAL_SHORT ? `<div><button type="button" class="link" id="journal-all" aria-expanded="${this._journalAll}">
        ${this._journalAll ? "Réduire" : `Tout afficher (${events.length})`}</button></div>` : ""}`;
    box.querySelector("#journal-all")?.addEventListener("click", () => {
      this._journalAll = !this._journalAll;
      this._renderJournal(events);
      box.querySelector("#journal-all")?.focus();
    });
  }

  // Heure locale lisible ; la date n'est ajoutée que si ce n'est pas aujourd'hui.
  _time(iso) {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    const time = d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
    return d.toDateString() === new Date().toDateString() ? time : `${d.toLocaleDateString("fr-FR")} ${time}`;
  }

  // « 17:20 », ou « demain 08:40 ».
  _dayTime(date) {
    const time = date.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
    return date.toDateString() === new Date().toDateString() ? time : `demain ${time}`;
  }

  // Prochaine ouverture ou fermeture du groupe, avec sa fourchette.
  _nextChanges(sensor) {
    if (!sensor || sensor.state === "paused") return "";
    const { prochains_changements: changes, details } = sensor.attributes;
    return (changes || []).map((e) => {
      const up = e.type === "ouverture";
      const { label, when, hint } = describeChange(e, details?.luminosite, (d) => this._dayTime(d));
      return `<div class="next"><ha-icon icon="mdi:arrow-${up ? "up" : "down"}-bold" style="color:${this._tone(up ? "amber" : "indigo")[0]}"></ha-icon>
        <span><strong>${esc(label)} ${esc(when)}</strong>${hint ? ` · ${esc(hint)}` : ""}</span></div>`;
    }).join("");
  }

  // Les trois facteurs de décision : plage horaire, jour/nuit, chaleur ou froid.
  _why(d, options) {
    if (!d.plage_horaire) {
      return `<div class="why"><div class="fact dim">
        <div class="fact-title">${this._icon("mdi:pause", "grey", 28)}Décision</div>
        <div class="sub small">Aucune règle évaluée : l'automatisme est en pause.</div></div></div>`;
    }
    const tile = (icon, tone, title, value, lines, cls = "") => `
      <div class="fact ${cls}">
        <div class="fact-title">${this._icon(icon, tone, 28)}${esc(title)}</div>
        <div class="fact-value">${esc(value)}</div>
        ${lines.filter(Boolean).map((l) => `<div class="sub small">${esc(l)}</div>`).join("")}
      </div>`;
    const yes = (v) => (v ? "oui" : "non");

    // --- Plage horaire du jour
    const p = d.plage_horaire;
    const sun = (offset) => `soleil${offset ? ` ${offset > 0 ? "+" : ""}${offset} min` : ""}`;
    const schedule = tile(
      "mdi:clock-outline", "blue", "Plage horaire aujourd'hui", `${p.ouverture} → ${p.fermeture}`,
      [
        `Ouverture : ${p.ouverture_soleil ? `lever du ${sun(options.sunrise_offset)}` : "heure configurée"}`,
        `Fermeture : ${p.fermeture_froid ? "coucher du soleil (journée froide)" : p.fermeture_soleil ? `coucher du ${sun(options.sunset_offset)}` : "heure configurée"}`,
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
    const daynight = tile(
      d.jour ? "mdi:white-balance-sunny" : "mdi:weather-night", d.jour ? "amber" : "indigo", "Jour / nuit", state, lines,
    );

    // --- Chaleur / froid : une seule tuile, qui dit laquelle s'applique ou pourquoi aucune.
    const c = d.chaleur || {};
    const f = d.froid || {};
    const pv = d.prevision || {};
    const fmax = pv.max_prevu ?? c.max_prevu ?? f.max_prevu;
    const heatOn = c.active !== false;
    const coldOn = !!f.active;
    const sunLine = (x) => x.azimut != null
      ? `Soleil : azimut ${x.azimut}° (façade ${x.azimut_min}–${x.azimut_max}°), élévation ${x.elevation}° (min ${x.elevation_min}°)`
      : "";
    const THERMAL = "Chaleur / froid";
    // Origine de la température : sonde, ou météo en remplacement d'une sonde indisponible.
    const tempSource = () => f.source === "sonde" ? " · sonde"
      : f.source === "meteo" ? (f.sonde ? " · météo, sonde indisponible" : " · météo") : "";
    // Mode froid inactif : pourquoi, et quand il pourrait s'activer.
    const coldLine = () => !coldOn ? "Journée froide (bêta) désactivée"
      : f.temperature == null ? "Froid : température actuelle indisponible"
      : `Pas froid : ${f.temperature} °C${tempSource()}, au-dessus du seuil de ${f.seuil} °C`
        + (f.changement_temperature ? ` (mode froid à ${this._time(f.changement_temperature)} si elle se maintient)` : "");
    let thermal;
    if (!heatOn && !coldOn) {
      thermal = tile("mdi:thermometer-off", "grey", THERMAL, "Désactivées",
        ["Interrupteurs Journée chaude et Journée froide désactivés"], "dim");
    } else if (!(pv.entite ?? options.weather_entity)) {
      thermal = tile("mdi:thermometer-off", "grey", THERMAL, "Inactives",
        ["Aucune entité météo configurée : elle est obligatoire pour les journées chaudes et froides"], "dim");
    } else if (f.journee_froide) {
      const measured = f.meteo !== undefined;
      thermal = tile(
        "mdi:snowflake", f.facade_ensoleillee ? "amber" : "blue", `${THERMAL} (froid bêta)`,
        !measured ? "Journée froide (évaluée de jour)"
          : f.facade_ensoleillee ? "Journée froide : soleil sur la façade, ouvert"
          : f.dans_plage_ouverte ? "Journée froide : plage garantie, ouvert" : "Journée froide : pas de soleil, fermé",
        [
          `Température actuelle ${f.temperature ?? "indisponible"} °C${tempSource()} (seuil ${f.seuil} °C, sortie au-dessus de ${f.seuil_sortie} °C)`,
          f.changement_temperature ? `Fin du mode froid à ${this._time(f.changement_temperature)} si la température se maintient` : "",
          f.maintien_soir ? "Maintenu jusqu'à demain : volets déjà fermés au coucher du soleil" : "",
          "Fermeture avancée au coucher du soleil",
          f.plage_ouverte ? `Ouverture garantie ${f.plage_ouverte}${f.dans_plage_ouverte ? " (en cours)" : ""}`
            : measured ? "Ouverture garantie désactivée" : "",
          measured && f.source_ciel === "luminosite"
            ? `Luminosité ${f.capteur_soleil ? `(${this._name(f.capteur_soleil)}) ` : ""}: ${f.luminosite} lx (soleil au-dessus de ${f.seuil_soleil} lx, perdu sous ${f.seuil_soleil_sortie} lx)`
            : measured ? `Météo : ${f.meteo ?? "inconnue"} (ciel dégagé : ${yes(f.ciel_degage)})`
              + (!f.seuil_soleil ? "" : f.capteur_soleil ? ` · capteur ${this._name(f.capteur_soleil)} indisponible` : " · aucun capteur de luminosité") : "",
          measured ? sunLine(f) : "",
          f.changement_prevu ? `Changement à ${this._time(f.changement_prevu)} si l'ensoleillement se maintient` : "",
        ],
      );
    } else if (fmax == null) {
      thermal = tile("mdi:thermometer-alert", "amber", THERMAL, "Prévision du jour indisponible", [
        pv.probleme ? `Cause : ${pv.probleme}` : "Prévision du jour pas encore lue",
        "Nouvel essai chaque minute",
        "Pas de journée chaude tant qu'elle manque",
        coldLine(),
      ]);
    } else if (heatOn && (c.journee_chaude || (!c.evaluee && fmax >= c.seuil))) {
      const hot = c.journee_chaude && c.facade_ensoleillee;
      thermal = tile(
        "mdi:thermometer-high", hot ? "red" : "amber", THERMAL,
        !c.evaluee ? "Journée chaude prévue"
          : hot ? "Journée chaude : soleil sur la façade" : "Journée chaude : façade à l'ombre",
        [
          `Max prévu ${fmax} °C (seuil chaud ${c.seuil} °C)`,
          !c.evaluee ? "Appliquée en période de jour seulement" : "",
          sunLine(c),
          c.azimut != null ? `Sur la façade : ${yes(c.facade_ensoleillee)}` : "",
        ],
        hot ? "hot" : "",
      );
    } else {
      thermal = tile("mdi:thermometer", "grey", THERMAL, "Journée normale", [
        `Max prévu ${fmax} °C`,
        heatOn ? `Pas chaude : sous le seuil de ${c.seuil} °C` : "Journée chaude désactivée",
        coldLine(),
      ], "dim");
    }
    return `<div class="why">${schedule}${daynight}${thermal}</div>`;
  }

  _renderMessage() {
    const box = this.shadowRoot.getElementById("message");
    if (!box) return;
    const m = this._message;
    box.innerHTML = m ? `<div class="note ${m.error ? "red" : "green"}" role="status">
      <ha-icon icon="${m.error ? "mdi:alert-circle-outline" : "mdi:check-circle-outline"}"></ha-icon>
      <span class="grow">${esc(m.text)}</span>
      <button class="rbtn plain close" title="Fermer" aria-label="Fermer"><ha-icon icon="mdi:close"></ha-icon></button></div>` : "";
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
    root.querySelector(".savebar")?.classList.add("dirty");
    const text = root.getElementById("dirty-text");
    if (text && this._mode !== "create") text.textContent = "Modifications non enregistrées";
    root.querySelector("#cancel")?.removeAttribute("disabled");
    if (!this._busy) root.querySelector("button[type=submit]")?.removeAttribute("disabled");
  }

  _bindTop() {
    const root = this.shadowRoot;
    root.getElementById("menu")?.addEventListener("click", () =>
      this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }))
    );
    root.getElementById("top-status")?.addEventListener("click", (ev) => {
      const entityId = ev.target.closest("[data-more-info]")?.dataset.moreInfo;
      if (entityId) this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
    });
    root.getElementById("sidebar")?.addEventListener("click", () => this._toggleSidebar(!this._settings?.show_in_sidebar));
  }

  _bind() {
    const root = this.shadowRoot;
    this._bindTop();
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
    root.getElementById("advanced-toggle")?.addEventListener("click", () => {
      this._advancedOpen = !this._advancedOpen;
      this._render();
    });
    root.getElementById("notify-test")?.addEventListener("click", () => this._testNotification());
    root.getElementById("advanced-reset")?.addEventListener("click", () => this._resetAdvanced());
    root.querySelectorAll("[data-fold]").forEach((btn) =>
      btn.addEventListener("click", () => this._toggleFold(btn.dataset.fold))
    );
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
    // Un seul sélecteur d'ajout à l'écran : dans la carte d'état ou dans le formulaire.
    const picker = root.getElementById("cover-picker");
    const addBtn = root.getElementById("cover-add");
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
    // Choix multiples : liste des valeurs cochées, dans l'ordre des options.
    form.querySelectorAll("[data-multi]").forEach((input) =>
      input.addEventListener("change", () => {
        const key = input.dataset.multi;
        this._draft[key] = [...form.querySelectorAll(`[data-multi="${key}"]:checked`)].map((i) => i.value);
        this._dirty = true;
        this._render();
      })
    );
    // Interrupteur d'un bloc : réaffiche le formulaire pour griser ou réactiver ses réglages.
    form.querySelectorAll("[data-rerender]").forEach((input) =>
      input.addEventListener("change", () => this._render())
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
    this._bindRemove(form);
  }

  // Boutons de retrait de `scope` : formulaire, ou carte d'état (redessinée à part).
  _bindRemove(scope) {
    scope.querySelectorAll("[data-remove]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const key = btn.dataset.remove;
        this._draft[key] = (this._draft[key] || []).filter((id) => id !== btn.dataset.id);
        this._dirty = true;
        this._render();
      })
    );
  }
}

// Charte des cartes ha-* : en-tête illustré, onglets soulignés, cartes à ombre douce,
// pastilles d'icône teintées, boutons en contour (aucun bouton plein).
const STYLE = `
  :host { display: block; min-height: 100%; background: transparent; color: var(--primary-text-color); font-family: var(--ha-font-family-body, var(--paper-font-body1_-_font-family, Roboto, sans-serif));
    --ha-card-box-shadow: 0 1px 3px rgba(31,35,40,.10), 0 12px 30px rgba(47,111,222,.16);
    --secondary-background-color: color-mix(in srgb, var(--primary-text-color, #1f2328) 7%, var(--card-background-color, #fff)); }
  :host(.dark) { --card-background-color: color-mix(in srgb, #fff 12%, var(--primary-background-color, #111)); --ha-card-background: var(--card-background-color);
    --secondary-background-color: color-mix(in srgb, #fff 19%, var(--primary-background-color, #111));
    --ha-card-box-shadow: inset 0 0 0 1px rgba(255,255,255,.08), 0 10px 26px rgba(0,0,0,.45); }
  .page { min-height: 100vh; }

  /* En-tête illustré */
  .hdr { position: relative; min-height: 96px; overflow: hidden; background: var(--cm-sky); container-type: inline-size; }
  .hdr .hr-scene { position: absolute; right: 24px; bottom: 10px; opacity: .9; }
  .hdr .ground { position: absolute; left: 0; right: 0; bottom: 0; height: 10px; background: var(--cm-ground); }
  .hdrc { position: relative; min-height: 96px; padding: 0 24px 12px 16px; box-sizing: border-box; display: flex; align-items: center; gap: 12px; }
  .hdrc .grow > * { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .hdr-actions { margin-right: min(230px, 30cqw); flex-shrink: 0; }
  .hdrc .menu { display: none; }
  .page.narrow .hdrc .menu { display: inline-flex; }
  .glance { display: flex; flex-direction: column; gap: 6px; }
  .glance-row { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 6px; }
  .gbadge { gap: 4px; padding: 0 9px 0 6px; border: 0; font-family: inherit; font-variant-numeric: tabular-nums; }
  .gbadge ha-icon { --mdc-icon-size: 16px; }
  button.gbadge { cursor: pointer; }
  button.gbadge:hover { filter: brightness(.95); }
  button.gbadge:focus-visible { outline: 2px solid currentColor; outline-offset: 1px; }
  @container (max-width: 940px) { .hdr-actions { margin-right: 0; } .hdr .hr-scene { display: none; } }
  /* Étroit : les badges passent sous le titre. */
  @container (max-width: 740px) {
    .hdrc { flex-wrap: wrap; padding: 16px 16px 20px; }
    .hdrc .hdr-actions { display: contents; }
    .glance { order: 1; flex-basis: 100%; }
    .glance-row { justify-content: flex-start; }
  }
  .cm-glow { animation: cm-glow 3s ease-in-out infinite; }
  @keyframes cm-glow { 50% { opacity: .6; } }
  .cm-blink { animation: cm-blink 1.6s steps(1) infinite; }
  @keyframes cm-blink { 50% { opacity: .15; } }
  @media (prefers-reduced-motion: reduce) { .cm-glow, .cm-blink { animation: none; } }

  /* Onglets */
  .tabs { display: flex; align-items: center; overflow-x: auto; scrollbar-width: none; padding: 0 24px; background: var(--card-background-color); border-bottom: 1px solid var(--divider-color); }
  .tabs::-webkit-scrollbar { display: none; }
  .tab { flex-shrink: 0; display: inline-flex; align-items: center; gap: 6px; padding: 12px 4px; margin-right: 24px; font-family: inherit; font-weight: 600; font-size: 14px; color: var(--secondary-text-color); background: none; border: 0; border-bottom: 3px solid transparent; cursor: pointer; }
  .tab:hover { color: var(--primary-text-color); }
  .tab.on { color: var(--primary-text-color); font-weight: 700; border-bottom-color: var(--primary-color); }
  .tab ha-icon { --mdc-icon-size: 18px; }
  .tab-sep { flex: none; width: 1px; height: 20px; background: var(--divider-color); margin-right: 24px; }
  .tdot { width: 7px; height: 7px; border-radius: 50%; background: var(--cm-red); }

  main { max-width: 1232px; margin: 0 auto; padding: 24px; box-sizing: border-box; display: flex; flex-direction: column; gap: 16px; }
  .stack { display: flex; flex-direction: column; gap: 16px; }
  h2 { font-size: 12px; font-weight: 700; letter-spacing: .04em; text-transform: uppercase; color: var(--secondary-text-color); margin: 8px 0 0; }

  /* Cartes */
  .card { background: var(--ha-card-background, var(--card-background-color)); border-radius: 16px; box-shadow: var(--ha-card-box-shadow); }
  .pad { padding: 16px 20px; display: flex; flex-direction: column; gap: 12px; }
  .card.inherited { box-shadow: none; border: 1px dashed var(--divider-color); background: transparent; }
  .card.empty { flex-direction: row; align-items: center; }
  .card-head { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; }
  .ico { width: 40px; height: 40px; border-radius: 50%; display: flex; align-items: center; justify-content: center; flex: none; }
  .ico ha-icon { --mdc-icon-size: 22px; }
  .ttl { font-weight: 700; font-size: 16px; line-height: 20px; }
  .ttl.big { font-size: 20px; line-height: 24px; }
  .sub { font-size: 13px; line-height: 18px; color: var(--secondary-text-color); }
  .small { font-size: 12px; line-height: 16px; }
  .next { display: flex; align-items: center; gap: 4px; margin-top: 4px; font-size: 13px; line-height: 18px; color: var(--secondary-text-color); }
  .next strong { color: var(--primary-text-color); font-weight: 600; }
  .next ha-icon { --mdc-icon-size: 16px; flex: none; }
  .grow { flex: 1; min-width: 0; }
  .row { display: flex; gap: 8px; align-items: center; }
  .row.wrap { flex-wrap: wrap; }
  .tname { font-weight: 700; font-size: 14px; line-height: 18px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tname.wrap { white-space: normal; }
  .lname { font-size: 13px; font-weight: 600; }
  .tstate { font-size: 12px; line-height: 16px; font-weight: 600; }
  .pos { font-size: 13px; font-weight: 600; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; white-space: nowrap; }
  .pill { display: inline-flex; align-items: center; gap: 6px; height: 24px; padding: 0 10px; border-radius: 12px; font-size: 12px; font-weight: 600; white-space: nowrap; }
  .dot { width: 7px; height: 7px; border-radius: 50%; background: currentColor; }
  .count { display: inline-flex; align-items: center; justify-content: center; min-width: 22px; height: 22px; margin-left: 8px; padding: 0 6px; box-sizing: border-box; border-radius: 11px; font-size: 12px; font-weight: 600; background: var(--secondary-background-color); color: var(--secondary-text-color); vertical-align: middle; }
  .section-hint, .mode-note { margin: 0; }
  .section-hint p, .section-hint ul { margin: 0 0 4px; }
  .section-hint p:last-child, .section-hint ul:last-child { margin-bottom: 0; }
  .section-hint ul { padding-left: 20px; }
  .subgroup { display: grid; gap: 10px; padding-top: 14px; border-top: 1px solid var(--divider-color); }
  .subgroup-head { display: flex; align-items: center; gap: 10px; }
  .subgroup.off .grid, .subgroup.off .section-hint, .subgroup.off .step-head { opacity: .5; }
  .step { display: grid; gap: 8px; margin-top: 4px; }
  .step-head { display: flex; align-items: center; gap: 8px; }
  .step-head .lname { font-size: 14px; }
  .step-head ha-icon { --mdc-icon-size: 18px; color: var(--secondary-text-color); }
  .step-num { display: inline-flex; align-items: center; justify-content: center; flex: none; width: 22px; height: 22px;
    border-radius: 50%; font-size: 12px; font-weight: 600; }
  .step .grid { align-items: end; }
  .step .grid.cols-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .step .grid.cols-4 { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .step .field.wide { grid-column: auto; }

  /* Choix Commune / Propre au groupe */
  .seg { display: inline-flex; gap: 6px; flex-wrap: wrap; }
  .seg label { position: relative; display: inline-flex; align-items: center; gap: 6px; height: 32px; padding: 0 12px; border-radius: 18px; font-size: 13px; font-weight: 500; cursor: pointer; color: var(--primary-text-color); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--primary-text-color, #212121) 18%, transparent); }
  .seg label:hover { background: color-mix(in srgb, var(--primary-color) 8%, transparent); }
  .seg label.on { color: color-mix(in srgb, var(--primary-color) 40%, var(--primary-text-color, #212121)); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--primary-color) 60%, transparent); }
  .seg label:focus-within { outline: 2px solid var(--primary-color); outline-offset: 1px; }
  .seg input { position: absolute; opacity: 0; pointer-events: none; }
  .seg ha-icon { --mdc-icon-size: 16px; }
  .seg label.dis { opacity: .5; cursor: default; }
  .label .changed { font-weight: 500; font-size: 12px; color: var(--cm-amber, #B45309); white-space: nowrap; }
  :host(.dark) .label .changed { color: #FBBF24; }
  .fold { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; min-width: 0; padding: 4px 0; border: 0; background: none; color: inherit; font-family: inherit; text-align: left; cursor: pointer; }
  .fold ha-icon { margin-left: auto; color: var(--secondary-text-color); }
  .fold:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; border-radius: 6px; }

  .note { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; padding: 10px 14px; border-radius: 12px; background: color-mix(in srgb, var(--primary-color) 14%, transparent); font-size: 13px; }
  .note.red { background: var(--cm-red-bg); color: var(--cm-red); }
  .note.green { background: var(--cm-green-bg); color: var(--cm-green); }
  .note ha-icon { --mdc-icon-size: 18px; }
  .note .rbtn { width: 28px; height: 28px; color: inherit; }

  /* Champs */
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px 16px; }
  .field { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
  .field.wide { grid-column: 1 / -1; }
  .label { font-size: 12px; font-weight: 600; color: var(--secondary-text-color); }
  .label em { font-style: normal; font-weight: 400; opacity: .8; }
  input[type=text], input[type=time], input[type=number], select { font: inherit; font-size: 15px; height: 40px; padding: 0 10px; border-radius: 10px; border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); box-sizing: border-box; width: 100%; }
  input:focus, select:focus { outline: 2px solid var(--primary-color); outline-offset: -1px; }
  input:disabled, select:disabled { opacity: .7; cursor: default; }
  .field.dim { opacity: .5; }
  .with-unit { display: flex; align-items: center; gap: 8px; }
  .unit { font-size: 12px; color: var(--secondary-text-color); white-space: nowrap; }
  .add-row { display: flex; gap: 8px; align-items: center; }
  .add-row select { flex: 1; }

  /* Lignes et tuiles */
  .rows { list-style: none; margin: 0 0 4px; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  .rrow { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: 10px; background: var(--cm-tile); }
  .rows .empty { padding: 12px; border-radius: 10px; border: 1px dashed var(--divider-color); }
  .pills { margin-top: 4px; gap: 6px; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px; }
  .contents { display: contents; }
  .tiles .empty { grid-column: 1 / -1; padding: 12px; border-radius: 10px; border: 1px dashed var(--divider-color); }
  .tile { display: flex; gap: 12px; align-items: center; padding: 12px; border-radius: 10px; background: var(--cm-tile); min-width: 0; }
  .chips { display: flex; gap: 8px; flex-wrap: wrap; }
  .chip { display: inline-flex; align-items: center; gap: 2px; height: 32px; border-radius: 18px; padding: 0 4px 0 12px; font-weight: 500; font-size: 13px; color: var(--primary-text-color); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--primary-text-color, #212121) 18%, transparent); }
  .chip.on { color: color-mix(in srgb, var(--primary-color) 40%, var(--primary-text-color, #212121)); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--primary-color) 60%, transparent); }
  .chip button { display: inline-flex; border: 0; background: none; color: inherit; cursor: pointer; padding: 4px; border-radius: 50%; --mdc-icon-size: 16px; }
  .chip button:hover { background: color-mix(in srgb, var(--primary-color) 12%, transparent); }
  .usage { list-style: none; margin: 0; padding: 0; }
  .usage li { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 16px; padding: 10px 0; border-bottom: 1px solid var(--divider-color); }
  .usage li:last-child { border-bottom: 0; }
  .usage .lname { min-width: 140px; }

  /* Méthode jour / nuit */
  .modes { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }
  .mode { position: relative; display: flex; gap: 12px; align-items: flex-start; padding: 12px; border-radius: 10px; background: var(--cm-tile); cursor: pointer; }
  .mode:hover { box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--primary-color) 40%, transparent); }
  .mode.selected { box-shadow: inset 0 0 0 2px var(--primary-color); }
  .mode:focus-within { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .mode input { position: absolute; opacity: 0; pointer-events: none; }
  .mode-text { display: flex; flex-direction: column; gap: 2px; }
  .modes.locked .mode { cursor: default; }
  .modes.locked .mode:not(.selected) { opacity: .55; }
  .mode-settings { display: flex; flex-direction: column; gap: 10px; padding: 14px; border-radius: 12px; box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--primary-color) 35%, transparent); }

  /* État en direct */
  .status-head { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  .status-text { min-width: 200px; }
  .swl { display: inline-flex; align-items: center; gap: 8px; cursor: pointer; }
  .why { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px; }
  /* Frise de la journée */
  .dayline { display: grid; gap: 8px; }
  .dl-grid { position: relative; display: grid; grid-template-columns: 140px minmax(0, 1fr); gap: 6px 12px; align-items: center; padding-right: 12px; }
  .dl-label { font-size: 12px; font-weight: 600; color: var(--secondary-text-color); }
  .dl-lane { position: relative; height: 20px; border-radius: 6px; background: var(--cm-tile); font-size: 11px; line-height: 20px; }
  .dl-lane.night { background: color-mix(in srgb, #6366F1 16%, transparent); }
  .dl-lane.moves { height: 26px; background: none; }
  .dl-lane i { position: absolute; top: 0; bottom: 0; border-radius: 6px; font-style: normal; font-weight: 600; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .dl-lane i.day { background: color-mix(in srgb, #F59E0B 38%, transparent); }
  .dl-lane i.sun { background: color-mix(in srgb, #F97316 42%, transparent); }
  .dl-lane i.open { background: color-mix(in srgb, #22C55E 36%, transparent); }
  .dl-lane i .left { position: absolute; left: 8px; }
  .dl-lane i .right { position: absolute; right: 8px; }
  .dl-lane i .after { position: absolute; left: calc(100% + 6px); }
  .dl-lane i .before { position: absolute; right: calc(100% + 6px); }
  .dl-none { padding-left: 8px; color: var(--secondary-text-color); }
  .dl-mark { position: absolute; top: 1px; z-index: 1; width: 24px; height: 24px; margin-left: -12px; box-sizing: border-box; border-radius: 50%; display: grid; place-items: center; background: var(--bg); color: var(--fg); border: 1px solid var(--fg); }
  .dl-mark.planned { background: var(--ha-card-background, var(--card-background-color)); border-style: dashed; }
  .dl-mark ha-icon { --mdc-icon-size: 14px; }
  .dl-hours { position: relative; height: 14px; font-size: 11px; line-height: 14px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .dl-hours span { position: absolute; transform: translateX(-50%); white-space: nowrap; }
  .dl-over { position: absolute; top: 0; bottom: 18px; left: 152px; right: 12px; pointer-events: none; }
  .dl-over b { position: absolute; top: -2px; bottom: 0; width: 2px; margin-left: -1px; border-radius: 1px; background: var(--primary-text-color); }
  @media (max-width: 600px) {
    .dl-grid { grid-template-columns: minmax(0, 1fr); gap: 3px; padding: 0 12px; }
    .dl-over { left: 12px; }
  }

  /* Journal */
  .journal { list-style: none; margin: 0; padding: 0; display: grid; gap: 10px; }
  .jday { font-size: 12px; font-weight: 700; color: var(--secondary-text-color); }
  .jday::first-letter { text-transform: uppercase; }
  .jday:not(:first-child) { margin-top: 6px; }
  .jrow { display: flex; gap: 12px; align-items: flex-start; font-size: 14px; line-height: 20px; }
  .jrow time { flex: none; width: 40px; line-height: 28px; font-size: 13px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .jrow .ico ha-icon { --mdc-icon-size: 16px; }
  .jrow .grow { padding-top: 4px; }

  .fact { padding: 12px; border-radius: 10px; background: var(--cm-tile); display: flex; flex-direction: column; gap: 2px; }
  .fact.dim { opacity: .7; }
  .fact.hot { box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--cm-red) 50%, transparent); }
  .fact-title { display: flex; align-items: center; gap: 8px; font-size: 12px; font-weight: 600; color: var(--secondary-text-color); margin-bottom: 6px; }
  .fact-title .ico ha-icon { --mdc-icon-size: 16px; }
  .fact-value { font-size: 16px; font-weight: 700; margin-bottom: 2px; }

  /* Boutons : contour sur fond transparent ; l'action principale par sa couleur d'accent, la destructive en rouge. */
  .btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; min-height: 36px; padding: 0 14px; border-radius: 18px; box-sizing: border-box; border: 1px solid color-mix(in srgb, var(--primary-text-color, #212121) 18%, transparent); background: transparent; color: var(--primary-text-color); font-family: inherit; font-weight: 500; font-size: 13px; cursor: pointer; white-space: nowrap; }
  .btn:not([disabled]):hover { background: color-mix(in srgb, var(--primary-color) 8%, transparent); border-color: color-mix(in srgb, var(--primary-color) 40%, transparent); }
  .btn.primary { border-color: color-mix(in srgb, var(--primary-color) 60%, transparent); color: color-mix(in srgb, var(--primary-color) 40%, var(--primary-text-color, #212121)); }
  .btn.red { border-color: color-mix(in srgb, var(--cm-red) 60%, transparent); color: color-mix(in srgb, var(--cm-red) 40%, var(--primary-text-color, #212121)); }
  .btn.red:not([disabled]):hover { background: color-mix(in srgb, var(--cm-red) 8%, transparent); }
  .btn ha-icon { --mdc-icon-size: 16px; }
  .btn[disabled] { opacity: .5; cursor: default; }
  .rbtn { width: 36px; height: 36px; border-radius: 50%; border: 1px solid var(--divider-color); background: color-mix(in srgb, var(--card-background-color) 70%, transparent); color: var(--primary-text-color); display: inline-flex; align-items: center; justify-content: center; cursor: pointer; padding: 0; flex: none; }
  .rbtn.on { color: var(--primary-color); border-color: color-mix(in srgb, var(--primary-color) 60%, transparent); }
  .rbtn.plain { border: 0; background: transparent; color: var(--secondary-text-color); }
  .rbtn.plain:hover { background: color-mix(in srgb, var(--primary-text-color, #212121) 8%, transparent); }
  .rbtn ha-icon { --mdc-icon-size: 18px; }
  .link { background: none; border: 0; color: var(--primary-color); font-family: inherit; font-weight: 600; font-size: 13px; padding: 8px 4px; cursor: pointer; }

  /* Interrupteur */
  .sw { position: relative; display: inline-block; width: 40px; height: 24px; flex: none; }
  .sw input { position: absolute; inset: 0; opacity: 0; margin: 0; cursor: pointer; }
  .sw input:disabled { cursor: default; }
  .sw span { position: absolute; inset: 0; border-radius: 12px; background: var(--divider-color); pointer-events: none; transition: background .15s; }
  .sw span::after { content: ''; position: absolute; top: 3px; left: 3px; width: 18px; height: 18px; border-radius: 50%; background: #fff; box-shadow: 0 1px 2px rgba(0,0,0,.2); transition: left .15s; }
  .sw input:checked + span { background: var(--primary-color); }
  .sw input:checked + span::after { left: 19px; }
  .sw input:focus-visible + span { outline: 2px solid var(--primary-color); outline-offset: 2px; }

  /* Barre d'enregistrement collante */
  .savebar { position: sticky; bottom: 12px; z-index: 2; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 10px 14px; border-radius: 12px; background: var(--ha-card-background, var(--card-background-color, #fff)); box-shadow: 0 0 0 1px var(--divider-color); }
  .savebar.dirty { box-shadow: 0 4px 16px rgba(0, 0, 0, .18); border: 1px solid color-mix(in srgb, var(--primary-color) 40%, transparent); }
  .savebar .grow { font-size: 13px; color: var(--secondary-text-color); }
  .savebar.dirty .grow { font-size: 14px; font-weight: 500; color: var(--primary-text-color); }
  @media (max-width: 600px) { .step .grid.cols-2 { grid-template-columns: 1fr; } .step .grid.cols-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 600px) { main { padding: 16px; } .tabs { padding: 0 16px; } .savebar .grow { flex-basis: 100%; order: -1; } }
`;

customElements.define("cover-manager-panel", CoverManagerPanel);

