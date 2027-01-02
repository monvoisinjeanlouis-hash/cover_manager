// Scénarios de captures d'écran : un Home Assistant simulé par scénario.

const DEFAULTS = {
  open_time: "08:00:00", close_time: "20:00:00", lux_open: 500, lux_close: 200, lux_delay: 10,
  sun_mode: false, sunrise_offset: 0, sunset_offset: 0, heat_threshold: 28, heat_position: 30,
  azimuth_min: 90, azimuth_max: 270, min_elevation: 15, heat_enabled: true, cold_enabled: false,
  cold_threshold: 6, cold_open_enabled: true, cold_open_start: "11:00:00", cold_open_end: "15:00:00",
  heat_hysteresis: 2, cold_hysteresis: 2, cold_temp_delay: 30, cold_sun_delay: 15, cold_min_elevation: 5,
  notify_enabled: true, notify_targets: [], notify_blocked: true, notify_blocked_delay: 15,
  notify_unavailable: true, notify_unavailable_delay: 30, notify_modes: true,
  cold_lux_hysteresis: 70, sunny_conditions: ["sunny", "partlycloudy"], forecast_refresh: 30,
};
const CENTRAL = {
  ...DEFAULTS, open_time: "07:30:00", close_time: "21:30:00", weather_entity: "weather.maison",
  lux_sensor: "sensor.luminosite_exterieure",
  outdoor_temp_sensor: "sensor.temperature_exterieure",
  notify_targets: ["notify.telegram_maison"],
  cold_temp_delay: 20, sunny_conditions: ["sunny", "partlycloudy", "cloudy"],
};

const COVERS = {
  "cover.baie_sejour": "Baie vitrée séjour",
  "cover.fenetre_salon": "Fenêtre salon",
  "cover.porte_fenetre_cuisine": "Porte-fenêtre cuisine",
  "cover.chambre_parents": "Chambre parents",
  "cover.chambre_enfants": "Chambre enfants",
  "cover.bureau": "Bureau",
  "cover.veranda": "Store véranda",
};

const GROUPS = [
  { id: "sejour", title: "Séjour (sud)", covers: ["cover.baie_sejour", "cover.fenetre_salon", "cover.porte_fenetre_cuisine"],
    own: { azimuth_min: 100, azimuth_max: 260, window_sensors: ["binary_sensor.porte_fenetre_cuisine"] } },
  { id: "chambres", title: "Chambres (est)", covers: ["cover.chambre_parents", "cover.chambre_enfants"],
    own: { azimuth_min: 10, azimuth_max: 170 } },
  { id: "bureau", title: "Bureau (nord)", covers: ["cover.bureau"], own: { azimuth_min: 280, azimuth_max: 80 } },
];
const slug = (id) => id;

