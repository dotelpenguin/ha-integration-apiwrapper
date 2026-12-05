"""Constants for No frills API Wrapper."""

from __future__ import annotations

DOMAIN = "nofrills_api_wrapper"

CONF_NAME = "name"
CONF_HOST = "host"
CONF_PATH = "path"
CONF_METHOD = "method"
CONF_AUTH = "auth"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_TIMEOUT = "timeout"
CONF_VERIFY_SSL = "verify_ssl"
CONF_VARIABLES = "variables"
CONF_RESPONSE_PATTERN = "response_pattern"

# Per-variable keys
VAR_NAME = "name"
VAR_TYPE = "type"
VAR_DEFAULT = "default"
VAR_MIN = "min"
VAR_MAX = "max"
VAR_STEP = "step"
VAR_OPTIONS = "options"
VAR_ON_VALUE = "on_value"
VAR_OFF_VALUE = "off_value"
VAR_MAX_LENGTH = "max_length"
VAR_PATTERN = "pattern"

TYPE_NUMBER = "number"
TYPE_DROPDOWN = "dropdown"
TYPE_BOOLEAN = "boolean"
TYPE_TEXT = "text"
VARIABLE_TYPES = [TYPE_NUMBER, TYPE_DROPDOWN, TYPE_BOOLEAN, TYPE_TEXT]

AUTH_NONE = "none"
AUTH_BASIC = "basic"
AUTH_DIGEST = "digest"
AUTH_TYPES = [AUTH_NONE, AUTH_BASIC, AUTH_DIGEST]

METHODS = ["GET", "POST"]

DEFAULT_TIMEOUT = 10
MAX_BODY_ATTR = 16384
MAX_STATE_LENGTH = 255

SERVICE_SEND = "send"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_VARIABLES = "variables"
