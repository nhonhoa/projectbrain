"""Reading and formatting numbers.

``format_number_vn`` / ``format_vnd`` are always Vietnamese: 1.234.567,89.

``parse_number`` / ``format_number`` follow the locale the project declares (the ``locale`` argument,
else the Django setting ``HUB_NUMBER_LOCALE``). With no locale declared they use plain machine
numbers (``1234.5``: dot = decimal, no grouping). The machine's or the browser's locale is never used.
Reading rules per locale (identical to ``HubFmt.parseNumber`` in hub-ui.js, shared cases in
``tests/number_parse_cases.json``), for a locale with grouping ``G`` and decimal ``D``:

- surrounding whitespace is trimmed, one leading ``-`` is allowed;
- with ``D``: exactly one, digits on both sides; the integer part is plain digits or groups
  ``d{1,3}(Gddd)+``;
- without ``D``: ``[1-9]d{0,2}(Gddd)+`` is a grouped integer; a single ``G`` that does not match
  that is a decimal point (vi-VN ``32.5`` = 32,5);
- anything else is an error: no character is ever silently dropped.

Rounding rule (identical to ``HubFmt`` in hub-ui.js): round half away from zero, applied to the
decimal number as written (``1.005`` -> ``1,01``, ``2.5`` -> ``3``, ``-2.5`` -> ``-3``). Floats are
read through their shortest repr, never through their binary value. A result that rounds to zero
has no sign. Empty / ``None`` / non-numeric input -> ``""``.
"""

import os
import re
from decimal import ROUND_HALF_UP, Context, Decimal, InvalidOperation
from typing import NamedTuple

_NUMBER_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_MAX_EXP = 400  # exponents beyond this are treated as non-numeric (same limit in hub-ui.js)


class NumberLocale(NamedTuple):
    group: str
    decimal: str


# A new locale is one line here and one in NUMBER_LOCALES of hub-ui.js (a test compares the two).
NUMBER_LOCALES = {
    "vi-VN": NumberLocale(group=".", decimal=","),
    "en-US": NumberLocale(group=",", decimal="."),
}

_TRIM = " \t\r\n\f\v\u00a0\u202f"  # same set as hub-ui.js (str.strip() and JS trim() differ)
_MACHINE_RE = re.compile(r"-?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)")


def default_locale():
    """The locale the project declares (Django setting ``HUB_NUMBER_LOCALE``), or None."""
    try:
        from django.conf import settings
    except ImportError:
        return None
    if not (settings.configured or os.environ.get("DJANGO_SETTINGS_MODULE")):
        return None
    return getattr(settings, "HUB_NUMBER_LOCALE", None) or None


def _rules(locale):
    """NumberLocale for ``locale`` (None = the project's), or None when nothing is declared."""
    name = default_locale() if locale is None else locale
    if name is None:
        return None
    try:
        return NUMBER_LOCALES[name]
    except KeyError:
        known = ", ".join(sorted(NUMBER_LOCALES))
        raise LookupError(f"unknown number locale {name!r} (known: {known})") from None


def parse_number(text, locale=None):
    """The number a person wrote, as ``Decimal``. Empty / ``None`` -> None, malformed -> ValueError.

    ``locale`` defaults to the project's declared one; with none declared the text must be a plain
    machine number (``-1234.5``). See the module docstring for the rules.
    """
    rules = _rules(locale)
    if text is None:
        return None
    if not isinstance(text, str):
        raise TypeError(f"parse_number() reads text, not {type(text).__name__}")
    body = text.strip(_TRIM)
    if not body:
        return None
    if rules is None:
        if not _MACHINE_RE.fullmatch(body):
            raise ValueError(f"not a number: {text!r}")
        number = Decimal(body)
    else:
        number = _read_localized(body, rules)
        if number is None:
            raise ValueError(f"not a number: {text!r}")
    return number.copy_abs() if number == 0 else number


def _read_localized(body, rules):
    sign = "-" if body.startswith("-") else ""
    digits = body[len(sign):]
    group, dec = re.escape(rules.group), re.escape(rules.decimal)
    with_decimal = re.fullmatch(rf"([0-9]+|[0-9]{{1,3}}(?:{group}[0-9]{{3}})+){dec}([0-9]+)", digits)
    if with_decimal:
        integer, fraction = with_decimal.group(1).replace(rules.group, ""), with_decimal.group(2)
    elif re.fullmatch(rf"[1-9][0-9]{{0,2}}(?:{group}[0-9]{{3}})+", digits):
        integer, fraction = digits.replace(rules.group, ""), ""
    else:
        lone = re.fullmatch(rf"([0-9]+)(?:{group}([0-9]+))?", digits)
        if not lone:
            return None
        integer, fraction = lone.group(1), lone.group(2) or ""
    return Decimal(f"{sign}{integer}.{fraction}" if fraction else sign + integer)


def _to_decimal(value):
    """The decimal number as written, or None when it is empty / not a finite number."""
    if value is None:
        return None
    if isinstance(value, bool):
        return Decimal(int(value))
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(repr(value)) if value == value and abs(value) != float("inf") else None
    if isinstance(value, Decimal):
        return value if value.is_finite() and abs(value.adjusted()) <= _MAX_EXP else None
    if isinstance(value, str):
        text = value.strip()
        if not _NUMBER_RE.fullmatch(text):
            return None
        exp = re.search(r"[eE]([+-]?\d+)$", text)
        if exp and abs(int(exp.group(1))) > _MAX_EXP:
            return None
        return Decimal(text)
    return None


def _format(value, decimal_places, group, decimal):
    number = _to_decimal(value)
    if number is None:
        return ""
    places = max(0, int(decimal_places))
    context = Context(prec=len(number.as_tuple().digits) + _MAX_EXP + places + 10)
    try:
        rounded = number.quantize(Decimal((0, (1,), -places)), rounding=ROUND_HALF_UP, context=context)
    except InvalidOperation:
        return ""
    text = format(abs(rounded), "f")  # abs: no "-0" / "-0,00"
    sign = "-" if rounded < 0 else ""
    integer, _, fraction = text.partition(".")
    if group:
        integer = re.sub(r"\B(?=(?:\d{3})+(?!\d))", group, integer)
    return sign + integer + (decimal + fraction if fraction else "")


def format_number(value, decimal_places=0, locale=None):
    """Format a machine value the way ``parse_number`` reads it back with the same ``locale``.

    With no locale declared: plain machine number (``1234.50``). Same rounding as
    ``format_number_vn``. Empty / ``None`` / non-numeric -> ``""``.
    """
    rules = _rules(locale)
    group, decimal = rules if rules else ("", ".")
    return _format(value, decimal_places, group, decimal)


def format_number_vn(value, decimal_places=0):
    """Format a number the Vietnamese way: 1.234.567,890 (half away from zero, see module doc)."""
    return _format(value, decimal_places, *NUMBER_LOCALES["vi-VN"])


def format_vnd(value):
    """Currency without decimals. Example: 1.500.000"""
    return format_number_vn(value, decimal_places=0)
