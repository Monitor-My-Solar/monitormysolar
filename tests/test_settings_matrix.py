"""Per-model settings gating (settings_matrix.py) and the published-key alias.

The matrix is generated from the Monitor My Solar settings catalogue and only ADDS:
for a firmware code it knows, a catalogue setting the model has is offered. A setting
the matrix does not list for that model is still created when the model had it in
4.0.8.3 (settings_removed.PRE_MATRIX_SETTINGS), unless settings_removed.REMOVED_SETTINGS
takes it away with a reason. Names with several definitions keep picking their variant
by group/code tags; names the matrix does not know (dongle features, HA-only helpers)
keep the group rules.
"""
import json
from unittest.mock import MagicMock

import pytest

from custom_components.monitormysolar.const import (
    ENTITIES,
    PAYLOAD_KEY_ALIASES,
    lux_setting_variant_counts,
)
from custom_components.monitormysolar.settings_matrix import (
    MATRIX_SETTING_NAMES,
    SETTINGS_BY_FIRMWARE_CODE,
    settings_for_code,
)

WRITABLE = ("number", "select", "switch", "time", "button")


def _lux_defs():
    for platform in WRITABLE:
        for bank in ENTITIES["Lux"].get(platform, {}).values():
            for entity in bank:
                yield platform, entity


def _set_fw(coordinator, code):
    coordinator.get_firmware_code = lambda dongle_id: code


def _run(coro):
    import asyncio
    return asyncio.run(coro)


def test_settings_for_code_is_case_and_whitespace_insensitive():
    assert settings_for_code(" Ceaa ") == SETTINGS_BY_FIRMWARE_CODE["ceaa"]
    assert settings_for_code("ZZZZ") is None
    assert settings_for_code("") is None
    assert settings_for_code(None) is None


def test_matrix_covers_the_fleet_families():
    """Every family on the fleet has its own row; a missing row silently falls back to
    the group rules (ciaa only appears in gates, not in the schema's code list)."""
    for code in ("aaaa", "aaab", "acaa", "acab", "baaa", "baab", "eaab", "faab", "haaa", "haab",
                 "gaab", "gbaa", "ccaa", "cbaa", "ceaa", "ciaa"):
        assert code in SETTINGS_BY_FIRMWARE_CODE, code
    assert "DeltaSOC" in SETTINGS_BY_FIRMWARE_CODE["ciaa"]
    assert "DeltaSOC" not in SETTINGS_BY_FIRMWARE_CODE["aaaa"]


def test_matrix_never_lists_grid_code_or_identity_settings():
    for names in SETTINGS_BY_FIRMWARE_CODE.values():
        for n in names:
            assert not n.startswith(("Device", "Model", "SOCCurve_Inner") ) or n.startswith("SOCCurve"), n
        assert "SetSystemType" not in names
        assert "RuleID" not in names
        assert "HoldEnable" not in names


def test_known_code_offers_catalogue_setting_regardless_of_old_tag(coordinator):
    """Issue #115: the 12000XP (ceaa) has AC Charge End SOC and AC Charge Battery Current.
    The current-limit entity used to be tagged ciaa-only; with a single definition the
    matrix decides for every model it knows."""
    _set_fw(coordinator, "ceaa")
    defs = {e["unique_id"]: e for _, e in _lux_defs()}
    assert coordinator.entity_allowed_for_dongle("d", defs["ACChgEndSOC"]) is True
    assert coordinator.entity_allowed_for_dongle("d", defs["ACChargeBatCurrent"]) is True
    assert coordinator.entity_allowed_for_dongle("d", defs["SOCLowLimitForESPSDischg"]) is True