// Construit l'objet hass : entrées, capteurs « Règle active », volets, météo.
function makeHass({ rules, covers = {}, extra = {}, sunUp = true, inherit = true, summer = false }) {
  const states = {};
  const entities = {};
  const devices = {};
  const st = (entity_id, state, attributes = {}) => {
    states[entity_id] = { entity_id, state, attributes: { friendly_name: attributes.friendly_name, ...attributes } };
  };
  for (const [id, name] of Object.entries(COVERS)) {
    const pos = covers[id] ?? 100;
    st(id, typeof pos === "string" ? pos : pos === 0 ? "closed" : "open", {
      friendly_name: name, current_position: typeof pos === "number" ? pos : 64, supported_features: 15,
    });
  }
  st("sun.sun", sunUp ? "above_horizon" : "below_horizon", 
    !sunUp ? { azimuth: 318, elevation: -6, rising: false, next_rising: "2026-12-10T07:32:00+00:00" }
      : summer ? { azimuth: 196, elevation: 52, rising: false } : { azimuth: 158, elevation: 15, rising: true });
  st("weather.maison", "sunny", { friendly_name: "Maison", temperature: summer ? 27 : 3 });
  st("sensor.luminosite_exterieure", "32450", { friendly_name: "Luminosité extérieure", device_class: "illuminance", unit_of_measurement: "lx" });
  st("sensor.temperature_exterieure", summer ? "27.4" : "3.4", { friendly_name: "Température extérieure", device_class: "temperature", unit_of_measurement: "°C" });
  st("binary_sensor.porte_fenetre_cuisine", "off", { friendly_name: "Porte-fenêtre cuisine (ouverture)" });
  st("notify.telegram_maison", "unknown", { friendly_name: "Telegram maison" });
  const entries = GROUPS.map((g) => {
    const flags = inherit ? { inherit_schedule: true, inherit_daynight: true, inherit_heat: true } : {};
    // Activation des journées chaude et froide : propre à chaque groupe, jamais héritée.
    const options = { ...DEFAULTS, cold_enabled: true, covers: g.covers, ...g.own, ...flags };
    const sensor = `sensor.${slug(g.id)}_regle_active`;
    const sw = `switch.${slug(g.id)}_automatisme_actif`;
    const rule = rules[g.id] || { state: "day", attributes: {} };
    // Scénarios sans frise propre : celle de la saison.
    const details = rule.attributes.details;
    if (details?.plage_horaire && !details.frise) {
      const winter = rule.attributes.regle_depuis?.includes("-12-");
      details.frise = {
        soleil: SUN[winter ? "winter" : "summer"][g.id], garantie: details.froid?.journee_froide ? ["11:00", "15:00"] : null,
      };
    }
    st(sensor, rule.state, { friendly_name: `${g.title} Règle active`, ...rule.attributes });
    st(sw, rule.state === "paused" ? "off" : "on", { friendly_name: `${g.title} Automatisme actif` });
    devices[`dev_${g.id}`] = { name: g.title };
    entities[sensor] = { entity_id: sensor, platform: "cover_manager", device_id: `dev_${g.id}` };
    entities[sw] = { entity_id: sw, platform: "cover_manager", device_id: `dev_${g.id}` };
    return {
      entry_id: g.id, title: g.title, state: "loaded", options,
      effective: {
        ...options, ...(inherit ? CENTRAL : {}), azimuth_min: options.azimuth_min, azimuth_max: options.azimuth_max,
        heat_enabled: options.heat_enabled, cold_enabled: options.cold_enabled,
      },
      switch_entity: sw, sensor_entity: sensor,
    };
  });
  for (const [id, s] of Object.entries(extra)) states[id] = { entity_id: id, ...s };
  return {
    states, entities, devices,
    callWS: async (msg) => {
      if (msg.type === "cover_manager/entries") return entries;
      if (msg.type === "cover_manager/settings") return { show_in_sidebar: true, defaults: DEFAULTS, central: CENTRAL };
      return {};
    },
  };
}

// Détails d'un capteur « Règle active ».
const plage = (o = {}) => ({
  ouverture: "07:30", fermeture: "21:30", week_end: false, dans_la_plage: true,
  ouverture_soleil: false, fermeture_soleil: false, fermeture_froid: false, ...o,
});
const lux = (valeur) => ({
  capteur: "sensor.luminosite_exterieure", valeur, seuil_ouverture: 500, seuil_fermeture: 200, delai: 10,
});
const froidOff = { active: true, journee_froide: false, seuil: 6, seuil_sortie: 8, temperature: 14.5, source: "sonde", sonde: "sensor.temperature_exterieure" };
const prevision = (max) => ({ entite: "weather.maison", max_prevu: max, probleme: null });
const volets = (list) => list.map(([entity_id, position, statut, cible = null]) => ({ entity_id, position, statut, cible_memorisee: cible }));

