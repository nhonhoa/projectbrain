"""``parse_number`` / ``format_number`` and the template tags: shared cases, locale declaration."""

import json
import pathlib
from decimal import Decimal

import pytest
from django.template import Context, Template
from django.test import override_settings

from hub_ui.formatting import NUMBER_LOCALES, default_locale, format_number, parse_number

HERE = pathlib.Path(__file__).parent
CASES = json.loads((HERE / "number_parse_cases.json").read_text(encoding="utf-8"))["cases"]
LOCALES = ("vi-VN", "en-US", "none")


def parse(text, locale):
    # "none" = nothing declared: no argument and no setting
    return parse_number(text) if locale == "none" else parse_number(text, locale)


@pytest.mark.parametrize("locale", LOCALES)
def test_shared_cases(locale):
    for case in CASES:
        expected = case[locale]
        if expected == "ERR":
            with pytest.raises(ValueError):
                parse(case["text"], locale)
        elif expected is None:
            assert parse(case["text"], locale) is None, case
        else:
            got = parse(case["text"], locale)
            assert isinstance(got, Decimal) and got == Decimal(expected), (locale, case, got)
            assert not (got == 0 and got.is_signed()), case


def test_none_and_non_text():
    assert parse_number(None) is None and parse_number(None, "vi-VN") is None
    with pytest.raises(TypeError):
        parse_number(32.5, "vi-VN")


def test_undeclared_by_default():
    assert default_locale() is None
    assert format_number(Decimal("1234.5"), 2) == "1234.50"
    assert format_number("-1234567.5") == "-1234568"


def test_setting_declares_the_locale():
    with override_settings(HUB_NUMBER_LOCALE="vi-VN"):
        assert default_locale() == "vi-VN"
        assert parse_number("1.234") == Decimal("1234")
        assert format_number(Decimal("1234.5"), 2) == "1.234,50"
    with override_settings(HUB_NUMBER_LOCALE="en-US"):
        assert parse_number("1,234") == Decimal("1234")
        assert format_number(Decimal("1234.5"), 2) == "1,234.50"
        assert parse_number("1.234", "vi-VN") == Decimal("1234")  # the argument wins


def test_unknown_locale_is_not_a_bad_number():
    with pytest.raises(LookupError):
        parse_number("1", "xx-XX")
    with override_settings(HUB_NUMBER_LOCALE="xx-XX"), pytest.raises(LookupError):
        format_number(1)


@pytest.mark.parametrize("locale", [None, *NUMBER_LOCALES])
@pytest.mark.parametrize("value", ["0", "-0.001", "32.5", "1234.567", "12.345", "-9876543.21", "1000"])
@pytest.mark.parametrize("places", [0, 2, 3])
def test_format_reads_back(locale, value, places):
    """Prefilling a form with format_number then reading it with parse_number keeps the number."""
    text = format_number(Decimal(value), places, locale)
    assert parse_number(text, locale) == Decimal(format_number(Decimal(value), places))


def render(source, **context):
    return Template("{% load hub_ui %}" + source).render(Context(context))


def test_template_tags():
    assert render("<html {% hub_locale_attr %}>") == "<html >"
    assert render("{{ v|hub_number:3 }}", v=Decimal("12.345")) == "12.345"
    with override_settings(HUB_NUMBER_LOCALE="vi-VN"):
        assert render("<html {% hub_locale_attr %}>") == '<html data-hub-locale="vi-VN">'
        assert render("{{ v|hub_number:3 }}", v=Decimal("12.345")) == "12,345"
        assert render("{{ v|hub_number }}", v=1234567) == "1.234.567"
        assert render("{{ v|hub_number:2 }}", v=None) == ""
    with override_settings(HUB_NUMBER_LOCALE="xx-XX"), pytest.raises(LookupError):
        render("{% hub_locale_attr %}")