def test_known_code_hides_settings_the_model_does_not_have(coordinator):
    """A legacy 1-phase hybrid has no smart-load SOC thresholds and never had them. Its
    charge / discharge current limits are offered: the dongle publishes them as
    ChargeCurr / DischgCurr on every Lux family."""
    _set_fw(coordinator, "AAAA")
    defs = {e["unique_id"]: e for _, e in _lux_defs()}
    assert coordinator.entity_allowed_for_dongle("d", defs["ChargeCurr"]) is True
    assert coordinator.entity_allowed_for_dongle("d", defs["DischgCurr"]) is True
    assert coordinator.entity_allowed_for_dongle("d", defs["SmartLoadOnSOC"]) is False
    assert coordinator.entity_allowed_for_dongle("d", defs["DeltaSOC"]) is False
    assert coordinator.entity_allowed_for_dongle("d", defs["ChargePowerPercentCMD"]) is True


def test_matrix_only_adds_settings_a_model_had_before(coordinator):
    """Nothing a model had in 4.0.8.3 disappears because the matrix leaves it out."""
    from custom_components.monitormysolar.settings_removed import PRE_MATRIX_SETTINGS

    defs = {}
    for _, e in _lux_defs():
        defs.setdefault(e["unique_id"], e)
    _set_fw(coordinator, "ciaa")
    for uid in ("SWSeamlessly", "ACFirstStart", "ubMicroGridEn"):
        assert uid in PRE_MATRIX_SETTINGS["ciaa"], uid
        assert uid not in SETTINGS_BY_FIRMWARE_CODE["ciaa"], uid
        assert coordinator.entity_allowed_for_dongle("d", defs[uid]) is True, uid
    # A name that joined the matrix later but not for this model still stays.
    _set_fw(coordinator, "acab")
    assert "ubRSDDisable" not in SETTINGS_BY_FIRMWARE_CODE["acab"]
    assert coordinator.entity_allowed_for_dongle("d", defs["ubRSDDisable"]) is True
    _set_fw(coordinator, "AAAB")
    assert "TakeLoadTogether" in PRE_MATRIX_SETTINGS["aaab"]
    assert coordinator.entity_allowed_for_dongle("d", defs["TakeLoadTogether"]) is True


def test_removed_settings_table_takes_a_setting_away(coordinator, monkeypatch):
    from custom_components.monitormysolar import settings_removed

    _set_fw(coordinator, "ciaa")
    defs = {e["unique_id"]: e for _, e in _lux_defs()}
    assert coordinator.entity_allowed_for_dongle("d", defs["SWSeamlessly"]) is True
    monkeypatch.setitem(settings_removed.REMOVED_SETTINGS, "ciaa", {"SWSeamlessly": "test"})
    assert coordinator.entity_allowed_for_dongle("d", defs["SWSeamlessly"]) is False


def test_eco_mode_stays_on_off_grid_models_only(coordinator):
    """Battery ECO is off-grid only: hybrids that showed it in 4.0.8.3 lose it."""
    defs = {e["unique_id"]: e for _, e in _lux_defs()}
    for code in ("faab", "eaab", "haaa", "ciaa", "acab"):
        _set_fw(coordinator, code)
        assert coordinator.entity_allowed_for_dongle("d", defs["EcoModeEn"]) is False, code
    for code in ("cbaa", "ccaa", "ceaa"):
        _set_fw(coordinator, code)
        assert coordinator.entity_allowed_for_dongle("d", defs["EcoModeEn"]) is True, code


def test_green_mode_is_named_for_what_it_does_on_the_model(coordinator):
    """Same switch: Green Mode on the off-grid models, Go To Off-Grid on the hybrids
    (GEN3 included). Unknown firmware keeps the plain name."""
    defs = {e["unique_id"]: e for _, e in _lux_defs()}
    green = defs["GreenModeEn"]
    for code, name in (("cbaa", "Green Mode"), ("ceaa", "Green Mode"), ("faab", "Go To Off-Grid"),
                       ("ciaa", "Go To Off-Grid"), ("HAAA", "Go To Off-Grid"), ("", "Green Mode")):
        _set_fw(coordinator, code)
        assert coordinator.entity_name_for_dongle("d", green) == name, code
    _set_fw(coordinator, "faab")
    assert coordinator.entity_allowed_for_dongle("d", green) is True
    _set_fw(coordinator, "AAAA")
    assert coordinator.entity_allowed_for_dongle("d", green) is False