// Frise du jour et journal, selon la façade et la saison.
const SUN = {
  summer: { sejour: [["10:42", "17:18"]], chambres: [["07:58", "13:12"]], bureau: [] },
  winter: { sejour: [["09:28", "15:58"]], chambres: [["09:28", "13:31"]], bureau: [] },
};
const ordre = (type, heure, regle, cible, raison, volets, o = {}) => ({ type, heure, regle, cible, raison, volets, ...o });
const withDay = (rules, season, journals = {}, garantie = null) => Object.fromEntries(Object.entries(rules).map(([id, r]) => [id, {
  ...r, attributes: {
    ...r.attributes, journal: journals[id] || [],
    details: { ...r.attributes.details, frise: { soleil: SUN[season][id], garantie } },
  },
}]));
const SEJOUR = ["cover.baie_sejour", "cover.fenetre_salon", "cover.porte_fenetre_cuisine"];
const CHAMBRES = ["cover.chambre_parents", "cover.chambre_enfants"];

const rule = (state, target, raison, details, extra = {}) => ({
  state,
  attributes: {
    position_cible: target, raison, fermeture_bloquee_par: [], regle_depuis: extra.since,
    temperature_max_prevue: details.prevision?.max_prevu ?? null,
    temperature_actuelle: details.froid?.temperature ?? null,
    details, volets: extra.volets || [], prochains_changements: details.prochains || [],
    ...extra.attrs,
  },
});

// --------------------------------------------------------------- scénarios
const SUMMER = "2026-07-15T14:20:00+02:00";
const WINTER = "2026-12-21T10:40:00+01:00";

const hotRules = withDay({
  sejour: rule("heat", 30, "journée chaude prévue (max 31 °C), soleil sur la façade (az 196°, élév. 52°)", {
    plage_horaire: plage(), jour: true, luminosite: lux(32450),
    chaleur: { max_prevu: 31, seuil: 28, journee_chaude: true, active: true, evaluee: true, azimut: 196, elevation: 52, azimut_min: 100, azimut_max: 260, elevation_min: 15, facade_ensoleillee: true },
    prevision: prevision(31), froid: { ...froidOff, temperature: 27 },
    prochains: [
      { type: "ouverture", heure: "2026-07-15T17:20:00+02:00", cible: 100, soleil: false, selon_luminosite: false, statut: "calcule", motif: "fin_chaleur" },
      { type: "fermeture", heure: "2026-07-15T21:30:00+02:00", cible: 0, soleil: false, selon_luminosite: true, statut: "horaire", jours_observes: 14 },
    ],
  }, {
    since: "2026-07-15T10:43:00+02:00",
    volets: volets([["cover.baie_sejour", 30, "a_la_cible", 30], ["cover.fenetre_salon", 30, "a_la_cible", 30], ["cover.porte_fenetre_cuisine", 100, "deplace_manuellement", 30]]),
  }),
  chambres: rule("day", 100, "plage horaire de jour", {
    plage_horaire: plage(), jour: true, luminosite: lux(32450),
    chaleur: { max_prevu: 31, seuil: 28, journee_chaude: true, active: true, evaluee: true, azimut: 196, elevation: 52, azimut_min: 10, azimut_max: 170, elevation_min: 15, facade_ensoleillee: false },
    prevision: prevision(31), froid: froidOff,
    prochains: [{ type: "fermeture", heure: "2026-07-15T21:30:00+02:00", cible: 0, soleil: false, selon_luminosite: true, statut: "horaire", jours_observes: 14 }],
  }, { since: "2026-07-15T13:13:00+02:00" }),
  bureau: rule("day", 100, "plage horaire de jour", {
    plage_horaire: plage(), jour: true, luminosite: lux(32450),
    chaleur: { max_prevu: 31, seuil: 28, journee_chaude: true, active: true, evaluee: true, facade_ensoleillee: false },
    prevision: prevision(31), froid: froidOff,
    prochains: [{ type: "fermeture", heure: "2026-07-15T21:30:00+02:00", cible: 0, soleil: false, selon_luminosite: true, statut: "horaire", jours_observes: 14 }],
  }, { since: "2026-07-15T07:30:00+02:00" }),
}, "summer", {
  sejour: [
    { type: "manuel", heure: "2026-07-15T13:26:00+02:00", cible: 30, position: 100, volets: ["cover.porte_fenetre_cuisine"] },
    ordre("fermeture", "2026-07-15T10:43:00+02:00", "heat", 30, "journée chaude prévue (max 31 °C), soleil sur la façade (az 100°, élév. 42°)", SEJOUR),
    ordre("ouverture", "2026-07-15T07:30:00+02:00", "day", 100, "plage horaire de jour, luminosité > 500 lx", SEJOUR),
    ordre("fermeture", "2026-07-14T22:04:00+02:00", "night", 0, "hors plage horaire (07:30–21:30)", ["cover.porte_fenetre_cuisine"]),
    { type: "bloque", heure: "2026-07-14T21:30:00+02:00", regle: "night", cible: 0, raison: "hors plage horaire (07:30–21:30)", volets: ["cover.porte_fenetre_cuisine"], ouvertures: ["binary_sensor.porte_fenetre_cuisine"] },
    ordre("fermeture", "2026-07-14T21:30:00+02:00", "night", 0, "hors plage horaire (07:30–21:30)", ["cover.baie_sejour", "cover.fenetre_salon"]),
    ordre("ouverture", "2026-07-14T17:19:00+02:00", "day", 100, "plage horaire de jour", SEJOUR),
    { type: "reprise", heure: "2026-07-14T14:02:00+02:00" },
  ],
  chambres: [
    ordre("ouverture", "2026-07-15T13:13:00+02:00", "day", 100, "plage horaire de jour", CHAMBRES),
    ordre("fermeture", "2026-07-15T07:59:00+02:00", "heat", 30, "journée chaude prévue (max 31 °C)", CHAMBRES),
    ordre("ouverture", "2026-07-15T07:30:00+02:00", "day", 100, "plage horaire de jour", CHAMBRES),
  ],
  bureau: [ordre("ouverture", "2026-07-15T07:30:00+02:00", "day", 100, "plage horaire de jour", ["cover.bureau"])],
});
const hotCovers = { "cover.baie_sejour": 30, "cover.fenetre_salon": 30, "cover.porte_fenetre_cuisine": 100 };

