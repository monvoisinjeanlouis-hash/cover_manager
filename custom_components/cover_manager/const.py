"""Constantes de Simple Cover Manager."""

DOMAIN = "cover_manager"

CONF_COVERS = "covers"
CONF_OPEN_TIME = "open_time"
CONF_CLOSE_TIME = "close_time"
CONF_OPEN_TIME_WE = "open_time_weekend"
CONF_CLOSE_TIME_WE = "close_time_weekend"
CONF_LUX_SENSOR = "lux_sensor"
CONF_LUX_OPEN = "lux_open"
CONF_LUX_CLOSE = "lux_close"
CONF_LUX_DELAY = "lux_delay"
# Sans capteur de luminosité : jour/nuit d'après le lever et le coucher du soleil.
CONF_SUN_MODE = "sun_mode"
CONF_SUNRISE_OFFSET = "sunrise_offset"
CONF_SUNSET_OFFSET = "sunset_offset"
CONF_HEAT_THRESHOLD = "heat_threshold"
CONF_HEAT_POSITION = "heat_position"
CONF_WEATHER = "weather_entity"
CONF_AZIMUTH_MIN = "azimuth_min"
CONF_AZIMUTH_MAX = "azimuth_max"
CONF_MIN_ELEVATION = "min_elevation"
CONF_WINDOW_SENSORS = "window_sensors"
# Activation des journées chaudes et froides (bêta), chacune par un interrupteur.
CONF_HEAT_ENABLED = "heat_enabled"
CONF_COLD_ENABLED = "cold_enabled"
CONF_COLD_THRESHOLD = "cold_threshold"
# Sonde de température extérieure facultative pour le mode froid ; sans elle,
# ou si elle est indisponible, la température actuelle de l'entité météo,
# qui reste obligatoire.
CONF_OUTDOOR_TEMP = "outdoor_temp_sensor"
# Plage d'ouverture garantie d'une journée froide : jamais dans le noir.
# Activable séparément ; sans elle, seul le soleil sur la façade ouvre.
CONF_COLD_OPEN_ENABLED = "cold_open_enabled"
CONF_COLD_OPEN_START = "cold_open_start"
CONF_COLD_OPEN_END = "cold_open_end"
# Seuil de luminosité facultatif qui signale le soleil en mode froid : avec un
# capteur de luminosité, il remplace l'état du ciel donné par l'entité météo.
CONF_COLD_LUX = "cold_lux"
# Capteur de soleil facultatif du mode froid, distinct de celui du jour/nuit :
# exposé comme la façade et sans saturer en plein soleil. Sans lui, le capteur
# de luminosité du jour/nuit sert aussi à mesurer le soleil.
CONF_COLD_LUX_SENSOR = "cold_lux_sensor"

# Réglages avancés : affinent la réactivité des modes chaleur et froid. Les
# valeurs par défaut conviennent à la plupart des installations ; elles évitent
# les allers-retours des volets autour des seuils.
CONF_HEAT_HYSTERESIS = "heat_hysteresis"  # °C sous le seuil (max prévu) pour quitter la journée chaude
CONF_COLD_HYSTERESIS = "cold_hysteresis"  # °C au-dessus du seuil (température actuelle) pour quitter le mode froid
# La température actuelle doit rester du même côté du seuil pendant ce délai
# avant d'entrer dans le mode froid ou d'en sortir.
CONF_COLD_TEMP_DELAY = "cold_temp_delay"  # minutes
# Un changement d'ensoleillement doit durer pour éviter de réagir à chaque nuage.
CONF_COLD_SUN_DELAY = "cold_sun_delay"  # minutes
# Le soleil d'hiver est bas : il entre loin dans les pièces même à faible
# hauteur ; l'élévation minimale de la chaleur (soleil d'été) exclurait les
# façades est et ouest tout l'hiver.
CONF_COLD_MIN_ELEVATION = "cold_min_elevation"  # °
# Avec un seuil de soleil, le soleil n'est perdu que sous ce pourcentage du
# seuil : pas de battement quand la mesure oscille (voile nuageux).
CONF_COLD_LUX_HYSTERESIS = "cold_lux_hysteresis"  # %
# États météo considérés comme ensoleillés pour profiter des apports solaires.
CONF_SUNNY_CONDITIONS = "sunny_conditions"
# Les prévisions changent lentement : inutile d'interroger le service chaque minute.
CONF_FORECAST_REFRESH = "forecast_refresh"  # minutes entre deux lectures
# États météo proposés pour le ciel dégagé (états standard de Home Assistant, de jour).
WEATHER_CONDITIONS = (
    "sunny", "partlycloudy", "cloudy", "windy", "windy-variant", "fog", "exceptional",
)