def test_smart_load_and_grid_switches_follow_the_matrix(coordinator):
    defs = {e["unique_id"]: e for _, e in _lux_defs()}
    _set_fw(coordinator, "faab")
    for uid in ("ubSmartLoadEn", "OnGridAlwaysOn", "StartPVpower", "PVSellFirst", "ACCTDirection", "ubPVArcEn"):
        assert coordinator.entity_allowed_for_dongle("d", defs[uid]) is True, uid
    _set_fw(coordinator, "aaaa")
    for uid in ("OnGridAlwaysOn", "PVSellFirst", "ubPVArcEn"):
        assert coordinator.entity_allowed_for_dongle("d", defs[uid]) is False, uid
    assert coordinator.entity_allowed_for_dongle("d", defs["ACCTDirection"]) is True


def test_variant_names_still_pick_their_model_variant(coordinator):
    _set_fw(coordinator, "ceaa")
    variants = [e for _, e in _lux_defs() if e["unique_id"] == "ACChargeType"]
    assert len(variants) == 3
    picked = [v for v in variants if coordinator.entity_allowed_for_dongle("d", v)]
    assert len(picked) == 1
    assert picked[0]["allowed_groups"] == ["offgrid"]

    _set_fw(coordinator, "FAAB")
    pv = [e for _, e in _lux_defs() if e["unique_id"] == "PVInputModel"]
    picked = [v for v in pv if coordinator.entity_allowed_for_dongle("d", v)]
    assert len(picked) == 1
    assert "PV3 connected" in picked[0]["options"]


def test_unknown_code_keeps_group_rules(coordinator):
    _set_fw(coordinator, "ZZZZ")  # -> legacy group
    assert coordinator.entity_allowed_for_dongle("d", {"unique_id": "x"}) is True
    assert coordinator.entity_allowed_for_dongle("d", {"unique_id": "ChargeCurr"}) is True
    assert coordinator.entity_allowed_for_dongle(
        "d", {"unique_id": "SmartLoadOnSOC", "allowed_groups": ["GEN", "offgrid"]}) is False


def test_names_outside_the_matrix_keep_group_rules(coordinator):
    """Hold is a dongle feature gated elsewhere; HA-only helpers are untouched."""
    _set_fw(coordinator, "ceaa")
    assert "HoldEnable" not in MATRIX_SETTING_NAMES
    assert coordinator.entity_allowed_for_dongle("d", {"unique_id": "HoldEnable"}) is True
    assert "NotACatalogueSetting" not in MATRIX_SETTING_NAMES
    assert coordinator.entity_allowed_for_dongle(
        "d", {"unique_id": "NotACatalogueSetting", "allowed_groups": ["GEN"]}) is False


def test_every_matrix_name_has_a_definition_for_every_model_that_offers_it(coordinator):
    """No silent gaps: each (code, setting) the catalogue offers resolves to exactly one
    entity definition."""
    defs_by_uid = {}
    for _, e in _lux_defs():
        defs_by_uid.setdefault(e["unique_id"], []).append(e)
    missing = [n for n in MATRIX_SETTING_NAMES if n not in defs_by_uid]
    assert missing == [], f"matrix names without an entity definition: {sorted(missing)}"
    gaps, doubles = [], []
    for code, names in SETTINGS_BY_FIRMWARE_CODE.items():
        _set_fw(coordinator, code)
        for n in names:
            hits = [e for e in defs_by_uid[n] if coordinator.entity_allowed_for_dongle("d", e)]
            if not hits:
                gaps.append((code, n))
            elif len(hits) > 1:
                doubles.append((code, n))
    assert gaps == [], f"offered but no variant matches: {gaps}"
    assert doubles == [], f"several variants match: {doubles}"


def test_variant_counts_see_the_multi_definition_names():
    counts = lux_setting_variant_counts()
    assert counts["ACChargeType"] == 3
    assert counts["PVInputModel"] == 4
    assert counts["EPSVoltageSet"] == 4
    assert counts["ACChgEndSOC"] == 1


