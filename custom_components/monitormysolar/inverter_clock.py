"""Inverter clock — the dongle `time` admin command (dongle firmware 4.5.1+).

The dongle reads the inverter's clock every five minutes. With "Keep inverter
time" on it rewrites a clock more than 30 s out from its own NTP time in the
chosen time zone (plain wall-clock compare, so a DST change is corrected on
the next check). With it off, the sync button writes the clock once.

One monitor per dongle owns the request/response exchange on
`<dongle_id>/admin` + `<dongle_id>/admin/response` (replies are matched on
`id`), polls status every five minutes and fans out to the entities:

    switch  Keep inverter time
    button  Sync inverter clock
    select  Inverter time zone (options come from the dongle, never hard-coded)
    sensor  Inverter clock drift (seconds; attributes carry the whole status)

Every `time` reply carries the PREVIOUS clock read, so after a write the
monitor re-reads status ~5 s later. Firmware without the command answers
`status: "unknown"`; the entities then stay unavailable.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import timedelta
from typing import Any, Callable

from homeassistant.components import mqtt
from homeassistant.components.button import ButtonEntity
from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval

from .const import DOMAIN, LOGGER
from .coordinator import MonitorMySolarEntry
from .entity import MonitorMySolarEntity

# First dongle firmware that answers the `time` command.
TIME_MIN_FW = (4, 5, 1)
# The dongle re-reads the clock on its next poller loop after a queued check.
REREAD_DELAY_S = 5.0
# A manual clock write is synchronous on the dongle (up to five retries).
REPLY_TIMEOUT_S = 30.0
POLL_INTERVAL = timedelta(minutes=5)
_MONITORS_KEY = f"{DOMAIN}_inverter_clock_monitors"

RESULT_LABEL = {
    "never": "not checked yet",
    "in_sync": "in sync",
    "corrected": "corrected",
    "write_failed": "write failed",
    "not_read": "clock not read",
    "timezone_unknown": "time zone unknown",
    "backoff": "retrying hourly",
}


def firmware_supports_time(version: str | None) -> bool | None:
    """True/False from a parsable version, None when the version is not known yet."""
    if not version:
        return None
    nums: list[int] = []
    for part in str(version).strip().split(".")[:3]:
        digits = ""
        for ch in part:
            if ch.isdigit():
                digits += ch
            else:
                break
        if not digits:
            return None
        nums.append(int(digits))
    if len(nums) < 3:
        return None
    return tuple(nums) >= TIME_MIN_FW


class InverterClockMonitor:
    """Per-dongle owner of the `time` command exchange and the last known status."""

    def __init__(self, hass: HomeAssistant, dongle_id: str, coordinator) -> None:
        self.hass = hass
        self.dongle_id = dongle_id
        self.coordinator = coordinator
        self.status: dict[str, Any] | None = None
        self.timezones: list[str] = []
        # None = not asked yet, True = the dongle answered, False = `unknown` (no command).
        self.supported: bool | None = None
        self.last_error: str | None = None
        self._listeners: set[Callable[[], None]] = set()
        self._pending: dict[str, asyncio.Future] = {}
        self._unsub_response = None
        self._unsub_poll = None
        self._reread_handle: asyncio.TimerHandle | None = None
        self._lock = asyncio.Lock()

    # ----- lifecycle -------------------------------------------------------

    async def async_start(self) -> None:
        if self._unsub_response is not None:
            return
        self._unsub_response = await mqtt.async_subscribe(
            self.hass, f"{self.dongle_id}/admin/response", self._on_response
        )
        self._unsub_poll = async_track_time_interval(self.hass, self._poll, POLL_INTERVAL)
        await self.async_refresh(with_timezones=True)

    async def async_stop(self) -> None:
        if self._unsub_response:
            self._unsub_response()
            self._unsub_response = None
        if self._unsub_poll:
            self._unsub_poll()
            self._unsub_poll = None
        if self._reread_handle:
            self._reread_handle.cancel()
            self._reread_handle = None

    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.add(listener)

        def _remove() -> None:
            self._listeners.discard(listener)

        return _remove

    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    # ----- firmware gate ---------------------------------------------------

    def firmware_ok(self) -> bool | None:
        version = self.coordinator.current_fw_versions.get(self.dongle_id)
        return firmware_supports_time(version)

    @property
    def available(self) -> bool:
        return self.supported is True and self.status is not None

    # ----- MQTT exchange -----------------------------------------------------

    @callback
    def _on_response(self, msg) -> None:
        try:
            data = json.loads(msg.payload)
        except (ValueError, TypeError):
            return
        if not isinstance(data, dict) or data.get("cmd") != "time":
            return
        fut = self._pending.pop(str(data.get("id", "")), None)
        if fut is not None and not fut.done():
            fut.set_result(data)

    async def async_request(self, args: dict[str, Any] | None = None, timeout: float = REPLY_TIMEOUT_S) -> dict[str, Any]:
        """Send one `time` command and return the dongle's reply (raises on timeout)."""
        request_id = uuid.uuid4().hex[:12]
        command: dict[str, Any] = {"cmd": "time", "id": request_id}
        if args:
            command["args"] = args
        fut: asyncio.Future = self.hass.loop.create_future()
        self._pending[request_id] = fut
        try:
            await mqtt.async_publish(self.hass, f"{self.dongle_id}/admin", json.dumps(command), qos=1)
            return await asyncio.wait_for(fut, timeout=timeout)
        finally:
            self._pending.pop(request_id, None)

    def _apply_reply(self, reply: dict[str, Any]) -> bool:
        status = reply.get("status")
        if status == "unknown":
            self.supported = False
            self.last_error = "firmware does not carry the time command"
            self._notify()
            return False
        if status != "ok":
            self.last_error = reply.get("detail") or str(status)
            self._notify()
            return False
        self.supported = True
        self.last_error = None
        time_obj = reply.get("time")
        if isinstance(time_obj, dict):
            self.status = time_obj
        zones = reply.get("timezones")
        if isinstance(zones, list) and zones:
            self.timezones = [str(z) for z in zones]
        self._notify()
        return True

    async def async_refresh(self, with_timezones: bool = False) -> None:
        """Read status (and the zone list once). Never raises."""
        if self.firmware_ok() is False:
            self.supported = False
            self._notify()
            return
        async with self._lock:
            try:
                args = {"timezones": True} if (with_timezones or not self.timezones) else None
                reply = await self.async_request(args, timeout=15.0)
            except asyncio.TimeoutError:
                self.last_error = "no reply from the dongle"
                self._notify()
                return
            except Exception as err:  # noqa: BLE001 — a poll must never take the integration down
                LOGGER.debug("inverter clock %s: refresh failed: %s", self.dongle_id, err)
                self.last_error = str(err)
                self._notify()
                return
            self._apply_reply(reply)

    async def _poll(self, _now) -> None:
        if self.supported is False:
            # Firmware may have been updated since: try again only when the version says so.
            if self.firmware_ok():
                self.supported = None
            else:
                return
        await self.async_refresh()

    def _schedule_reread(self) -> None:
        if self._reread_handle:
            self._reread_handle.cancel()

        def _fire() -> None:
            self._reread_handle = None
            self.hass.async_create_task(self.async_refresh())

        self._reread_handle = self.hass.loop.call_later(REREAD_DELAY_S, _fire)

    async def async_apply(self, args: dict[str, Any]) -> dict[str, Any]:
        """Write (timezone / keep / set / check). Raises HomeAssistantError on refusal."""
        try:
            reply = await self.async_request(args)
        except asyncio.TimeoutError as err:
            raise HomeAssistantError(f"{self.dongle_id}: no reply from the dongle") from err
        ok = self._apply_reply(reply)
        # The reply carries the previous read; an apply-time error may have saved an
        # earlier arg — either way, read back what is in effect.
        self._schedule_reread()
        if not ok:
            raise HomeAssistantError(f"{self.dongle_id}: dongle refused — {self.last_error}")
        return reply