# Notifications : réglages globaux, sauf l'activation, propre à chaque groupe.
CONF_NOTIFY_ENABLED = "notify_enabled"
CONF_NOTIFY_TARGETS = "notify_targets"  # Entités notify ; vide : aucun envoi.
CONF_NOTIFY_BLOCKED = "notify_blocked"  # Fermeture bloquée par une ouverture
CONF_NOTIFY_BLOCKED_DELAY = "notify_blocked_delay"  # minutes
CONF_NOTIFY_UNAVAILABLE = "notify_unavailable"  # Volet indisponible
CONF_NOTIFY_UNAVAILABLE_DELAY = "notify_unavailable_delay"  # minutes
CONF_NOTIFY_MODES = "notify_modes"  # Entrée et sortie des journées chaudes et froides

# Configuration commune : chaque groupe hérite, section par section, des
# réglages centraux ou garde les siens. Le nom, les volets, l'orientation de la
# façade (azimut), les capteurs d'ouverture et l'activation des journées chaude
# et froide (interrupteurs du groupe) restent propres à chaque groupe.
CONF_INHERIT_SCHEDULE = "inherit_schedule"
CONF_INHERIT_DAYNIGHT = "inherit_daynight"
CONF_INHERIT_HEAT = "inherit_heat"
INHERITABLE_SECTIONS = {
    CONF_INHERIT_SCHEDULE: (
        CONF_OPEN_TIME, CONF_CLOSE_TIME, CONF_OPEN_TIME_WE, CONF_CLOSE_TIME_WE,
    ),
    CONF_INHERIT_DAYNIGHT: (
        CONF_SUN_MODE, CONF_SUNRISE_OFFSET, CONF_SUNSET_OFFSET,
        CONF_LUX_SENSOR, CONF_LUX_OPEN, CONF_LUX_CLOSE, CONF_LUX_DELAY,
    ),
    CONF_INHERIT_HEAT: (
        CONF_WEATHER, CONF_HEAT_THRESHOLD, CONF_HEAT_POSITION,
        CONF_MIN_ELEVATION, CONF_COLD_THRESHOLD, CONF_OUTDOOR_TEMP,
        CONF_COLD_OPEN_ENABLED, CONF_COLD_OPEN_START, CONF_COLD_OPEN_END, CONF_COLD_LUX,
        CONF_COLD_LUX_SENSOR,
    ),
}
INHERITABLE_KEYS = frozenset(k for keys in INHERITABLE_SECTIONS.values() for k in keys)
# Réglages avancés : globaux à toute l'intégration. Ils ne se règlent que dans
# la configuration commune et s'appliquent à tous les groupes, sans surcharge.
ADVANCED_KEYS = frozenset({
    CONF_HEAT_HYSTERESIS, CONF_COLD_HYSTERESIS, CONF_COLD_TEMP_DELAY,
    CONF_COLD_SUN_DELAY, CONF_COLD_MIN_ELEVATION, CONF_COLD_LUX_HYSTERESIS,
    CONF_SUNNY_CONDITIONS, CONF_FORECAST_REFRESH,
})
# Réglages enregistrés dans la configuration commune.
# Lus directement dans la configuration commune par les notifications : les
# modifier ne recharge aucun groupe.
NOTIFY_KEYS = frozenset({
    CONF_NOTIFY_TARGETS, CONF_NOTIFY_BLOCKED, CONF_NOTIFY_BLOCKED_DELAY,
    CONF_NOTIFY_UNAVAILABLE, CONF_NOTIFY_UNAVAILABLE_DELAY, CONF_NOTIFY_MODES,
})
# Réglages absents des groupes.
GLOBAL_KEYS = ADVANCED_KEYS | NOTIFY_KEYS
CENTRAL_KEYS = INHERITABLE_KEYS | GLOBAL_KEYS
# Configuration commune chargée en mémoire, lue par chaque coordinateur.
DATA_CENTRAL = "cover_manager_central"
# Passages jour / nuit appris, partagés par les groupes (voir daylight.py).
DATA_DAYLIGHT = "cover_manager_daylight"
# Journal des mouvements de chaque groupe (voir journal.py).
DATA_JOURNAL = "cover_manager_journal"
# Alertes en cours et envoi des notifications (voir notifier.py).
DATA_NOTIFIER = "cover_manager_notifier"

