"""Three-phase (G***) Lux units: per-phase + total power sensors and consumption gating.

Firmware background: on three-phase hybrids the base Pinv/Prec/Ptouser/Ptogrid
keys are the R phase only (regs 16/17/27/26); S/T are regs 180-187 and firmware
4.4.0+ emits R+S+T totals as *_3ph on those units only. Hourly/DailyConsumption
are emitted for every Lux unit (integrated from the three-phase-aware Pload).
"""
import pytest

from custom_components.monitormysolar.const import ENTITIES


def _lux_sensors():
    out = []
    for lst in ENTITIES["Lux"]["sensor"].values():
        out.extend(lst)
    return out


def _by_uid(uid):
    hits = [d for d in _lux_sensors() if d["unique_id"] == uid]
    assert len(hits) == 1, f"{uid}: expected exactly one definition, got {len(hits)}"
    return hits[0]


THREEPHASE_POWER_KEYS = [
    "Pinv_S", "Pinv_T", "Prec_S", "Prec_T",
    "Ptogrid_S", "Ptogrid_T", "Ptouser_S", "Ptouser_T",
    "Pinv_3ph", "Prec_3ph", "Ptouser_3ph", "Ptogrid_3ph",
]


@pytest.mark.parametrize("uid", THREEPHASE_POWER_KEYS)
def test_threephase_power_sensor_defined_and_gated(uid):
    d = _by_uid(uid)
    assert d["allowed_groups"] == ["threephase"]
    assert d["source"] == "inputbank1"
    assert d["unit_of_measurement"] == "W"


@pytest.mark.parametrize("uid", ["HourlyConsumption", "DailyConsumption"])
def test_consumption_sensors_include_threephase(uid):
    """3-phase units were silently excluded -> no hourly/daily consumption at all."""
    d = _by_uid(uid)
    assert "threephase" in d["allowed_groups"]
    assert "ac_coupled" in d["allowed_groups"]


def _set_fw(coordinator, code):
    coordinator.get_firmware_code = lambda dongle_id: code


def test_threephase_sensors_created_only_for_g_units(coordinator):
    d = _by_uid("Ptouser_3ph")
    _set_fw(coordinator, "GAAB")
    assert coordinator.entity_allowed_for_dongle("d", d) is True
    for code in ("AAAB", "FAAB", "BAAB", "CEAA", "IAAB"):
        _set_fw(coordinator, code)
        assert coordinator.entity_allowed_for_dongle("d", d) is False, code


def test_consumption_created_for_threephase(coordinator):
    d = _by_uid("DailyConsumption")
    _set_fw(coordinator, "GAAB")
    assert coordinator.entity_allowed_for_dongle("d", d) is True
