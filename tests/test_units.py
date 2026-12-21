import pytest

from ingest.normalize import units as u


@pytest.mark.parametrize("text,expected", [
    ("7–15 W", (7.0, 15.0)),
    ("-25 to +80 °C", (-25.0, 80.0)),
    ("-25 – 80 °C", (-25.0, 80.0)),
    ("12–24 V", (12.0, 24.0)),
])
def test_range(text, expected):
    assert u.parse_range(text) == expected


def test_single_value_is_not_a_range():
    assert u.parse_range("15 W") is None


@pytest.mark.parametrize("text,expected", [("2,700 g", 2700.0), ("2.7 kg", 2700.0), ("164 g", 164.0)])
def test_weight(text, expected):
    assert u.parse_weight_g(text) == expected


def test_dimensions_with_unicode_times():
    assert u.parse_dimensions("173 × 230 × 66 mm") == (173.0, 230.0, 66.0)


def test_thousands_separator():
    assert u.first_int("1,024") == 1024


@pytest.mark.parametrize("text,expected", [("Yes", True), ("No", False), ("maybe", None)])
def test_bool(text, expected):
    assert u.parse_bool(text) is expected


def test_basis_never_guessed():
    assert u.parse_basis("INT8 TOPS (dense)") == "dense"
    assert u.parse_basis("") == "unknown"
