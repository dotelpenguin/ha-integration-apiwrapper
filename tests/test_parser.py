"""Tests for the pure helpers."""

import pytest

from custom_components.nofrills_api_wrapper.parser import (
    build_url,
    coerce_value,
    detect_variables,
    guess_type,
    is_valid_host,
    normalize_host,
    parse_options,
    to_wire,
)


def test_detect_query_variable():
    found = detect_variables("/setpro.cgi?playindex=1")
    assert [(v.name, v.example, v.guessed_type) for v in found] == [("playindex", "1", "number")]


def test_detect_placeholders_and_mixed():
    found = detect_variables("api/{channel}/set?mute=false&label=Studio%20A&x={y}")
    assert [(v.name, v.guessed_type) for v in found] == [
        ("channel", "text"),
        ("y", "text"),
        ("mute", "boolean"),
        ("label", "text"),
    ]
    assert found[3].example == "Studio A"


@pytest.mark.parametrize(
    ("example", "expected"),
    [
        ("1", "number"),
        ("-2.5", "number"),
        ("true", "boolean"),
        ("OFF", "boolean"),
        ("abc", "text"),
        ("nan", "text"),
    ],
)
def test_guess_type(example, expected):
    assert guess_type(example) == expected


def test_hosts():
    assert normalize_host("10.0.13.213/") == "http://10.0.13.213"
    assert normalize_host("https://x.local") == "https://x.local"
    assert is_valid_host("10.0.13.213")
    assert not is_valid_host("ftp://x")
    assert not is_valid_host("http://")


def test_build_url_query_substitution_keeps_order_and_encodes():
    url = build_url("10.0.13.213", "/setpro.cgi?a=1&playindex=1&b=2", {"playindex": "5"})
    assert url == "http://10.0.13.213/setpro.cgi?a=1&playindex=5&b=2"
    url = build_url("h", "/x?name=a", {"name": "Studio A&B"})
    assert url == "http://h/x?name=Studio%20A%26B"


def test_build_url_placeholders():
    url = build_url("http://h", "/api/{ch}/set?v={val}", {"ch": "a/b", "val": "3"})
    assert url == "http://h/api/a%2Fb/set?v=3"


def test_parse_options():
    assert parse_options("Studio A=1\nStudio B=2\n\n3, Studio A=9") == [
        {"label": "Studio A", "value": "1"},
        {"label": "Studio B", "value": "2"},
        {"label": "3", "value": "3"},
    ]


def test_number_coerce_and_wire():
    var = {"name": "playindex", "type": "number", "min": 1, "max": 8}
    assert coerce_value(var, "5") == 5.0
    assert to_wire(var, 5.0) == "5"
    assert to_wire(var, 2.5) == "2.5"
    with pytest.raises(ValueError, match="at most 8"):
        coerce_value(var, 9)
    with pytest.raises(ValueError, match="must be a number"):
        coerce_value(var, "x")


def test_dropdown_by_label_or_value():
    var = {"name": "ch", "type": "dropdown", "options": [{"label": "Lobby", "value": "3"}]}
    assert coerce_value(var, "Lobby") == "3"
    assert coerce_value(var, 3) == "3"
    with pytest.raises(ValueError, match="one of: Lobby"):
        coerce_value(var, "4")


def test_boolean():
    var = {"name": "mute", "type": "boolean", "on_value": "yes", "off_value": "no"}
    assert coerce_value(var, "on") is True
    assert coerce_value(var, "no") is False
    assert to_wire(var, True) == "yes"


def test_text_limits():
    var = {"name": "t", "type": "text", "max_length": 3, "pattern": "[a-z]+"}
    assert coerce_value(var, "abc") == "abc"
    with pytest.raises(ValueError):
        coerce_value(var, "abcd")
    with pytest.raises(ValueError):
        coerce_value(var, "AB")


def test_extract_response():
    from custom_components.nofrills_api_wrapper.parser import extract_response

    body = "<status>\n  <channel>2</channel>\n</status>\n"
    assert extract_response(" OK \n", None) == "OK"
    assert extract_response(body, r"<channel>(\d+)</channel>") == "2"
    assert extract_response(body, r"\d+") == "2"
    assert extract_response(body, r"<volume>(\d+)") is None
