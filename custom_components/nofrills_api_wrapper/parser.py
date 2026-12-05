"""Pure helpers: find variables in a path, build URLs, check values.

Nothing in this module imports Home Assistant, so it can be unit tested alone.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

from .const import (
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
    VAR_TYPE,
)

PLACEHOLDER_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_\-]*)\}")
_BOOL_WORDS = {"true", "false", "on", "off", "yes", "no"}


@dataclass(frozen=True)
class DetectedVariable:
    """A variable found in the example path."""

    name: str
    example: str
    guessed_type: str


def normalize_host(host: str) -> str:
    """Return the host with a scheme and without a trailing slash."""
    host = host.strip()
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*://", host):
        host = f"http://{host}"
    return host.rstrip("/")


def normalize_path(path: str) -> str:
    """Return the path with a leading slash."""
    path = path.strip()
    if path and not path.startswith("/"):
        path = f"/{path}"
    return path


def is_valid_host(host: str) -> bool:
    """Check that a host has a usable scheme and network location."""
    parts = urlsplit(normalize_host(host))
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def guess_type(example: str) -> str:
    """Guess a variable type from its example value."""
    value = example.strip()
    if value.lower() in _BOOL_WORDS:
        return TYPE_BOOLEAN
    try:
        number = float(value)
    except ValueError:
        return TYPE_TEXT
    return TYPE_NUMBER if math.isfinite(number) else TYPE_TEXT


def detect_variables(path: str) -> list[DetectedVariable]:
    """Find variables: {placeholders} anywhere, plus every query parameter."""
    path = normalize_path(path)
    found: dict[str, DetectedVariable] = {}
    for match in PLACEHOLDER_RE.finditer(path):
        name = match.group(1)
        found.setdefault(name, DetectedVariable(name, "", TYPE_TEXT))
    query = urlsplit(path).query
    for name, value in parse_qsl(query, keep_blank_values=True):
        if not name or name in found or PLACEHOLDER_RE.fullmatch(value):
            continue
        found[name] = DetectedVariable(name, value, guess_type(value))
    return list(found.values())


def parse_options(text: str) -> list[dict[str, str]]:
    """Parse dropdown values, one per line or comma, as 'label=value' or 'value'."""
    options: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw in re.split(r"[\n,]", text):
        item = raw.strip()
        if not item:
            continue
        if "=" in item:
            label, _, value = item.partition("=")
            label, value = label.strip(), value.strip()
        else:
            label = value = item
        if not label or label in seen:
            continue
        seen.add(label)
        options.append({"label": label, "value": value})
    return options


def format_number(value: float) -> str:
    """Format a number without a trailing .0 for whole numbers."""
    if float(value).is_integer():
        return str(int(value))
    return repr(float(value))


def to_wire(variable: dict[str, Any], value: Any) -> str:
    """Turn a stored value into the string sent in the URL."""
    vtype = variable[VAR_TYPE]
    if vtype == TYPE_NUMBER:
        return format_number(float(value))
    if vtype == TYPE_BOOLEAN:
        return str(variable[VAR_ON_VALUE] if value else variable[VAR_OFF_VALUE])
    return "" if value is None else str(value)


def coerce_value(variable: dict[str, Any], value: Any) -> Any:
    """Check a value against a variable's accepted values and return it typed.

    Raises ValueError with a readable message when the value is not accepted.
    Dropdown values may be given by label or by value; the value is returned.
    """
    vtype = variable[VAR_TYPE]
    name = variable[VAR_NAME]
    if vtype == TYPE_NUMBER:
        try:
            number = float(value)
        except (TypeError, ValueError) as err:
            raise ValueError(f"{name} must be a number") from err
        low, high = variable.get(VAR_MIN), variable.get(VAR_MAX)
        if low is not None and number < low:
            raise ValueError(f"{name} must be at least {format_number(low)}")
        if high is not None and number > high:
            raise ValueError(f"{name} must be at most {format_number(high)}")
        return number
    if vtype == TYPE_BOOLEAN:
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in ("true", "on", "yes", "1", str(variable[VAR_ON_VALUE]).lower()):
            return True
        if text in ("false", "off", "no", "0", str(variable[VAR_OFF_VALUE]).lower()):
            return False
        raise ValueError(f"{name} must be on or off")
    if vtype == TYPE_DROPDOWN:
        text = str(value)
        for option in variable[VAR_OPTIONS]:
            if text in (option["value"], option["label"]):
                return option["value"]
        allowed = ", ".join(o["label"] for o in variable[VAR_OPTIONS])
        raise ValueError(f"{name} must be one of: {allowed}")
    text = "" if value is None else str(value)
    max_length = variable.get(VAR_MAX_LENGTH)
    if max_length and len(text) > max_length:
        raise ValueError(f"{name} must be at most {max_length} characters")
    pattern = variable.get(VAR_PATTERN)
    if pattern and not re.fullmatch(pattern, text):
        raise ValueError(f"{name} does not match the pattern {pattern}")
    return text


def default_value(variable: dict[str, Any]) -> Any:
    """Return the variable's default as a typed value."""
    return coerce_value(variable, variable.get(VAR_DEFAULT))


def extract_response(body: str, pattern: str | None) -> str | None:
    """Pick the value to show from a reply.

    Without a pattern, the whole reply with surrounding whitespace removed.
    With a regular expression, the first capture group if it has one,
    otherwise the whole match; None when it does not match.
    """
    if not pattern:
        return body.strip()
    match = re.search(pattern, body, re.DOTALL)
    if match is None:
        return None
    value = match.group(1) if match.re.groups else match.group(0)
    return (value or "").strip()


def build_url(host: str, path: str, wire_values: dict[str, str]) -> str:
    """Build the request URL, substituting the given values.

    Placeholders are replaced with the URL-encoded value. Query parameters
    keep their order; the ones named in wire_values get the new value.
    """
    path = normalize_path(path)

    def _sub(match: re.Match[str]) -> str:
        name = match.group(1)
        if name in wire_values:
            return quote(wire_values[name], safe="")
        return match.group(0)

    base, sep, query = path.partition("?")
    base = PLACEHOLDER_RE.sub(_sub, base)
    if sep:
        pairs = []
        for key, value in parse_qsl(query, keep_blank_values=True):
            placeholder = PLACEHOLDER_RE.fullmatch(value)
            if placeholder and placeholder.group(1) in wire_values:
                value = wire_values[placeholder.group(1)]
            elif key in wire_values:
                value = wire_values[key]
            pairs.append((key, value))
        query = urlencode(pairs, quote_via=quote, safe="")
        return f"{normalize_host(host)}{base}?{query}"
    return f"{normalize_host(host)}{base}"