DEFAULTS = {
    CONF_OPEN_TIME: "08:00:00",
    CONF_CLOSE_TIME: "20:00:00",
    CONF_LUX_OPEN: 500,
    CONF_LUX_CLOSE: 200,
    CONF_LUX_DELAY: 10,
    CONF_SUN_MODE: False,
    CONF_SUNRISE_OFFSET: 0,
    CONF_SUNSET_OFFSET: 0,
    CONF_HEAT_THRESHOLD: 28,
    CONF_HEAT_POSITION: 30,
    CONF_AZIMUTH_MIN: 90,
    CONF_AZIMUTH_MAX: 270,
    CONF_MIN_ELEVATION: 15,
    # La protection chaleur reste active par défaut, comme avant l'interrupteur.
    CONF_HEAT_ENABLED: True,
    CONF_COLD_ENABLED: False,
    CONF_COLD_THRESHOLD: 6,
    # Plage garantie active par défaut, comme avant son interrupteur.
    CONF_COLD_OPEN_ENABLED: True,
    CONF_COLD_OPEN_START: "11:00:00",
    CONF_COLD_OPEN_END: "15:00:00",
    CONF_HEAT_HYSTERESIS: 2,
    CONF_COLD_HYSTERESIS: 2,
    CONF_COLD_TEMP_DELAY: 30,
    CONF_COLD_SUN_DELAY: 15,
    CONF_COLD_MIN_ELEVATION: 5,
    CONF_COLD_LUX_HYSTERESIS: 70,
    CONF_SUNNY_CONDITIONS: ["sunny", "partlycloudy"],
    CONF_FORECAST_REFRESH: 30,
    CONF_NOTIFY_ENABLED: True,
    CONF_NOTIFY_TARGETS: [],
    CONF_NOTIFY_BLOCKED: True,
    CONF_NOTIFY_BLOCKED_DELAY: 15,
    CONF_NOTIFY_UNAVAILABLE: True,
    CONF_NOTIFY_UNAVAILABLE_DELAY: 30,
    CONF_NOTIFY_MODES: True,
}

# Après un échec (entité météo pas encore chargée au démarrage, service en
# erreur…), un nouvel essai rapide évite de rester sans prévision une demi-heure.
FORECAST_RETRY = 1  # minutes

# Identifiants stables des règles exposées par le capteur "Règle active".
RULE_PAUSED = "paused"
RULE_WAITING = "waiting"
RULE_NIGHT = "night"
RULE_DAY = "day"
RULE_HEAT = "heat"
RULE_COLD = "cold"
RULE_COLD_SUN = "cold_sun"
RULE_COLD_OPEN = "cold_open"

# Panneau de gestion dans l'interface Home Assistant.
CONF_SHOW_IN_SIDEBAR = "show_in_sidebar"
PANEL_URL = "cover-manager"
PANEL_COMPONENT = "cover-manager-panel"
PANEL_TITLE = "Volets"
PANEL_ICON = "mdi:window-shutter-cog"
PANEL_STATIC_URL = "/cover_manager_static"
# Carte de tableau de bord (type: custom:cover-manager-card), servie avec le panneau.
CARD_FILE = "cover-manager-card.js"
