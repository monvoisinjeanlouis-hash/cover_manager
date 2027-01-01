"""Config flow + options flow."""
from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TimeSelector,
)

from .const import *  # noqa: F403
from .const import (
    CENTRAL_KEYS,
    DEFAULTS,
    DOMAIN,
    GLOBAL_KEYS,
    INHERITABLE_SECTIONS,
    WEATHER_CONDITIONS,
)


def _num(min_, max_, step=1, unit=None):
    """Construit un sélecteur numérique avec ses bornes et son unité."""
    return NumberSelector(
        NumberSelectorConfig(
            min=min_, max=max_, step=step, mode=NumberSelectorMode.BOX,
            unit_of_measurement=unit,
        )
    )


def _suggest(o, key):
    """Propose la valeur enregistrée sans imposer sa présence dans les options."""
    return {"suggested_value": o.get(key)}


def _options_fields(o: dict) -> dict:
    d = lambda k: o.get(k, DEFAULTS[k])  # noqa: E731
    return {
        vol.Required(CONF_COVERS, default=o.get(CONF_COVERS, [])): EntitySelector(
            EntitySelectorConfig(domain="cover", multiple=True)
        ),
        # Orientation de la façade, propre au groupe.
        vol.Optional(CONF_AZIMUTH_MIN, default=d(CONF_AZIMUTH_MIN)): _num(0, 360, 1, "°"),
        vol.Optional(CONF_AZIMUTH_MAX, default=d(CONF_AZIMUTH_MAX)): _num(0, 360, 1, "°"),
        vol.Required(CONF_OPEN_TIME, default=d(CONF_OPEN_TIME)): TimeSelector(),
        vol.Required(CONF_CLOSE_TIME, default=d(CONF_CLOSE_TIME)): TimeSelector(),
        vol.Optional(CONF_OPEN_TIME_WE, description=_suggest(o, CONF_OPEN_TIME_WE)): TimeSelector(),
        vol.Optional(CONF_CLOSE_TIME_WE, description=_suggest(o, CONF_CLOSE_TIME_WE)): TimeSelector(),
        vol.Optional(CONF_LUX_SENSOR, description=_suggest(o, CONF_LUX_SENSOR)): EntitySelector(
            EntitySelectorConfig(domain="sensor", device_class="illuminance")
        ),
        vol.Optional(CONF_LUX_OPEN, default=d(CONF_LUX_OPEN)): _num(0, 100000, 10, "lx"),
        vol.Optional(CONF_LUX_CLOSE, default=d(CONF_LUX_CLOSE)): _num(0, 100000, 10, "lx"),
        vol.Optional(CONF_LUX_DELAY, default=d(CONF_LUX_DELAY)): _num(0, 120, 1, "min"),
        vol.Optional(CONF_SUN_MODE, default=d(CONF_SUN_MODE)): BooleanSelector(),
        vol.Optional(CONF_SUNRISE_OFFSET, default=d(CONF_SUNRISE_OFFSET)): _num(-240, 240, 1, "min"),
        vol.Optional(CONF_SUNSET_OFFSET, default=d(CONF_SUNSET_OFFSET)): _num(-240, 240, 1, "min"),
        vol.Optional(CONF_WEATHER, description=_suggest(o, CONF_WEATHER)): EntitySelector(
            EntitySelectorConfig(domain="weather")
        ),
        vol.Optional(CONF_HEAT_ENABLED, default=d(CONF_HEAT_ENABLED)): BooleanSelector(),
        vol.Optional(CONF_HEAT_THRESHOLD, default=d(CONF_HEAT_THRESHOLD)): _num(10, 45, 0.5, "°C"),
        vol.Optional(CONF_HEAT_POSITION, default=d(CONF_HEAT_POSITION)): _num(0, 100, 5, "%"),
        vol.Optional(CONF_MIN_ELEVATION, default=d(CONF_MIN_ELEVATION)): _num(0, 90, 1, "°"),
        # Bêta : journées froides, avec une plage d'ouverture garantie.
        vol.Optional(CONF_COLD_ENABLED, default=d(CONF_COLD_ENABLED)): BooleanSelector(),
        vol.Optional(CONF_COLD_THRESHOLD, default=d(CONF_COLD_THRESHOLD)): _num(-20, 15, 0.5, "°C"),
        vol.Optional(CONF_OUTDOOR_TEMP, description=_suggest(o, CONF_OUTDOOR_TEMP)): EntitySelector(
            EntitySelectorConfig(domain="sensor", device_class="temperature")
        ),
        vol.Optional(CONF_COLD_OPEN_ENABLED, default=d(CONF_COLD_OPEN_ENABLED)): BooleanSelector(),
        vol.Optional(CONF_COLD_OPEN_START, default=d(CONF_COLD_OPEN_START)): TimeSelector(),
        vol.Optional(CONF_COLD_OPEN_END, default=d(CONF_COLD_OPEN_END)): TimeSelector(),
        vol.Optional(CONF_COLD_LUX_SENSOR, description=_suggest(o, CONF_COLD_LUX_SENSOR)): EntitySelector(
            EntitySelectorConfig(domain="sensor", device_class="illuminance")
        ),
        vol.Optional(CONF_COLD_LUX, description=_suggest(o, CONF_COLD_LUX)): _num(0, 200000, 100, "lx"),
        vol.Optional(CONF_WINDOW_SENSORS, description=_suggest(o, CONF_WINDOW_SENSORS)): EntitySelector(
            EntitySelectorConfig(domain="binary_sensor", multiple=True)
        ),
        vol.Optional(CONF_NOTIFY_ENABLED, default=d(CONF_NOTIFY_ENABLED)): BooleanSelector(),
        # Notifications, globales : configuration commune uniquement.
        vol.Optional(CONF_NOTIFY_TARGETS, description=_suggest(o, CONF_NOTIFY_TARGETS)): EntitySelector(
            EntitySelectorConfig(domain="notify", multiple=True)
        ),
        vol.Optional(CONF_NOTIFY_BLOCKED, default=d(CONF_NOTIFY_BLOCKED)): BooleanSelector(),
        vol.Optional(CONF_NOTIFY_BLOCKED_DELAY, default=d(CONF_NOTIFY_BLOCKED_DELAY)): _num(0, 240, 1, "min"),
        vol.Optional(CONF_NOTIFY_UNAVAILABLE, default=d(CONF_NOTIFY_UNAVAILABLE)): BooleanSelector(),
        vol.Optional(CONF_NOTIFY_UNAVAILABLE_DELAY, default=d(CONF_NOTIFY_UNAVAILABLE_DELAY)): _num(1, 1440, 1, "min"),
        vol.Optional(CONF_NOTIFY_MODES, default=d(CONF_NOTIFY_MODES)): BooleanSelector(),
        # Réglages avancés, globaux : configuration commune uniquement.
        vol.Optional(CONF_HEAT_HYSTERESIS, default=d(CONF_HEAT_HYSTERESIS)): _num(0, 10, 0.5, "°C"),
        vol.Optional(CONF_COLD_HYSTERESIS, default=d(CONF_COLD_HYSTERESIS)): _num(0, 10, 0.5, "°C"),
        vol.Optional(CONF_COLD_TEMP_DELAY, default=d(CONF_COLD_TEMP_DELAY)): _num(0, 240, 1, "min"),
        vol.Optional(CONF_COLD_SUN_DELAY, default=d(CONF_COLD_SUN_DELAY)): _num(0, 120, 1, "min"),
        vol.Optional(CONF_COLD_MIN_ELEVATION, default=d(CONF_COLD_MIN_ELEVATION)): _num(0, 45, 1, "°"),
        vol.Optional(CONF_COLD_LUX_HYSTERESIS, default=d(CONF_COLD_LUX_HYSTERESIS)): _num(10, 100, 5, "%"),
        vol.Optional(CONF_SUNNY_CONDITIONS, default=list(d(CONF_SUNNY_CONDITIONS))): SelectSelector(
            SelectSelectorConfig(
                options=list(WEATHER_CONDITIONS), multiple=True,
                mode=SelectSelectorMode.LIST, translation_key="weather_condition",
            )
        ),
        vol.Optional(CONF_FORECAST_REFRESH, default=d(CONF_FORECAST_REFRESH)): _num(5, 240, 1, "min"),
        # Sections héritées de la configuration commune (désactivé par défaut).
        **{
            vol.Optional(flag, default=o.get(flag, False)): BooleanSelector()
            for flag in INHERITABLE_SECTIONS
        },
    }


