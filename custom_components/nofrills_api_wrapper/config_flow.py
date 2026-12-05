"""Setup screens: the endpoint first, then one pair of screens per variable."""

from __future__ import annotations

import re
from typing import Any

from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigFlow, ConfigFlowResult
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import voluptuous as vol

from .const import (
    AUTH_BASIC,
    AUTH_NONE,
    AUTH_TYPES,
    CONF_AUTH,
    CONF_HOST,
    CONF_METHOD,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_PATH,
    CONF_RESPONSE_PATTERN,
    CONF_TIMEOUT,
    CONF_USERNAME,
    CONF_VARIABLES,
    CONF_VERIFY_SSL,
    DEFAULT_TIMEOUT,
    DOMAIN,
    METHODS,
    TYPE_BOOLEAN,
    TYPE_DROPDOWN,
    TYPE_NUMBER,
    TYPE_TEXT,
    VAR_DEFAULT,
    VAR_MAX,
    VAR_MAX_LENGTH,
    VAR_MIN,
    VAR_NAME,
    VAR_OFF_VALUE,
    VAR_ON_VALUE,
    VAR_OPTIONS,
    VAR_PATTERN,
    VAR_STEP,
    VAR_TYPE,
    VARIABLE_TYPES,
)
from .parser import (
    DetectedVariable,
    coerce_value,
    detect_variables,
    is_valid_host,
    normalize_host,
    normalize_path,
    parse_options,
)

_TEXT = TextSelector()
_PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
_MULTILINE = TextSelector(TextSelectorConfig(multiline=True))
_BOX = NumberSelectorConfig(mode=NumberSelectorMode.BOX, step="any")


def _user_schema(defaults: dict[str, Any], keep_password: bool = False) -> vol.Schema:
    def d(key: str, fallback: Any = None) -> dict[str, Any]:
        value = defaults.get(key, fallback)
        return {} if value is None else {"default": value}

    return vol.Schema(
        {
            vol.Required(CONF_NAME, **d(CONF_NAME)): _TEXT,
            vol.Required(CONF_HOST, **d(CONF_HOST)): _TEXT,
            vol.Required(CONF_PATH, **d(CONF_PATH)): _TEXT,
            vol.Required(CONF_AUTH, **d(CONF_AUTH, AUTH_BASIC)): SelectSelector(
                SelectSelectorConfig(
                    options=AUTH_TYPES,
                    mode=SelectSelectorMode.DROPDOWN,
                    translation_key="auth",
                )
            ),
            vol.Optional(CONF_USERNAME, **d(CONF_USERNAME)): _TEXT,
            vol.Optional(CONF_PASSWORD, **({} if keep_password else d(CONF_PASSWORD))): _PASSWORD,
            vol.Required(CONF_METHOD, **d(CONF_METHOD, "GET")): SelectSelector(
                SelectSelectorConfig(options=METHODS, mode=SelectSelectorMode.DROPDOWN)
            ),
            vol.Required(CONF_TIMEOUT, **d(CONF_TIMEOUT, DEFAULT_TIMEOUT)): NumberSelector(
                NumberSelectorConfig(min=1, max=120, step=1, mode=NumberSelectorMode.BOX)
            ),
            vol.Required(CONF_VERIFY_SSL, **d(CONF_VERIFY_SSL, True)): BooleanSelector(),
            vol.Optional(
                CONF_RESPONSE_PATTERN,
                description={"suggested_value": defaults.get(CONF_RESPONSE_PATTERN)},
            ): _TEXT,
        }
    )


def _settings_schema(vtype: str, detected: DetectedVariable) -> vol.Schema:
    example = detected.example
    if vtype == TYPE_NUMBER:
        try:
            default = float(example)
        except ValueError:
            default = 0
        return vol.Schema(
            {
                vol.Required(VAR_DEFAULT, default=default): NumberSelector(_BOX),
                vol.Optional(VAR_MIN): NumberSelector(_BOX),
                vol.Optional(VAR_MAX): NumberSelector(_BOX),
                vol.Required(VAR_STEP, default=1): NumberSelector(_BOX),
            }
        )
    if vtype == TYPE_DROPDOWN:
        return vol.Schema(
            {
                vol.Required(VAR_OPTIONS, default=example): _MULTILINE,
                vol.Required(VAR_DEFAULT, default=example): _TEXT,
            }
        )
    if vtype == TYPE_BOOLEAN:
        on_value, off_value = "1", "0"
        lowered = example.lower()
        for on, off in (("true", "false"), ("on", "off"), ("yes", "no")):
            if lowered in (on, off):
                on_value, off_value = (on, off) if example.islower() else (on.upper(), off.upper())
        return vol.Schema(
            {
                vol.Required(VAR_ON_VALUE, default=on_value): _TEXT,
                vol.Required(VAR_OFF_VALUE, default=off_value): _TEXT,
                vol.Required(
                    VAR_DEFAULT, default=lowered in ("true", "on", "yes", "1")
                ): BooleanSelector(),
            }
        )
    return vol.Schema(
        {
            vol.Optional(VAR_DEFAULT, default=example): _TEXT,
            vol.Optional(VAR_MAX_LENGTH): NumberSelector(
                NumberSelectorConfig(min=1, max=255, step=1, mode=NumberSelectorMode.BOX)
            ),
            vol.Optional(VAR_PATTERN): _TEXT,
        }
    )


