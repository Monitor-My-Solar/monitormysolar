"""Restart with every firmware code already saved (issue #116).

request_firmware_codes() skips the MQTT handshake on this path and called
_create_entities_for_all_dongles(), which did not exist: the AttributeError
aborted async_setup before the startup gate timer was armed, so data was dropped
until the failsafe forced the gate open minutes later.
"""
import asyncio
from unittest.mock import MagicMock, patch


def _run(coro):
    return asyncio.run(coro)


def test_saved_codes_create_entities_and_clear_pending(coordinator):
    coordinator._firmware_codes = {"dongle-test": "AAAA"}
    coordinator._pending_dongles = ["dongle-test"]
    created = []

    async def fake_create(dongle_id):
        created.append(dongle_id)

    coordinator._create_entities_for_dongle = fake_create
    _run(coordinator.request_firmware_codes())

    assert created == ["dongle-test"]
    assert coordinator._pending_dongles == []


def test_dongle_without_saved_code_stays_pending(coordinator):
    coordinator._dongle_ids = ["dongle-test", "dongle-new"]
    coordinator._firmware_codes = {"dongle-test": "AAAA"}
    coordinator._pending_dongles = ["dongle-test", "dongle-new"]
    created = []

    async def fake_create(dongle_id):
        created.append(dongle_id)

    coordinator._create_entities_for_dongle = fake_create
    _run(coordinator._create_entities_for_all_dongles())

    assert created == ["dongle-test"]
    assert coordinator._pending_dongles == ["dongle-new"]


def test_async_setup_arms_startup_gate_on_restart(coordinator):
    coordinator.entry.data = {"inverter_brand": "Lux"}  # ENTITIES is keyed "Lux"
    coordinator._firmware_codes = {"dongle-test": "AAAA"}
    coordinator._pending_dongles = ["dongle-test"]

    async def fake_create(dongle_id):
        return None

    coordinator._create_entities_for_dongle = fake_create
    coordinator._schedule_startup_gate = MagicMock()
    coordinator.entry.async_on_unload = MagicMock()
    coordinator.entry.add_update_listener = MagicMock()
    with patch("custom_components.monitormysolar.coordinator.MQTTHandler", MagicMock()):
        assert _run(coordinator.async_setup()) is True

    coordinator._schedule_startup_gate.assert_called_once()
    assert coordinator._pending_dongles == []


def test_save_firmware_code_does_not_mutate_entry_data(coordinator):
    saved = {"dongle-test": "OLD1"}
    coordinator.entry.data = {"inverter_brand": "lux", "firmware_codes": saved}
    coordinator._firmware_codes = {"dongle-test": "OLD1"}
    update = coordinator.hass.config_entries.async_update_entry = MagicMock()

    _run(coordinator.save_firmware_code("dongle-test", "NEW2"))

    assert saved == {"dongle-test": "OLD1"}  # entry's own dict untouched
    new_data = update.call_args.kwargs["data"]
    assert new_data["firmware_codes"] == {"dongle-test": "NEW2"}
    assert new_data != coordinator.entry.data  # HA sees a change and persists it


def test_save_persists_even_when_memory_already_has_the_code(coordinator):
    """The reply handler sets _firmware_codes first; the save must still write."""
    coordinator.entry.data = {"inverter_brand": "Lux"}
    coordinator._firmware_codes = {"dongle-test": "AAAA"}
    update = coordinator.hass.config_entries.async_update_entry = MagicMock()

    _run(coordinator.save_firmware_code("dongle-test", "AAAA"))

    assert update.call_args.kwargs["data"]["firmware_codes"] == {"dongle-test": "AAAA"}


def test_save_skips_when_already_persisted(coordinator):
    coordinator.entry.data = {"inverter_brand": "Lux", "firmware_codes": {"dongle-test": "AAAA"}}
    coordinator._firmware_codes = {"dongle-test": "AAAA"}
    update = coordinator.hass.config_entries.async_update_entry = MagicMock()

    _run(coordinator.save_firmware_code("dongle-test", "AAAA"))

    update.assert_not_called()