def test_published_eps_key_lands_on_the_esps_entity(coordinator, monkeypatch):
    """Issues #112 / #115: the dongle publishes SOCLowLimitForEPSDischg; the entity has
    always been keyed SOCLowLimitForESPSDischg and never got a value."""
    assert PAYLOAD_KEY_ALIASES["soclowlimitforepsdischg"] == "soclowlimitforespsdischg"
    monkeypatch.setattr(coordinator, "determine_entity_type", MagicMock(return_value="number"))
    _run(coordinator.process_message(
        "dongle-test", "dongle-test/hold", json.dumps({"SOCLowLimitForEPSDischg": 20})))
    assert coordinator.entities["number.dongle_test_soclowlimitforespsdischg"] == 20


def test_setting_event_with_eps_key_lands_on_the_esps_entity(coordinator, monkeypatch):
    coordinator._self_write_ledger = {}
    coordinator._self_write_dedup_window = 10.0
    monkeypatch.setattr(coordinator, "determine_entity_type", MagicMock(return_value="number"))
    _run(coordinator.process_message(
        "dongle-test", "dongle-test/setting/updated",
        json.dumps({"setting": "SOCLowLimitForEPSDischg", "value": "15", "from": "Lux"})))
    assert coordinator.entities["number.dongle_test_soclowlimitforespsdischg"] == 15


def test_select_accepts_integral_float_values():
    from custom_components.monitormysolar.select import value_to_option
    assert value_to_option(["50 Hz", "60 Hz"], [50, 60], 60.0) == "60 Hz"
    assert value_to_option(["50 Hz", "60 Hz"], [50, 60], 60.5) is None


@pytest.mark.parametrize("platform,cls_name,extra", [
    ("number", "InverterNumber", ("holdbank1", "dongle-X")),
    ("switch", "InverterSwitch", ("holdbank1", "dongle-X")),
    ("select", "InverterSelect", ("dongle-X",)),
    ("time", "InverterTime", ("dongle-X",)),
])
def test_setting_platforms_honour_disabled_by_default(platform, cls_name, extra):
    import importlib
    mod = importlib.import_module(f"custom_components.monitormysolar.{platform}")
    cls = getattr(mod, cls_name)
    entry = MagicMock()
    entry.entry_id = "e1"
    entry.data = {"inverter_brand": "lux"}
    entry.runtime_data = MagicMock()
    entry.runtime_data._dongle_ids = ["dongle-X"]
    entry.runtime_data.build_entity_id = lambda t, d, u: f"{t}.dongle_x_{u.lower()}"
    entry.runtime_data.get_formatted_dongle_id = lambda d: "dongle_x"
    info = {"name": "T", "unique_id": "BatLowSOC", "min": 0, "max": 90, "options": ["a", "b"],
            "entity_registry_enabled_default": False}
    ent = cls(info, MagicMock(), entry, *extra)
    assert ent._attr_entity_registry_enabled_default is False
    info.pop("entity_registry_enabled_default")
    assert cls(info, MagicMock(), entry, *extra)._attr_entity_registry_enabled_default is True


# ---- FlexBOSS per-period settings (inverter firmware gate) -------------------------------

PERIOD_UIDS = [
    f"{base}{i}" for i in (1, 2) for base in (
        "ACChargePowerCMD", "ACChargeSOCLimit", "ACChgStartSOC", "ACChgStartVolt", "ACChgEndVolt",
        "ForcedChgPowerCMD", "ForcedChgSOCLimit", "ChgFirstEndVolt",
        "ForcedDischgPowerCMD", "ForcedDischgSOCLimit", "ForceDichgEndVolt",
    )
]


def _set_inverter_versions(coordinator, dongle_id, com=None, cntl=None):
    for key, value in (("ComVer", com), ("CntlVer", cntl)):
        eid = coordinator.build_entity_id("sensor", dongle_id, key)
        if value is None:
            coordinator.entities.pop(eid, None)
        else:
            coordinator.entities[eid] = value