def _options_schema(o: dict) -> vol.Schema:
    """Options d'un groupe : sans les réglages globaux."""
    return vol.Schema(
        {k: v for k, v in _options_fields(o).items() if k.schema not in GLOBAL_KEYS}
    )


def _central_schema(o: dict) -> vol.Schema:
    """Configuration commune : réglages héritables et réglages globaux."""
    return vol.Schema(
        {k: v for k, v in _options_fields(o).items() if k.schema in CENTRAL_KEYS}
    )


class CoverManagerConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1
    # 1.2 : activation des journées chaude et froide propre à chaque groupe.
    MINOR_VERSION = 2

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(
                title=user_input["name"], data={CONF_COVERS: user_input[CONF_COVERS]}
            )
        schema = vol.Schema(
            {
                vol.Required("name", default="Volets"): str,
                vol.Required(CONF_COVERS): EntitySelector(
                    EntitySelectorConfig(domain="cover", multiple=True)
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_panel(self, data):
        """Création depuis le panneau de gestion : nom et options déjà validés."""
        options = data["options"]
        return self.async_create_entry(
            title=data["title"],
            data={CONF_COVERS: options[CONF_COVERS]},
            options=options,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> CoverManagerOptionsFlow:
        return CoverManagerOptionsFlow()


class CoverManagerOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(step_id="init", data_schema=_options_schema(current))