const mixedRules = {
  sejour: hotRules.sejour,
  chambres: { ...hotRules.chambres, attributes: { ...hotRules.chambres.attributes,
    fermeture_bloquee_par: ["binary_sensor.porte_fenetre_cuisine"],
    volets: volets([["cover.chambre_parents", 100, "fermeture_bloquee"], ["cover.chambre_enfants", 100, "fermeture_bloquee"]]) } },
  bureau: { state: "paused", attributes: { position_cible: null, raison: "automatisme en pause", fermeture_bloquee_par: [], details: {}, prochains_changements: [], journal: [],
    volets: volets([["cover.bureau", 100, "sans_ordre"]]) } },
};

const coldDetails = (o = {}) => ({
  plage_horaire: plage({ fermeture: "17:00", fermeture_soleil: true, fermeture_froid: true }),
  jour: true, luminosite: lux(18200),
  chaleur: { max_prevu: 4, seuil: 28, journee_chaude: false, active: true, evaluee: true },
  prevision: prevision(4),
  prochains: [{ type: "fermeture", heure: "2026-12-21T16:40:00+01:00", cible: 0, soleil: false, selon_luminosite: false, statut: "calcule", motif: "fin_soleil" }],
  ...o,
});
const coldFroid = (o = {}) => ({
  active: true, journee_froide: true, seuil: 6, seuil_sortie: 8, temperature: 3.4, source: "sonde",
  sonde: "sensor.temperature_exterieure", maintien_soir: false, changement_temperature: null,
  meteo: "sunny", ciel_degage: true, elevation_min: 5, plage_ouverte: "11:00–15:00", dans_plage_ouverte: false,
  changement_prevu: null, ...o,
});
const coldRules = withDay({
  sejour: rule("cold_sun", 100, "froid (3 °C), soleil sur la façade : apports solaires", coldDetails({
    froid: coldFroid({ azimut: 158, elevation: 15, azimut_min: 100, azimut_max: 260, soleil_mesure: true, facade_ensoleillee: true }),
  }), { since: "2026-12-21T09:43:00+01:00", volets: volets([["cover.baie_sejour", 100, "a_la_cible", 100], ["cover.fenetre_salon", 100, "a_la_cible", 100], ["cover.porte_fenetre_cuisine", 100, "a_la_cible", 100]]) }),
  chambres: rule("cold_sun", 100, "froid (3 °C), soleil sur la façade : apports solaires", coldDetails({
    froid: coldFroid({ azimut: 158, elevation: 15, azimut_min: 10, azimut_max: 170, soleil_mesure: true, facade_ensoleillee: true }),
  }), { since: "2026-12-21T09:43:00+01:00" }),
  bureau: rule("cold", 0, "froid (3 °C), façade à l'ombre : volets fermés pour limiter les pertes", coldDetails({
    froid: coldFroid({ azimut: 158, elevation: 15, azimut_min: 280, azimut_max: 80, soleil_mesure: false, facade_ensoleillee: false }),
    prochains: [{ type: "ouverture", heure: "2026-12-21T11:00:00+01:00", cible: 100, soleil: false, selon_luminosite: false, statut: "horaire", motif: "plage_garantie" }],
  }), { since: "2026-12-21T07:30:00+01:00", volets: volets([["cover.bureau", 0, "a_la_cible", 0]]) }),
}, "winter", {
  sejour: [ordre("ouverture", "2026-12-21T09:43:00+01:00", "cold_sun", 100, "froid (3 °C), soleil sur la façade : apports solaires", SEJOUR)],
  chambres: [ordre("ouverture", "2026-12-21T09:43:00+01:00", "cold_sun", 100, "froid (3 °C), soleil sur la façade : apports solaires", CHAMBRES)],
}, ["11:00", "15:00"]);