def get_monitor(hass: HomeAssistant, entry: MonitorMySolarEntry, dongle_id: str) -> InverterClockMonitor:
    monitors: dict[str, InverterClockMonitor] = hass.data.setdefault(_MONITORS_KEY, {})
    key = f"{entry.entry_id}:{dongle_id}"
    if key not in monitors:
        monitors[key] = InverterClockMonitor(hass, dongle_id, entry.runtime_data)
    return monitors[key]


async def async_ensure_started(hass: HomeAssistant, entry: MonitorMySolarEntry, dongle_id: str) -> InverterClockMonitor:
    monitor = get_monitor(hass, entry, dongle_id)
    if monitor.supported is None and monitor.firmware_ok() is not False:
        await monitor.async_start()
    elif monitor.firmware_ok() is False:
        monitor.supported = False
    return monitor


# ----- entities ---------------------------------------------------------------


class _InverterClockBase(MonitorMySolarEntity):
    """Shared wiring: one dongle, one monitor, re-render on monitor updates."""

    _attr_has_entity_name = True

    def __init__(self, hass: HomeAssistant, entry: MonitorMySolarEntry, dongle_id: str, platform: str, suffix: str, name: str) -> None:
        self.hass = hass
        self.coordinator = entry.runtime_data
        self._dongle_id = dongle_id
        self._monitor = get_monitor(hass, entry, dongle_id)
        self._unique_id = f"{entry.entry_id}_{dongle_id}_{suffix}"
        self._attr_name = name
        self.entity_id = self.coordinator.build_entity_id(platform, dongle_id, suffix)
        self._unsub_monitor = None
        super().__init__(self.coordinator)
        # Multi-dongle installs prefix every entity name with the dongle; keep that.
        self._attr_has_entity_name = True

    @property
    def unique_id(self) -> str:
        return self._unique_id

    @property
    def device_info(self):
        return self.get_device_info(self._dongle_id, "MonitorMySolar", "Inverter")

    @property
    def available(self) -> bool:
        return self._monitor.available

    @property
    def status(self) -> dict[str, Any]:
        return self._monitor.status or {}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._unsub_monitor = self._monitor.add_listener(self.async_write_ha_state)
        await async_ensure_started(self.hass, self.coordinator.entry, self._dongle_id)

    async def async_will_remove_from_hass(self) -> None:
        if self._unsub_monitor:
            self._unsub_monitor()
            self._unsub_monitor = None
        await super().async_will_remove_from_hass()

    def _handle_coordinator_update(self) -> None:
        # Our state comes from the monitor, not the coordinator's data dict.
        return