def _valid_regex(pattern: str | None) -> bool:
    if not pattern:
        return True
    try:
        re.compile(pattern)
    except re.error:
        return False
    return True


def _existing_suggestions(existing: dict[str, Any]) -> dict[str, Any]:
    """Turn a stored variable back into form values."""
    values = {k: v for k, v in existing.items() if k not in (VAR_NAME, VAR_TYPE) and v is not None}
    if existing[VAR_TYPE] == TYPE_DROPDOWN:
        values[VAR_OPTIONS] = "\n".join(
            o["value"] if o["label"] == o["value"] else f"{o['label']}={o['value']}"
            for o in existing.get(VAR_OPTIONS, [])
        )
        for option in existing.get(VAR_OPTIONS, []):
            if option["value"] == existing.get(VAR_DEFAULT):
                values[VAR_DEFAULT] = option["label"]
    return values


def build_variable(
    name: str, vtype: str, user_input: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, str]]:
    """Turn the settings form into a stored variable, plus any form errors."""
    errors: dict[str, str] = {}
    var: dict[str, Any] = {VAR_NAME: name, VAR_TYPE: vtype}
    if vtype == TYPE_NUMBER:
        var[VAR_MIN] = user_input.get(VAR_MIN)
        var[VAR_MAX] = user_input.get(VAR_MAX)
        var[VAR_STEP] = user_input.get(VAR_STEP) or 1
        if var[VAR_STEP] <= 0:
            errors[VAR_STEP] = "invalid_step"
        if var[VAR_MIN] is not None and var[VAR_MAX] is not None and var[VAR_MIN] > var[VAR_MAX]:
            errors[VAR_MAX] = "min_above_max"
    elif vtype == TYPE_DROPDOWN:
        var[VAR_OPTIONS] = parse_options(user_input.get(VAR_OPTIONS, ""))
        if not var[VAR_OPTIONS]:
            errors[VAR_OPTIONS] = "no_options"
    elif vtype == TYPE_BOOLEAN:
        var[VAR_ON_VALUE] = user_input[VAR_ON_VALUE]
        var[VAR_OFF_VALUE] = user_input[VAR_OFF_VALUE]
        if var[VAR_ON_VALUE] == var[VAR_OFF_VALUE]:
            errors[VAR_OFF_VALUE] = "same_on_off"
    else:
        max_length = user_input.get(VAR_MAX_LENGTH)
        var[VAR_MAX_LENGTH] = int(max_length) if max_length else None
        var[VAR_PATTERN] = user_input.get(VAR_PATTERN) or None
        if var[VAR_PATTERN]:
            try:
                re.compile(var[VAR_PATTERN])
            except re.error:
                errors[VAR_PATTERN] = "invalid_pattern"
    if errors:
        return var, errors
    try:
        var[VAR_DEFAULT] = coerce_value(var, user_input.get(VAR_DEFAULT, ""))
    except ValueError:
        errors[VAR_DEFAULT] = "default_not_accepted"
    return var, errors


class ApiWrapperConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle setup of one endpoint."""

    VERSION = 1

    def __init__(self) -> None:
        """Start empty."""
        self._existing: dict[str, dict[str, Any]] = {}
        self._data: dict[str, Any] = {}
        self._pending: list[DetectedVariable] = []
        self._current: DetectedVariable | None = None
        self._current_type: str = TYPE_TEXT
        self._variables: list[dict[str, Any]] = []

    @property
    def _reconfiguring(self) -> bool:
        return self.source == SOURCE_RECONFIGURE

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit an existing endpoint: the same screens, filled in with its settings."""
        entry = self._get_reconfigure_entry()
        self._existing = {var[VAR_NAME]: var for var in entry.data.get(CONF_VARIABLES, [])}
        return await self.async_step_user(user_input)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Name, host, path and connection settings."""
        errors: dict[str, str] = {}
        if user_input is not None and self._reconfiguring and not user_input.get(CONF_PASSWORD):
            user_input = {
                **user_input,
                CONF_PASSWORD: self._get_reconfigure_entry().data.get(CONF_PASSWORD, ""),
            }
        if user_input is not None:
            if not is_valid_host(user_input[CONF_HOST]):
                errors[CONF_HOST] = "invalid_host"
            elif user_input[CONF_AUTH] != AUTH_NONE and not user_input.get(CONF_USERNAME):
                errors[CONF_USERNAME] = "username_required"
            elif not _valid_regex(user_input.get(CONF_RESPONSE_PATTERN)):
                errors[CONF_RESPONSE_PATTERN] = "invalid_pattern"
            else:
                self._data = {
                    **user_input,
                    CONF_HOST: normalize_host(user_input[CONF_HOST]),
                    CONF_PATH: normalize_path(user_input[CONF_PATH]),
                    CONF_TIMEOUT: int(user_input[CONF_TIMEOUT]),
                }
                self._pending = detect_variables(self._data[CONF_PATH])
                self._variables = []
                return await self._next_variable()
        if self._reconfiguring:
            current = user_input or {
                **self._get_reconfigure_entry().data,
                CONF_NAME: self._get_reconfigure_entry().title,
            }
            return self.async_show_form(
                step_id="reconfigure",
                data_schema=_user_schema(current, keep_password=True),
                errors=errors,
            )
        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(user_input or {}),
            errors=errors,
        )

    async def _next_variable(self) -> ConfigFlowResult:
        if not self._pending:
            if self._reconfiguring:
                return self.async_update_reload_and_abort(
                    self._get_reconfigure_entry(),
                    title=self._data[CONF_NAME],
                    data={**self._data, CONF_VARIABLES: self._variables},
                )
            return self.async_create_entry(
                title=self._data[CONF_NAME],
                data={**self._data, CONF_VARIABLES: self._variables},
            )
        self._current = self._pending.pop(0)
        return await self.async_step_variable_type()

    def _placeholders(self) -> dict[str, str]:
        assert self._current is not None
        return {
            "name": self._current.name,
            "example": self._current.example or "(none)",
            "position": str(len(self._variables) + 1),
            "total": str(len(self._variables) + 1 + len(self._pending)),
        }

    async def async_step_variable_type(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the type for the current variable."""
        assert self._current is not None
        if user_input is not None:
            self._current_type = user_input[VAR_TYPE]
            return await self.async_step_variable_settings()
        return self.async_show_form(
            step_id="variable_type",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        VAR_TYPE,
                        default=self._existing.get(self._current.name, {}).get(
                            VAR_TYPE, self._current.guessed_type
                        ),
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=VARIABLE_TYPES,
                            mode=SelectSelectorMode.LIST,
                            translation_key="variable_type",
                        )
                    )
                }
            ),
            description_placeholders=self._placeholders(),
        )

    async def async_step_variable_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Default and accepted values for the current variable."""
        assert self._current is not None
        errors: dict[str, str] = {}
        schema = _settings_schema(self._current_type, self._current)
        existing = self._existing.get(self._current.name)
        if existing and existing[VAR_TYPE] == self._current_type:
            schema = self.add_suggested_values_to_schema(schema, _existing_suggestions(existing))
        if user_input is not None:
            var, errors = build_variable(self._current.name, self._current_type, user_input)
            if not errors:
                self._variables.append(var)
                return await self._next_variable()
            schema = self.add_suggested_values_to_schema(schema, user_input)
        return self.async_show_form(
            step_id=f"variable_{self._current_type}",
            data_schema=schema,
            errors=errors,
            description_placeholders=self._placeholders(),
        )

    async def async_step_variable_number(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Settings form for a number variable."""
        return await self.async_step_variable_settings(user_input)

    async def async_step_variable_dropdown(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Settings form for a dropdown variable."""
        return await self.async_step_variable_settings(user_input)

    async def async_step_variable_boolean(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Settings form for a boolean variable."""
        return await self.async_step_variable_settings(user_input)

    async def async_step_variable_text(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Settings form for a text variable."""
        return await self.async_step_variable_settings(user_input)