const sectionByTitle = (el, title) => [...el.shadowRoot.querySelectorAll("section.card")]
  .find((s) => s.querySelector(".ttl")?.textContent.trim().startsWith(title));
const statusCard = (el) => el.shadowRoot.getElementById("status").closest("section");
const click = (el, sel) => el.shadowRoot.querySelector(sel).click();
const tabByText = (el, text) => [...el.shadowRoot.querySelectorAll(".tab")].find((t) => t.textContent.includes(text));
// Zone englobant plusieurs éléments, pour capturer une suite de sections.
const unionOf = (els) => ({ getBoundingClientRect: () => {
  const rs = els.map((e) => e.getBoundingClientRect());
  const top = Math.min(...rs.map((r) => r.top)), left = Math.min(...rs.map((r) => r.left));
  return { top, left, width: Math.max(...rs.map((r) => r.right)) - left, height: Math.max(...rs.map((r) => r.bottom)) - top };
} });

export const SCENARIOS = {
  "panneau-chaleur": {
    now: SUMMER, hass: () => makeHass({ rules: hotRules, covers: hotCovers, summer: true }),
    act: async (el) => { el.shadowRoot.querySelector(".page").style.minHeight = "0"; },
    target: (el) => el.shadowRoot.querySelector(".page"), crop: { maxH: 770 },
  },
  "statut-chaleur": {
    now: SUMMER, hass: () => makeHass({ rules: hotRules, covers: hotCovers }), target: statusCard, margin: 12,
  },
  "journal": {
    now: SUMMER, hass: () => makeHass({ rules: hotRules, covers: hotCovers }),
    target: (el) => el.shadowRoot.getElementById("journal"), margin: 12,
  },
  "statut-froid-soleil": {
    now: WINTER, hass: () => makeHass({ rules: coldRules }), target: statusCard, margin: 12,
  },
  "statut-froid-ferme": {
    now: "2026-12-21T09:40:00+01:00",
    hass: () => makeHass({
      rules: {
        ...coldRules,
        sejour: rule("cold", 0, "froid (3 °C), ciel couvert (cloudy) : volets fermés pour limiter les pertes", coldDetails({
          froid: coldFroid({ meteo: "cloudy", ciel_degage: false, azimut: 141, elevation: 8, azimut_min: 100, azimut_max: 260, soleil_mesure: false, facade_ensoleillee: false }),
          prochains: [{ type: "ouverture", heure: "2026-12-21T11:00:00+01:00", cible: 100, soleil: false, selon_luminosite: false, statut: "horaire", motif: "plage_garantie" }],
        }), { since: "2026-12-21T07:30:00+01:00", volets: volets([["cover.baie_sejour", 0, "a_la_cible", 0], ["cover.fenetre_salon", 0, "a_la_cible", 0], ["cover.porte_fenetre_cuisine", 0, "a_la_cible", 0]]) }),
      },
      covers: { "cover.baie_sejour": 0, "cover.fenetre_salon": 0, "cover.porte_fenetre_cuisine": 0 },
    }),
    target: statusCard, margin: 12,
  },
  "statut-fin-froid": {
    now: "2026-12-21T13:50:00+01:00",
    hass: () => makeHass({
      rules: {
        ...coldRules,
        sejour: rule("cold_open", 100, "froid (9 °C), plage d'ouverture garantie (11:00–15:00)", coldDetails({
          froid: coldFroid({ temperature: 8.6, meteo: "cloudy", ciel_degage: false, azimut: 205, elevation: 17, azimut_min: 100, azimut_max: 260,
            soleil_mesure: false, facade_ensoleillee: false, dans_plage_ouverte: true, changement_temperature: "2026-12-21T14:12:00+01:00" }),
          prochains: [{ type: "fermeture", heure: "2026-12-21T15:00:00+01:00", cible: 0, soleil: false, selon_luminosite: false, statut: "horaire", motif: "fin_plage_garantie", sauf_soleil: true }],
        }), { since: "2026-12-21T11:00:00+01:00", volets: volets([["cover.baie_sejour", 100, "a_la_cible", 100], ["cover.fenetre_salon", 100, "a_la_cible", 100], ["cover.porte_fenetre_cuisine", 100, "a_la_cible", 100]]) }),
      },
    }),
    target: statusCard, margin: 12,
  },
  "fermeture-bloquee": {
    now: "2026-07-15T22:05:00+02:00",
    hass: () => makeHass({
      sunUp: false,
      rules: {
        ...hotRules,
        sejour: rule("night", 0, "hors plage horaire (07:30–21:30)", {
          plage_horaire: plage({ dans_la_plage: false }), jour: false, luminosite: lux(3),
          chaleur: { max_prevu: 31, seuil: 28, journee_chaude: false, active: true, evaluee: false }, prevision: prevision(31), froid: froidOff,
          prochains: [{ type: "ouverture", heure: "2026-07-16T07:30:00+02:00", cible: 100, soleil: false, selon_luminosite: true, statut: "horaire", jours_observes: 14 }],
        }, {
          since: "2026-07-15T21:30:00+02:00",
          attrs: { fermeture_bloquee_par: ["binary_sensor.porte_fenetre_cuisine"] },
          volets: volets([["cover.baie_sejour", 0, "a_la_cible", 0], ["cover.fenetre_salon", 0, "a_la_cible", 0], ["cover.porte_fenetre_cuisine", 100, "fermeture_bloquee", null]]),
        }),
      },
      covers: { "cover.baie_sejour": 0, "cover.fenetre_salon": 0, "cover.porte_fenetre_cuisine": 100 },
      extra: { "binary_sensor.porte_fenetre_cuisine": { state: "on", attributes: { friendly_name: "Porte-fenêtre cuisine (ouverture)" } } },
    }),
    target: statusCard, margin: 12,
  },
  "jour-nuit-confirmation": {
    now: "2026-12-21T08:04:00+01:00",
    hass: () => makeHass({
      rules: {
        ...coldRules,
        sejour: rule("night", 0, "en attente de luminosité suffisante", {
          plage_horaire: plage(), jour: false, luminosite: lux(640),
          confirmation: { vers: "jour", depuis: "2026-12-21T07:58:00+01:00", echeance: "2026-12-21T08:08:00+01:00" },
          chaleur: { max_prevu: 9, seuil: 28, journee_chaude: false, active: true, evaluee: false }, prevision: prevision(9),
          froid: { ...froidOff, temperature: 7.2 },
          prochains: [
            { type: "ouverture", heure: "2026-12-21T08:08:00+01:00", cible: 100, soleil: false, selon_luminosite: true, statut: "confirme" },
            { type: "fermeture", heure: "2026-12-21T21:30:00+01:00", cible: 0, soleil: false, selon_luminosite: true, statut: "horaire", jours_observes: 14 },
          ],
        }, { since: "2026-12-20T17:20:00+01:00", volets: volets([["cover.baie_sejour", 0, "a_la_cible", 0], ["cover.fenetre_salon", 0, "a_la_cible", 0], ["cover.porte_fenetre_cuisine", 0, "a_la_cible", 0]]) }),
      },
      covers: { "cover.baie_sejour": 0, "cover.fenetre_salon": 0, "cover.porte_fenetre_cuisine": 0 },
    }),
    target: statusCard, margin: 12,
  },
  "section-jour-nuit": {
    now: WINTER, hass: () => makeHass({ rules: coldRules, inherit: false }),
    act: async (el, wait) => {
      const radio = el.shadowRoot.querySelector('input[name="daynight"][value="sun"]');
      radio.checked = true; radio.dispatchEvent(new Event("change", { bubbles: true }));
      await wait(100);
    },
    target: (el) => sectionByTitle(el, "Jour et nuit"), margin: 12,
  },
  "section-meteo": {
    now: WINTER, hass: () => makeHass({ rules: coldRules }),
    act: async (el) => { tabByText(el, "Configuration commune").click(); },
    target: (el) => sectionByTitle(el, "Météo et soleil"), margin: 12,
  },
  "configuration-commune": {
    now: WINTER, hass: () => makeHass({ rules: coldRules }),
    act: async (el) => { tabByText(el, "Configuration commune").click(); },
    target: (el) => el.shadowRoot.querySelector(".page"), crop: { maxH: 640 },
  },
  "section-orientation": {
    now: WINTER, hass: () => makeHass({ rules: coldRules }),
    target: (el) => sectionByTitle(el, "Orientation de la façade"), margin: 12,
  },
  "section-securite": {
    now: WINTER, hass: () => makeHass({ rules: coldRules }),
    target: (el) => sectionByTitle(el, "Sécurité"), margin: 12,
  },
  "sections-repliees": {
    now: WINTER, hass: () => makeHass({ rules: coldRules }),
    act: async (el, wait) => {
      for (const t of ["Orientation de la façade", "Horaires", "Jour et nuit", "Météo et soleil", "Sécurité"]) el._toggleFold(t);
      await wait(100);
      localStorage.clear();
    },
    target: (el) => unionOf([sectionByTitle(el, "Orientation de la façade"), sectionByTitle(el, "Sécurité")]), margin: 12,
  },
  "section-notifications": {
    now: WINTER, hass: () => makeHass({ rules: coldRules }),
    act: async (el) => { tabByText(el, "Configuration commune").click(); },
    target: (el) => sectionByTitle(el, "Notifications"), margin: 12,
  },
  "section-alertes": {
    now: WINTER, hass: () => makeHass({ rules: coldRules }),
    target: (el) => sectionByTitle(el, "Alertes du groupe"), margin: 12,
  },
  "reglages-avances": {
    now: WINTER, hass: () => makeHass({ rules: coldRules }),
    act: async (el) => { tabByText(el, "Configuration commune").click(); },
    target: (el) => sectionByTitle(el, "Réglages avancés"), margin: 12,
  },
  "reglages-avances-ouverts": {
    now: WINTER, hass: () => makeHass({ rules: coldRules }),
    act: async (el, wait) => { tabByText(el, "Configuration commune").click(); await wait(100); click(el, "#advanced-toggle"); },
    target: (el) => sectionByTitle(el, "Réglages avancés"), margin: 12, crop: { maxH: 515 },
  },
  "heritage-groupe": {
    now: WINTER, hass: () => makeHass({ rules: coldRules }),
    target: (el) => sectionByTitle(el, "Horaires"), margin: 12,
  },
  "heritage-meteo": {
    now: WINTER, hass: () => makeHass({ rules: coldRules }),
    target: (el) => sectionByTitle(el, "Météo et soleil"), margin: 12, crop: { maxH: 900 },
  },
  "nouveau-groupe": {
    now: WINTER, hass: () => makeHass({ rules: coldRules }),
    act: async (el, wait) => {
      click(el, "#add"); await wait(100);
      const name = el.shadowRoot.querySelector('input[data-key="title"], input#title, input[name="title"]');
      if (name) { name.value = "Terrasse"; name.dispatchEvent(new Event("input", { bubbles: true })); }
      const picker = el.shadowRoot.getElementById("cover-picker");
      picker.value = "cover.veranda"; picker.dispatchEvent(new Event("change", { bubbles: true }));
      await wait(50);
      el.shadowRoot.getElementById("cover-add").disabled = false;
      el.shadowRoot.getElementById("cover-add").click();
      await wait(100);
      const again = el.shadowRoot.querySelector('input[data-key="title"], input#title, input[name="title"]');
      if (again) again.value = "Terrasse";
    },
    target: (el) => el.shadowRoot.querySelector(".page"), crop: { maxH: 700 },
  },
  "theme-sombre": {
    now: WINTER, dark: true, hass: () => makeHass({ rules: coldRules }),
    target: (el) => el.shadowRoot.querySelector(".page"), crop: { maxH: 770 },
  },
  "carte": {
    kind: "card", now: SUMMER, width: 520, config: { show_covers: true },
    hass: () => makeHass({ rules: hotRules, covers: hotCovers }),
  },
  "carte-froid": {
    kind: "card", now: WINTER, width: 520, config: {},
    hass: () => makeHass({ rules: coldRules }),
  },
  "carte-sombre": {
    kind: "card", now: "2026-07-15T22:05:00+02:00", width: 520, dark: true, config: {},
    hass: () => makeHass({
      sunUp: false,
      rules: Object.fromEntries(Object.keys(hotRules).map((k) => [k, rule("night", 0, "hors plage horaire (07:30–21:30)", {
        plage_horaire: plage({ dans_la_plage: false }), jour: false, luminosite: lux(3), prevision: prevision(31), froid: froidOff,
        chaleur: { max_prevu: 31, seuil: 28, journee_chaude: false, active: true, evaluee: false },
        prochains: [{ type: "ouverture", heure: "2026-07-16T07:30:00+02:00", cible: 100, soleil: false, selon_luminosite: true, statut: "horaire", jours_observes: 14 }],
      }, { since: "2026-07-15T21:30:00+02:00" })])),
      covers: Object.fromEntries(Object.keys(COVERS).map((c) => [c, 0])),
    }),
  },
  "carte-compacte": {
    kind: "card", now: SUMMER, width: 520, config: { layout: "compact", title: "Volets" },
    hass: () => makeHass({ rules: hotRules, covers: hotCovers }),
  },
  "carte-compacte-etroite": {
    kind: "card", now: SUMMER, width: 340, config: { layout: "compact" },
    hass: () => makeHass({ rules: { ...mixedRules }, covers: hotCovers }),
  },
  "carte-tuile": {
    kind: "card", now: SUMMER, width: 520, columns: 2,
    configs: ["sejour", "chambres", "bureau"].map((id) => ({ layout: "tile", entities: [`sensor.${id}_regle_active`] })),
    hass: () => makeHass({ rules: mixedRules, covers: hotCovers }),
  },
  "carte-tuile-sombre": {
    kind: "card", now: SUMMER, width: 520, columns: 2, dark: true,
    configs: [{ layout: "tile" }, { layout: "tile", entities: ["sensor.chambres_regle_active"] }, { layout: "compact" }],
    hass: () => makeHass({ rules: mixedRules, covers: hotCovers }),
  },
};
