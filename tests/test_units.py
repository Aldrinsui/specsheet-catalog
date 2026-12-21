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
    assert u.parse_basis("not sparse (dense)") == "unknown"
    assert u.parse_basis("dense / sparse") == "unknown"


def test_m3_unit_and_field_edge_cases():
    from ingest.normalize.fields import apply_field

    assert u.parse_range("−25–60 °C") == (-25.0, 60.0)
    assert u.parse_range("-20~60 °C") == (-20.0, 60.0)
    assert u.parse_storage_gb("512 MB") == 0.5
    assert u.parse_storage_gb("2 TB") == 2048.0
    assert u.parse_weight_g("2.2 lb") == pytest.approx(997.9, abs=0.05)
    assert u.first_int("USB 3.0 (2 ports)") == 2
    assert u.first_int("3.5") is None
    assert u.parse_dimensions("115 x 41 mm (weight 700 g)") is None
    assert u.parse_bool("Yes (HDMI 2.0)") is True

    rec: dict = {}
    assert apply_field(rec, "memory_gb", "512 MB") == "0.5"
    assert rec["memory_gb"] == 0.5
    assert apply_field(rec, "power_raw", "30 W") == "30.0"
    assert rec["power_max_w"] == 30.0
    assert apply_field(rec, "power_input_v_min", "19 V") == "19.0"
    assert (rec["power_input_v_min"], rec["power_input_v_max"]) == (19.0, 19.0)