class InverterClockKeepSwitch(_InverterClockBase, SwitchEntity):
    """Keep inverter time: correct the inverter clock from the dongle's NTP time."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:clock-check-outline"

    def __init__(self, hass, entry, dongle_id) -> None:
        super().__init__(hass, entry, dongle_id, "switch", "keep_inverter_time", "Keep inverter time")

    @property
    def is_on(self) -> bool | None:
        value = self.status.get("keepInverterTime")
        return bool(value) if value is not None else None

    @property
    def available(self) -> bool:
        return super().available and self.status.get("support") == "write"

    async def async_turn_on(self, **kwargs) -> None:
        await self._monitor.async_apply({"keepInverterTime": True})

    async def async_turn_off(self, **kwargs) -> None:
        await self._monitor.async_apply({"keepInverterTime": False})


class InverterClockSyncButton(_InverterClockBase, ButtonEntity):
    """Sync inverter clock: a check when keep is on, a one-off write when it is off."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:clock-fast"

    def __init__(self, hass, entry, dongle_id) -> None:
        super().__init__(hass, entry, dongle_id, "button", "sync_inverter_clock", "Sync inverter clock")

    @property
    def available(self) -> bool:
        return super().available and self.status.get("support") == "write"

    async def async_press(self) -> None:
        if self.status.get("ntp") != "synced":
            raise HomeAssistantError(f"{self._dongle_id}: dongle time is not NTP synced yet")
        if self.status.get("keepInverterTime"):
            await self._monitor.async_apply({"check": True})
        else:
            await self._monitor.async_apply({"setInverterTime": "now"})


class InverterClockTimezoneSelect(_InverterClockBase, SelectEntity):
    """Inverter time zone: the zone the dongle keeps the inverter clock in."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:map-clock-outline"

    def __init__(self, hass, entry, dongle_id) -> None:
        super().__init__(hass, entry, dongle_id, "select", "inverter_time_zone", "Inverter time zone")

    @property
    def options(self) -> list[str]:
        zones = list(self._monitor.timezones)
        current = self.status.get("timezone")
        if current and current not in zones:
            zones.append(str(current))
        return zones

    @property
    def current_option(self) -> str | None:
        current = self.status.get("timezone")
        return str(current) if current else None

    async def async_select_option(self, option: str) -> None:
        await self._monitor.async_apply({"timezone": option})


class InverterClockDriftSensor(_InverterClockBase, SensorEntity):
    """Inverter clock drift in seconds (positive = inverter behind the dongle)."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:clock-alert-outline"
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, hass, entry, dongle_id) -> None:
        super().__init__(hass, entry, dongle_id, "sensor", "inverter_clock_drift", "Inverter clock drift")

    @property
    def native_value(self) -> int | None:
        drift = self.status.get("driftS")
        return int(drift) if isinstance(drift, (int, float)) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        s = self.status
        return {
            "inverter_time": s.get("inverterTime"),
            "inverter_time_read_at": s.get("inverterTimeReadAt"),
            "inverter_clock_valid": s.get("inverterClockValid"),
            "dongle_time": s.get("dongleTime"),
            "time_zone": s.get("timezone"),
            "time_zone_known": s.get("timezoneKnown"),
            "ntp": s.get("ntp"),
            "support": s.get("support"),
            "keep_inverter_time": s.get("keepInverterTime"),
            "result": s.get("result"),
            "result_text": RESULT_LABEL.get(str(s.get("result")), s.get("result")),
            "last_check": s.get("lastCheck"),
            "last_correction": s.get("lastCorrection"),
            "corrections": s.get("corrections"),
            "last_error": self._monitor.last_error,
        }


def build_entities(hass: HomeAssistant, entry: MonitorMySolarEntry, platform: str) -> list:
    """Entities of one platform for every dongle. Created regardless of firmware: the
    firmware version is often not known at setup, so they start unavailable and come
    alive once the dongle answers the first status read (never on `unknown`)."""
    cls = {
        "switch": InverterClockKeepSwitch,
        "button": InverterClockSyncButton,
        "select": InverterClockTimezoneSelect,
        "sensor": InverterClockDriftSensor,
    }.get(platform)
    if cls is None:
        return []
    coordinator = entry.runtime_data
    return [cls(hass, entry, dongle_id) for dongle_id in coordinator._dongle_ids]