def test_period_settings_are_in_the_matrix_for_the_12k_only():
    for uid in PERIOD_UIDS:
        assert uid in SETTINGS_BY_FIRMWARE_CODE["faab"], uid
        for code in ("faaa", "eaab", "haaa", "ciaa", "gbaa", "aaaa"):
            assert uid not in SETTINGS_BY_FIRMWARE_CODE[code], (code, uid)


def test_period_settings_follow_the_inverter_firmware_gate(coordinator):
    """Created for a FAAB unit unless its versions are known to be too old; the number
    entity is unavailable until the versions are known and new enough."""
    defs = {e["unique_id"]: e for _, e in _lux_defs()}
    _set_fw(coordinator, "FAAB")
    gate = defs["ACChgStartSOC1"]["min_inverter_fw"]
    assert gate == {"ComVer": 42, "CntlVer": 43}

    _set_inverter_versions(coordinator, "d")  # not reported yet
    assert coordinator.inverter_fw_at_least("d", gate) is None
    assert coordinator.entity_allowed_for_dongle("d", defs["ACChgStartSOC1"]) is True

    _set_inverter_versions(coordinator, "d", com=42, cntl=43)
    assert coordinator.inverter_fw_at_least("d", gate) is True
    for uid in PERIOD_UIDS:
        assert coordinator.entity_allowed_for_dongle("d", defs[uid]) is True, uid

    _set_inverter_versions(coordinator, "d", com="42", cntl="42")  # strings as the dongle sends them
    assert coordinator.inverter_fw_at_least("d", gate) is False
    for uid in PERIOD_UIDS:
        assert coordinator.entity_allowed_for_dongle("d", defs[uid]) is False, uid

    _set_inverter_versions(coordinator, "d", com=50, cntl=43)
    _set_fw(coordinator, "EAAB")  # right firmware, wrong model
    assert coordinator.entity_allowed_for_dongle("d", defs["ACChgStartSOC1"]) is False
    # period-1 settings never look at the versions
    _set_inverter_versions(coordinator, "d", com=1, cntl=1)
    _set_fw(coordinator, "FAAB")
    assert coordinator.entity_allowed_for_dongle("d", defs["ACChgStartSOC"]) is True


def test_period_number_is_unavailable_until_the_inverter_firmware_is_known(coordinator):
    from custom_components.monitormysolar.number import InverterNumber

    defs = {e["unique_id"]: e for _, e in _lux_defs()}
    coordinator.last_update_success = True
    entry = MagicMock()
    entry.data = {"inverter_brand": "Lux"}
    coordinator.get_entity_prefix = lambda dongle_id: "test"
    number = InverterNumber.__new__(InverterNumber)
    number.coordinator = coordinator
    number.entity_info = defs["ACChgStartSOC1"]
    number._dongle_id = "d"
    _set_inverter_versions(coordinator, "d")
    assert number.available is False
    _set_inverter_versions(coordinator, "d", com=42, cntl=42)
    assert number.available is False
    _set_inverter_versions(coordinator, "d", com=42, cntl=43)
    assert number.available is True
    plain = InverterNumber.__new__(InverterNumber)
    plain.coordinator = coordinator
    plain.entity_info = defs["ACChgStartSOC"]
    plain._dongle_id = "d"
    _set_inverter_versions(coordinator, "d")
    assert plain.available is True


def test_gbaa_has_no_eps_voltage(coordinator):
    defs = [e for _, e in _lux_defs() if e["unique_id"] == "EPSVoltageSet"]
    _set_fw(coordinator, "GBaA")
    assert "EPSVoltageSet" not in SETTINGS_BY_FIRMWARE_CODE["gbaa"]
    assert not any(coordinator.entity_allowed_for_dongle("d", d) for d in defs)
    _set_fw(coordinator, "GAAB")
    assert sum(coordinator.entity_allowed_for_dongle("d", d) for d in defs) == 1
