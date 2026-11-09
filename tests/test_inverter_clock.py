"""Inverter clock (`time` admin command, dongle fw 4.5.1+): monitor exchange + entities."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

ic = pytest.importorskip("custom_components.monitormysolar.inverter_clock")

STATUS = {
    "keepInverterTime": False,
    "timezone": "Europe/London",
    "timezoneKnown": True,
    "ntp": "synced",
    "dongleTime": "2026-11-09 10:00:05",
    "support": "write",
    "result": "never",
    "inverterTime": "2026-11-09 09:58:30",
    "inverterTimeReadAt": "2026-11-09 09:58:31",
    "inverterTimeAgeS": 94,
    "inverterClockValid": True,
    "driftS": 91,
    "lastCheck": None,
    "lastCorrection": None,
    "corrections": 0,
}
ZONES = ["America/New_York", "Europe/London", "UTC"]


class _Bus:
    """Fake MQTT: records publishes, lets the test answer on /admin/response."""

    def __init__(self):
        self.handlers = {}
        self.published = []
        self.replies = []  # (reply dict) applied in order to each publish

    async def subscribe(self, hass, topic, handler):
        self.handlers[topic] = handler
        return lambda: None

    async def publish(self, hass, topic, payload, **kw):
        cmd = json.loads(payload)
        self.published.append((topic, cmd))
        if self.replies:
            reply = dict(self.replies.pop(0))
            reply.setdefault("id", cmd["id"])
            reply.setdefault("cmd", "time")
            handler = self.handlers.get(f"{topic.split('/')[0]}/admin/response")
            if handler:
                handler(SimpleNamespace(payload=json.dumps(reply)))


def _monitor(monkeypatch, fw="4.5.1.7S3"):
    bus = _Bus()
    monkeypatch.setattr(ic.mqtt, "async_subscribe", bus.subscribe)
    monkeypatch.setattr(ic.mqtt, "async_publish", bus.publish)
    monkeypatch.setattr(ic, "async_track_time_interval", lambda hass, cb, interval: (lambda: None))
    coord = MagicMock()
    coord.current_fw_versions = {"dongle-A": fw}
    hass = SimpleNamespace(loop=None, async_create_task=lambda c: asyncio.get_running_loop().create_task(c))
    m = ic.InverterClockMonitor(hass, "dongle-A", coord)
    return m, bus


def _run(coro):
    async def go(m):
        m.hass.loop = asyncio.get_running_loop()
        return await coro(m)

    return go


def test_firmware_gate():
    assert ic.firmware_supports_time("4.5.1.7S3") is True
    assert ic.firmware_supports_time("4.6.0.1C6") is True
    assert ic.firmware_supports_time("4.5.0.88S3") is False
    assert ic.firmware_supports_time("") is None
    assert ic.firmware_supports_time(None) is None
    assert ic.firmware_supports_time("garbage") is None


def test_start_reads_status_with_zone_list_and_matches_reply_by_id(monkeypatch):
    m, bus = _monitor(monkeypatch)
    bus.replies.append({"status": "ok", "detail": "status", "time": STATUS, "timezones": ZONES})

    async def go(m):
        m.hass.loop = asyncio.get_running_loop()
        await m.async_start()

    asyncio.run(go(m))
    topic, cmd = bus.published[0]
    assert topic == "dongle-A/admin" and cmd["cmd"] == "time" and cmd["args"] == {"timezones": True}
    assert m.supported is True and m.available
    assert m.status["driftS"] == 91 and m.timezones == ZONES


def test_unknown_reply_marks_firmware_unsupported(monkeypatch):
    m, bus = _monitor(monkeypatch, fw="")
    bus.replies.append({"status": "unknown", "detail": "unrecognised command"})

    async def go(m):
        m.hass.loop = asyncio.get_running_loop()
        await m.async_start()

    asyncio.run(go(m))
    assert m.supported is False and not m.available


def test_old_firmware_never_publishes(monkeypatch):
    m, bus = _monitor(monkeypatch, fw="4.5.0.88S3")

    async def go(m):
        m.hass.loop = asyncio.get_running_loop()
        await m.async_refresh()

    asyncio.run(go(m))
    assert bus.published == [] and m.supported is False


def test_apply_refusal_raises_and_schedules_reread(monkeypatch):
    m, bus = _monitor(monkeypatch)
    bus.replies.append({"status": "ok", "detail": "status", "time": STATUS, "timezones": ZONES})
    bus.replies.append({"status": "error", "detail": "keepInverterTime is on"})
    monkeypatch.setattr(ic, "REREAD_DELAY_S", 0.01)
    bus.replies.append({"status": "ok", "detail": "status", "time": {**STATUS, "keepInverterTime": True}})

    async def go(m):
        m.hass.loop = asyncio.get_running_loop()
        await m.async_start()
        with pytest.raises(ic.HomeAssistantError):
            await m.async_apply({"setInverterTime": "now"})
        await asyncio.sleep(0.05)  # the re-read fires

    asyncio.run(go(m))
    assert [c.get("args") for _, c in bus.published] == [{"timezones": True}, {"setInverterTime": "now"}, None]
    assert m.status["keepInverterTime"] is True  # re-read landed


def test_entities_map_status_and_send_the_right_args(monkeypatch):
    m, bus = _monitor(monkeypatch)
    bus.replies.append({"status": "ok", "detail": "status", "time": STATUS, "timezones": ZONES})
    monkeypatch.setattr(ic, "REREAD_DELAY_S", 10)  # never fires inside this test

    def ent(cls):
        e = cls.__new__(cls)
        e._monitor = m
        e._dongle_id = "dongle-A"
        return e

    switch = ent(ic.InverterClockKeepSwitch)
    button = ent(ic.InverterClockSyncButton)
    select = ent(ic.InverterClockTimezoneSelect)
    sensor = ent(ic.InverterClockDriftSensor)

    async def go(m):
        m.hass.loop = asyncio.get_running_loop()
        await m.async_start()
        assert switch.is_on is False and switch.available
        assert sensor.native_value == 91
        attrs = sensor.extra_state_attributes
        assert attrs["result_text"] == "not checked yet" and attrs["support"] == "write"
        assert select.current_option == "Europe/London" and select.options == ZONES

        # keep off → the sync button writes the clock once
        bus.replies.append({"status": "ok", "detail": "inverter clock set", "time": STATUS})
        await button.async_press()
        assert bus.published[-1][1]["args"] == {"setInverterTime": "now"}

        # keep on → the sync button only queues a check
        bus.replies.append({"status": "ok", "detail": "keepInverterTime on, check queued", "time": STATUS})
        await switch.async_turn_on()
        assert bus.published[-1][1]["args"] == {"keepInverterTime": True}
        m.status = {**STATUS, "keepInverterTime": True}
        bus.replies.append({"status": "ok", "detail": "check queued", "time": m.status})
        await button.async_press()
        assert bus.published[-1][1]["args"] == {"check": True}

        bus.replies.append({"status": "ok", "detail": "timezone UTC", "time": STATUS})
        await select.async_select_option("UTC")
        assert bus.published[-1][1]["args"] == {"timezone": "UTC"}

        # not NTP synced → the button refuses locally, nothing published
        m.status = {**STATUS, "ntp": "retrying"}
        before = len(bus.published)
        with pytest.raises(ic.HomeAssistantError):
            await button.async_press()
        assert len(bus.published) == before

        # read-only inverters: keep switch and sync button unavailable, drift still shown
        m.status = {**STATUS, "support": "read"}
        assert not switch.available and not button.available and sensor.native_value == 91
        await m.async_stop()

    asyncio.run(go(m))


def test_build_entities_one_per_dongle_per_platform():
    entry = SimpleNamespace(entry_id="e1", runtime_data=MagicMock())
    entry.runtime_data._dongle_ids = ["dongle-A", "dongle-B"]
    entry.runtime_data.build_entity_id = lambda p, d, s: f"{p}.{d}_{s}"
    entry.runtime_data.get_formatted_dongle_id = lambda d: d
    hass = SimpleNamespace(data={})
    for platform, cls in (
        ("switch", ic.InverterClockKeepSwitch),
        ("button", ic.InverterClockSyncButton),
        ("select", ic.InverterClockTimezoneSelect),
        ("sensor", ic.InverterClockDriftSensor),
    ):
        made = ic.build_entities(hass, entry, platform)
        assert len(made) == 2 and all(isinstance(e, cls) for e in made)
        assert {e.unique_id for e in made} == {f"e1_dongle-A_{made[0]._unique_id.split('_', 2)[2]}", f"e1_dongle-B_{made[0]._unique_id.split('_', 2)[2]}"}
    assert ic.build_entities(hass, entry, "number") == []
