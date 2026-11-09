from datetime import datetime, timedelta
import json
import asyncio
from typing import cast, List
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    CONF_MODE,
    PERCENTAGE,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
    STATE_UNKNOWN,
    EntityCategory,
)
from homeassistant.core import (
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, ENTITIES, FIRMWARE_CODES, LOGGER, STATUS_DIAGNOSTIC_SENSORS
from .coordinator import MonitorMySolarEntry
from .entity import MonitorMySolarEntity
from .inverter_clock import build_entities as build_inverter_clock_entities

def _check_source_entities_exist(sensor_info, dongle_ids, coordinator):
    """Check if the source entities for a combined sensor exist."""
    calculation = sensor_info.get("calculation", {})
    source_entity = calculation.get("source_entity")
    source_entities = calculation.get("source_entities", [])
    
    if source_entities:
        # Check multiple source entities (for NET calculations)
        for dongle_id in dongle_ids:
            for source_entity in source_entities:
                entity_id = coordinator.build_entity_id("sensor", dongle_id, source_entity)
                if entity_id not in coordinator.entities:
                    return False
    else:
        # Check single source entity
        for dongle_id in dongle_ids:
            entity_id = coordinator.build_entity_id("sensor", dongle_id, source_entity)
            if entity_id not in coordinator.entities:
                return False
    
    return True

async def async_setup_entry(hass, entry: MonitorMySolarEntry, async_add_entities):
    coordinator = entry.runtime_data
    inverter_brand = coordinator.inverter_brand
    dongle_ids = coordinator._dongle_ids
    
    brand_entities = ENTITIES.get(inverter_brand, {})
    sensors_config = brand_entities.get("sensor", {})

    entities = []

    # Loop through each dongle ID
    for dongle_id in dongle_ids:
        firmware_code = coordinator.get_firmware_code(dongle_id)
        formatted_dongle_id = coordinator.get_formatted_dongle_id(dongle_id)
        
        # Only create entities if we have a firmware code
        if not firmware_code:
            LOGGER.debug(f"Skipping entity creation for {dongle_id} - no firmware code available yet")
            continue
        
        # Loop through the sensors in the configuration for this dongle
        for bank_name, sensors in sensors_config.items():
            # Skip combined sensors for individual dongles
            if bank_name == "combined":
                continue
                
            for sensor in sensors:
                # Group-based firmware gating (replaces exact allowed_firmware_codes).
                if not coordinator.entity_allowed_for_dongle(dongle_id, sensor):
                    continue

                try:
                    sensor_class_key = sensor.get("sensor_class", bank_name)
                    if sensor_class_key == "status":
                        entities.append(
                            StatusSensor(sensor, hass, entry, bank_name, dongle_id),
                        )
                    elif sensor_class_key == "status_field":
                        entities.append(
                            StatusFieldSensor(sensor, hass, entry, bank_name, dongle_id),
                        )
                    elif sensor_class_key == "powerflow":
                        entities.append(
                            PowerFlowSensor(sensor, hass, entry, bank_name, dongle_id)
                        )
                    elif sensor_class_key == "timestamp":
                        entities.append(
                            BankUpdateSensor(sensor, hass, entry, bank_name, dongle_id)
                        )
                    elif sensor_class_key == "warning":
                        entities.append(
                            FaultWarningSensor(sensor, hass, entry, bank_name, dongle_id)
                        )
                    elif sensor_class_key == "fault":
                        entities.append(
                            FaultWarningSensor(sensor, hass, entry, bank_name, dongle_id)
                        )
                    elif sensor_class_key == "calculated":
                        entities.append(
                            CalculatedSensor(sensor, hass, entry, bank_name, dongle_id)
                        )
                    elif sensor_class_key == "temperature":
                        entities.append(
                            TemperatureSensor(sensor, hass, entry, bank_name, dongle_id)
                        )
                    elif sensor_class_key == "quickcharge":
                        entities.append(
                            QuickChargeRemainingSensor(sensor, hass, entry, bank_name, dongle_id)
                        )
                    else:
                        entities.append(
                            InverterSensor(sensor, hass, entry, bank_name, dongle_id)
                        )
                except Exception as e:
                    LOGGER.error(f"Error setting up sensor {sensor} for dongle {dongle_id}: {e}")

        # Diagnostic sensors from the firmware-level /status payload. These are
        # brand- and firmware-agnostic (every dongle publishes /status), so they're
        # created for every dongle outside the per-brand ENTITIES gating above.
        for sensor in STATUS_DIAGNOSTIC_SENSORS:
            try:
                entities.append(
                    StatusFieldSensor(sensor, hass, entry, "status", dongle_id)
                )
            except Exception as e:
                LOGGER.error(f"Error setting up status diagnostic sensor {sensor} for dongle {dongle_id}: {e}")

    # Create combined parallel sensors if we have multiple dongles
    if len(dongle_ids) > 1:
        LOGGER.info(f"Creating combined sensors for {len(dongle_ids)} dongles")
        combined_sensors = coordinator.get_combined_entities_for_setup_type("sensor")
        for sensor in combined_sensors:
            try:
                # Get the appropriate dongle IDs based on the dongle_filter
                dongle_filter = sensor.get("calculation", {}).get("dongle_filter")
                if dongle_filter:
                    filtered_dongle_ids = coordinator.get_dongles_by_filter(dongle_filter)
                    if not filtered_dongle_ids:
                        LOGGER.debug(f"Skipping combined sensor {sensor['name']} - no dongles match filter {dongle_filter}")
                        continue
                else:
                    filtered_dongle_ids = dongle_ids
                
                # Check if source entities exist before creating combined sensor
                if not _check_source_entities_exist(sensor, filtered_dongle_ids, coordinator):
                    LOGGER.debug(f"Skipping combined sensor {sensor['name']} - source entities don't exist yet")
                    continue
                
                entities.append(
                    CombinedParallelSensor(sensor, hass, entry, filtered_dongle_ids)
                )
            except Exception as e:
                LOGGER.error(f"Error setting up combined sensor {sensor}: {e}")
        
        # Add sync status sensor
        LOGGER.info(f"Creating sync status sensor for {len(dongle_ids)} dongles")
        entities.append(SyncStatusSensor(hass, entry, dongle_ids))

    # Inverter clock drift (dongle fw 4.5.1+): starts unavailable until the dongle answers.
    entities.extend(build_inverter_clock_entities(hass, entry, "sensor"))

    async_add_entities(entities)

    # Set up dynamic battery entity creation
    _setup_battery_entity_listener(hass, entry, async_add_entities)

    # Check if battery data already exists (from retained MQTT messages)
    for dongle_id in dongle_ids:
        battery_data = coordinator.get_battery_data(dongle_id)
        if battery_data and battery_data.get("batteries"):
            _create_battery_entities(hass, entry, async_add_entities, dongle_id, battery_data)

    # JK cell health (JK BMS + active balancers): same dynamic pattern, keyed by MAC.
    _setup_cell_health_entity_listener(hass, entry, async_add_entities)
    for dongle_id in dongle_ids:
        devices = coordinator.get_cell_health_data(dongle_id)
        if devices:
            _create_cell_health_entities(hass, entry, async_add_entities, dongle_id, devices)


def _setup_cell_health_entity_listener(hass, entry, async_add_entities):
    coordinator = entry.runtime_data

    @callback
    def _on_cell_health_received(event):
        dongle_id = event.data.get("dongle_id")
        if not dongle_id:
            return
        devices = coordinator.get_cell_health_data(dongle_id)
        if devices:
            _create_cell_health_entities(hass, entry, async_add_entities, dongle_id, devices)

    entry.async_on_unload(
        hass.bus.async_listen(f"{DOMAIN}_cellhealth_data_received", _on_cell_health_received)
    )


# Per-device sensors. Keys match cell_health.flatten_device(); per-cell
# resistance / voltage sensors are added per reported cell.
CELL_HEALTH_SENSOR_DEFS = [
    {"key": "status", "name": "Status"},
    {"key": "pack_voltage", "name": "Pack Voltage", "unit": "V", "device_class": "voltage", "state_class": "measurement"},
    {"key": "avg_cell_voltage", "name": "Average Cell Voltage", "unit": "V", "device_class": "voltage", "state_class": "measurement"},
    {"key": "cell_delta_mv", "name": "Cell Spread", "unit": "mV", "state_class": "measurement"},
    {"key": "max_cell", "name": "Max Cell Number"},
    {"key": "min_cell", "name": "Min Cell Number"},
    {"key": "balancing", "name": "Balancing"},
    {"key": "balance_current", "name": "Balance Current", "unit": "A", "device_class": "current", "state_class": "measurement"},
    {"key": "runtime_s", "name": "Runtime", "unit": "s", "device_class": "duration", "state_class": "total_increasing"},
    {"key": "faults", "name": "Faults"},
    {"key": "model", "name": "Model"},
    {"key": "sw", "name": "Firmware"},
    {"key": "res_median_mohm", "name": "Resistance Median", "unit": "mΩ", "state_class": "measurement"},
    {"key": "res_max_mohm", "name": "Resistance Max", "unit": "mΩ", "state_class": "measurement"},
    # Cells above 1.5x the device median — "check that busbar or sense lead".
    {"key": "res_flagged_count", "name": "Cells To Check", "state_class": "measurement", "attributes": ["res_flagged_cells"]},
    {"key": "balancer_enabled", "name": "Balancer Switch"},
    {"key": "balancer_start_voltage", "name": "Balancer Start Voltage", "unit": "V", "device_class": "voltage"},
    {"key": "balancer_trigger_mv", "name": "Balancer Trigger Spread", "unit": "mV"},
    {"key": "balancer_max_current", "name": "Balancer Max Current", "unit": "A", "device_class": "current"},
    # yes while the spread is over the trigger but no cell has reached the start voltage.
    {"key": "balancer_waiting", "name": "Balancer Waiting For Top Of Charge"},
]


def _create_cell_health_entities(hass, entry, async_add_entities, dongle_id, devices):
    """One HA device per JK MAC (balancer or JK BMS) with the sensors above
    plus per-cell resistance and voltage."""
    from .cell_health import flatten_device, mac_slug

    coordinator = entry.runtime_data
    created = coordinator._cell_health_entities_created
    entities = []
    for mac, device in devices.items():
        marker = f"{dongle_id}:{mac}"
        if marker in created:
            continue
        flat = flatten_device(device)
        defs = list(CELL_HEALTH_SENSOR_DEFS)
        cell_count = len([k for k in flat if k.endswith("_resistance")])
        for n in range(1, cell_count + 1):
            defs.append({"key": f"cell_{n}_resistance", "name": f"Cell {n} Resistance", "unit": "mΩ", "state_class": "measurement"})
        volt_count = len([k for k in flat if k.endswith("_voltage") and k.startswith("cell_")])
        for n in range(1, volt_count + 1):
            defs.append({"key": f"cell_{n}_voltage", "name": f"Cell {n} Voltage", "unit": "V", "device_class": "voltage", "state_class": "measurement"})
        device_entities = [
            CellHealthSensor(hass, entry, dongle_id, mac, mac_slug(mac), device, sensor_def, flat.get(sensor_def["key"]))
            for sensor_def in defs
            if sensor_def["key"] in flat
        ]
        if device_entities:
            created.add(marker)
            entities.extend(device_entities)
    if entities:
        async_add_entities(entities)
        LOGGER.info(f"Created {len(entities)} cell-health sensors for {dongle_id} ({len(devices)} JK device(s))")


def _setup_battery_entity_listener(hass, entry, async_add_entities):
    """Set up listener for dynamic battery entity creation."""
    coordinator = entry.runtime_data

    @callback
    def _on_battery_data_received(event):
        """Handle battery data received event."""
        dongle_id = event.data.get("dongle_id")
        if not dongle_id:
            return
        battery_data = coordinator.get_battery_data(dongle_id)
        if battery_data and battery_data.get("batteries"):
            _create_battery_entities(hass, entry, async_add_entities, dongle_id, battery_data)

    entry.async_on_unload(
        hass.bus.async_listen(f"{DOMAIN}_battery_data_received", _on_battery_data_received)
    )


def _create_battery_entities(hass, entry, async_add_entities, dongle_id, battery_data):
    """Create battery sensor entities for a dongle."""
    coordinator = entry.runtime_data
    batteries = battery_data.get("batteries", [])

    if not batteries:
        return

    LOGGER.info(f"Creating battery detail sensors for {dongle_id}: {len(batteries)} batteries")

    # Define which battery fields to create sensors for
    battery_sensor_defs = [
        {"key": "soc", "name": "SOC", "unit": "%", "device_class": "battery", "state_class": "measurement"},
        {"key": "soh", "name": "SOH", "unit": "%", "state_class": "measurement"},
        {"key": "totalVoltage", "name": "Voltage", "unit": "V", "device_class": "voltage", "state_class": "measurement"},
        {"key": "current", "name": "Current", "unit": "A", "device_class": "current", "state_class": "measurement"},
        {"key": "currentRemainCapacity", "name": "Remaining Capacity", "unit": "Ah", "state_class": "measurement"},
        {"key": "currentFullCapacity", "name": "Full Capacity", "unit": "Ah", "state_class": "measurement"},
        {"key": "batMaxCellVoltage", "name": "Max Cell Voltage", "unit": "V", "device_class": "voltage", "state_class": "measurement"},
        {"key": "batMinCellVoltage", "name": "Min Cell Voltage", "unit": "V", "device_class": "voltage", "state_class": "measurement"},
        {"key": "batMaxCellNumVolt", "name": "Max Cell Voltage Number", "state_class": "measurement"},
        {"key": "batMinCellNumVolt", "name": "Min Cell Voltage Number", "state_class": "measurement"},
        {"key": "batMaxCellTemp", "name": "Max Cell Temperature", "unit": "°C", "device_class": "temperature", "state_class": "measurement"},
        {"key": "batMinCellTemp", "name": "Min Cell Temperature", "unit": "°C", "device_class": "temperature", "state_class": "measurement"},
        {"key": "batMaxCellNumTemp", "name": "Max Cell Temp Number", "state_class": "measurement"},
        {"key": "batMinCellNumTemp", "name": "Min Cell Temp Number", "state_class": "measurement"},
        {"key": "batChargeVoltRef", "name": "Charge Voltage Reference", "unit": "V", "device_class": "voltage", "state_class": "measurement"},
        {"key": "batChargeMaxCur", "name": "Max Charge Current", "unit": "A", "device_class": "current", "state_class": "measurement"},
        {"key": "cycleCnt", "name": "Cycle Count", "state_class": "total_increasing"},
        {"key": "batterySn", "name": "Serial Number"},
        {"key": "fwVersionText", "name": "Firmware Version"},
    ]

    # The firmware's batIndex is unreliable — multiple batteries can all report
    # batIndex == 0 — so use the list position as the stable per-battery index.
    # Track per (dongle, position) so re-fired events don't recreate entities
    # (which would raise "unique id already registered") but DO create entities
    # for any new battery positions that appear later.
    created = coordinator._battery_entities_created

    entities = []
    for position, battery in enumerate(batteries):
        marker = f"{dongle_id}:{position}"
        if marker in created:
            continue
        position_entities = []
        for sensor_def in battery_sensor_defs:
            key = sensor_def["key"]
            if key not in battery:
                continue
            position_entities.append(
                BatteryDetailSensor(
                    hass, entry, dongle_id, position, key, sensor_def, battery.get(key)
                )
            )
        # Only mark this position done once we've actually built its entities.
        # A first payload that arrives before this position's fields are populated
        # would otherwise burn the marker and the entities would never be created.
        if position_entities:
            created.add(marker)
            entities.extend(position_entities)

    if entities:
        async_add_entities(entities)
        LOGGER.info(
            f"Created {len(entities)} battery detail sensors for {dongle_id} "
            f"({len(batteries)} batteries)"
        )


class InverterSensor(MonitorMySolarEntity, SensorEntity):
    def __init__(self, sensor_info, hass, entry, bank_name, dongle_id):
        """Initialize the sensor."""
        LOGGER.debug(f"Initializing sensor with info: {sensor_info} for dongle {dongle_id}")
        self.coordinator = entry.runtime_data
        self.sensor_info = sensor_info
        self._name = sensor_info["name"]
        self._unique_id = f"{entry.entry_id}_{dongle_id}_{sensor_info['unique_id']}".lower()
        self._state = None
        self._dongle_id = dongle_id
        self._formatted_dongle_id = self.coordinator.get_formatted_dongle_id(dongle_id)
        self._sensor_type = sensor_info["unique_id"]
        self._bank_name = bank_name
        self.entity_id: str = self.coordinator.build_entity_id("sensor", self._dongle_id, self._sensor_type)
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")
        self._unsubscribe_midnight = None
        self._reset_at_midnight = self._sensor_type in ["HourlyConsumption", "DailyConsumption"]
        LOGGER.debug(f"Initialized sensor {self.entity_id}")

        super().__init__(self.coordinator)

    @property
    def name(self):
        """Return the name of the sensor."""
        # If single dongle (has_entity_name is False), return just the name
        # If multiple dongles (has_entity_name is True), return entity name only
        if self._attr_has_entity_name:
            return self._name
        else:
            # For single dongle, return a clean name without device prefix
            return self._name

    @property
    def unique_id(self):
        return self._unique_id

    @property
    def state(self):
        return self._state

    @property
    def state_class(self):
        return self.sensor_info.get("state_class")

    @property
    def unit_of_measurement(self):
        return self.sensor_info.get("unit_of_measurement")

    @property
    def device_class(self):
        return self.sensor_info.get("device_class")
    
    @property
    def suggested_display_precision(self):
        """Return the suggested display precision for energy sensors."""
        if self.device_class == SensorDeviceClass.ENERGY:
            return 2
        return None

    @property
    def last_reset(self):
        """Return the time when the sensor was last reset (midnight)."""
        if self.state_class == "total":
            return datetime.min
        return None

    @property
    def device_info(self):
        return self.get_device_info(self._dongle_id, self._manufacturer, self.sensor_info.get("device_group"))

    @callback
    def _handle_coordinator_update(self) -> None:
        """Update sensor with latest data from coordinator."""

        # This method is called by your DataUpdateCoordinator when a successful update runs.
        if self.data_key in self.coordinator.entities:
            value = self.coordinator.entities[self.data_key]
            if value is not None:
                if self._sensor_type == "RunningTime" and isinstance(value, (float, int)):
                    # Convert seconds to HH:MM:SS format
                    seconds = int(value)
                    hours, remainder = divmod(seconds, 3600)
                    minutes, seconds = divmod(remainder, 60)
                    self._state = f"{hours:02}:{minutes:02}:{seconds:02}"
                # Convert Wh to kWh for energy consumption sensors
                elif self._sensor_type in ["HourlyConsumption", "DailyConsumption"] and isinstance(value, (float, int)):
                    # Convert from Wh to kWh by dividing by 1000
                    self._state = round(value / 1000, 3)
                    #LOGGER.debug(f"Converted {self._sensor_type} from {value}Wh to {self._state}kWh")
                else:
                    self._state = (
                        round(value, 2) if isinstance(value, (float, int)) else value
                    )
                self.throttled_async_write_ha_state()
        else:
            # A missing key is normal until this sensor's dongle has reported the
            # field (change-data firmware may never send static fields outside a
            # snapshot, and a quiet dongle in a multi-dongle entry has no data at
            # all). Every coordinator push runs this for every data-less sensor,
            # so a per-push WARNING floods the log and trips HA's
            # "logging too frequently" guard. Log once per entity, at DEBUG.
            if not getattr(self, "_missing_key_logged", False):
                self._missing_key_logged = True
                LOGGER.debug(
                    "entity %s data key %s not found (logged once per entity)",
                    self.entity_id, self.data_key,
                )

    async def async_added_to_hass(self) -> None:
        """When entity is added to hass."""
        await super().async_added_to_hass()
        
        # Set up midnight reset for consumption sensors
        if self._reset_at_midnight:
            @callback
            def reset_consumption(_):
                """Reset consumption to 0 at midnight."""
                LOGGER.info(f"Resetting {self._sensor_type} to 0 at midnight for {self._dongle_id}")
                self._state = 0
                self.async_write_ha_state()
                
                # Also reset in coordinator data
                self.coordinator.entities[self.data_key] = 0
            
            # Schedule reset at midnight (00:00:00)
            # For HourlyConsumption, also reset every hour
            if self._sensor_type == "HourlyConsumption":
                # Reset every hour on the hour
                self._unsubscribe_midnight = async_track_time_change(
                    self.hass,
                    reset_consumption,
                    minute=0,
                    second=0
                )
                LOGGER.debug(f"Set up hourly reset for {self._sensor_type} on {self._dongle_id}")
            else:  # DailyConsumption
                # Reset at midnight only
                self._unsubscribe_midnight = async_track_time_change(
                    self.hass,
                    reset_consumption,
                    hour=0,
                    minute=0,
                    second=0
                )
                LOGGER.debug(f"Set up daily midnight reset for {self._sensor_type} on {self._dongle_id}")
    
    async def async_will_remove_from_hass(self) -> None:
        """When entity will be removed from hass."""
        if self._unsubscribe_midnight:
            self._unsubscribe_midnight()
        await super().async_will_remove_from_hass()



class StatusSensor(MonitorMySolarEntity, SensorEntity):
    def __init__(self, sensor_info, hass, entry, bank_name, dongle_id):
        """Initialize the sensor."""
        LOGGER.debug(f"Initializing sensor with info: {sensor_info} for dongle {dongle_id}")
        self.coordinator = entry.runtime_data
        self.sensor_info = sensor_info
        self._name = sensor_info["name"]
        self._unique_id = f"{entry.entry_id}_{dongle_id}_{sensor_info['unique_id']}".lower()
        self._state = None
        self._dongle_id = dongle_id
        self._formatted_dongle_id = self.coordinator.get_formatted_dongle_id(dongle_id)
        self._sensor_type = sensor_info["unique_id"]
        self._bank_name = bank_name
        self.entity_id = self.coordinator.build_entity_id("sensor", self._dongle_id, self._sensor_type)
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")
        self._expected_attributes = sensor_info.get("attributes", [])

        # Initialize attributes with default values
        self._attributes = {attr: "unknown" for attr in self._expected_attributes}

        super().__init__(self.coordinator)

    @property
    def name(self):
        """Return the name of the sensor."""
        # If single dongle (has_entity_name is False), return just the name
        # If multiple dongles (has_entity_name is True), return entity name only
        if self._attr_has_entity_name:
            return self._name
        else:
            # For single dongle, return a clean name without device prefix
            return self._name

    @property
    def unique_id(self):
        return self._unique_id

    @property
    def state(self):
        return self._state
    @property
    def state_class(self):
        return self.sensor_info.get("state_class")

    @property
    def unit_of_measurement(self):
        return self.sensor_info.get("unit")

    @property
    def device_class(self):
        return self.sensor_info.get("device_class")
    
    @property
    def suggested_display_precision(self):
        """Return the suggested display precision for energy sensors."""
        if self.device_class == SensorDeviceClass.ENERGY:
            return 2
        return None

    @property
    def extra_state_attributes(self):
        return self._attributes

    @property
    def device_info(self):
        return self.get_device_info(self._dongle_id, self._manufacturer, self.sensor_info.get("device_group"))

    @callback
    def _handle_coordinator_update(self) -> None:
        """Update sensor with latest data from coordinator."""
        if self.data_key in self.coordinator.entities:
            value = self.coordinator.entities[self.data_key]
            if isinstance(value, dict):
                # Extract the 'uptime' for the sensor's state
                self._state = value.get("uptime")
                #LOGGER.debug(f'State updated to: {self._state}')

                # Update the sensor's attributes based on the expected attributes list
                for attr in self._expected_attributes:
                    self._attributes[attr] = value.get(attr, "unknown")

                #LOGGER.debug(f'Attributes updated to: {self._attributes}')

                self.throttled_async_write_ha_state()


class StatusFieldSensor(MonitorMySolarEntity, SensorEntity):
    """Diagnostic sensor exposing a single field from the /status payload.

    The full /status blob is stored by the coordinator at the dongle's `_uptime`
    entity_id. Rather than add new MQTT plumbing, each of these sensors reads that
    shared blob and pulls out one (possibly nested) field by a dotted path, e.g.
    "memory.heap_free" or "mqtt.ha_state".
    """

    def __init__(self, sensor_info, hass, entry, bank_name, dongle_id):
        self.coordinator = entry.runtime_data
        self.sensor_info = sensor_info
        self._name = sensor_info["name"]
        self._unique_id = f"{entry.entry_id}_{dongle_id}_{sensor_info['unique_id']}".lower()
        self._state = None
        self._dongle_id = dongle_id
        self._formatted_dongle_id = self.coordinator.get_formatted_dongle_id(dongle_id)
        self._sensor_type = sensor_info["unique_id"]
        self.entity_id = self.coordinator.build_entity_id("sensor", self._dongle_id, self._sensor_type)
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")
        # Dotted path into the /status blob, e.g. "memory.heap_free".
        self._status_field = sensor_info["status_field"]
        # Where the coordinator stores the raw /status blob for this dongle.
        self._status_source_entity_id = self.coordinator.build_entity_id(
            "sensor", self._dongle_id, "uptime"
        )
        # Honour per-sensor enabled-by-default (set False on noisy raw-byte
        # diagnostics to keep them out of the recorder unless the user opts in).
        # Set before super().__init__ so the base class doesn't override it.
        self._attr_entity_registry_enabled_default = sensor_info.get(
            "entity_registry_enabled_default", True
        )

        super().__init__(self.coordinator)

    @property
    def name(self):
        return self._name

    @property
    def unique_id(self):
        return self._unique_id

    @property
    def state(self):
        return self._state

    @property
    def state_class(self):
        return self.sensor_info.get("state_class")

    @property
    def unit_of_measurement(self):
        return self.sensor_info.get("unit_of_measurement")

    @property
    def device_class(self):
        return self.sensor_info.get("device_class")

    @property
    def entity_category(self):
        return EntityCategory.DIAGNOSTIC

    @property
    def device_info(self):
        return self.get_device_info(self._dongle_id, self._manufacturer, self.sensor_info.get("device_group"))

    @callback
    def _handle_coordinator_update(self) -> None:
        """Pull this field's value out of the shared /status blob."""
        value = self._extract_field()
        if value is not None:
            self._state = round(value, 2) if isinstance(value, float) else value
            self.throttled_async_write_ha_state()

    def _extract_field(self):
        """Return this sensor's field from the shared /status blob, or None."""
        blob = self.coordinator.entities.get(self._status_source_entity_id)
        if not isinstance(blob, dict):
            return None
        value = blob
        for part in self._status_field.split("."):
            if isinstance(value, dict) and part in value:
                value = value[part]
            else:
                return None
        return value

    @property
    def available(self) -> bool:
        """Availability.

        Fields that are optional per chip (e.g. the SD-card sensors, which don't
        exist on C6 / littlefs units) are marked with require_field=True: they are
        only available once the field actually appears in a /status payload, so a
        C6 unit shows them as unavailable rather than a stuck 'unknown'. All other
        status sensors follow the coordinator's normal availability.
        """
        if self.sensor_info.get("require_field"):
            # Only available once we've seen the field in a /status payload AND it's
            # currently present (absent on the wrong chip).
            return self._extract_field() is not None
        return True


class PowerFlowSensor(MonitorMySolarEntity, SensorEntity):
    def __init__(self, sensor_info, hass, entry, bank_name, dongle_id):
        """Initialize the Power Flow sensor."""
        self.coordinator = entry.runtime_data
        self.sensor_info = sensor_info
        self._name = sensor_info["name"]
        self._unique_id = f"{entry.entry_id}_{dongle_id}_{sensor_info['unique_id']}".lower()
        self._state = None
        self._dongle_id = dongle_id
        self._formatted_dongle_id = self.coordinator.get_formatted_dongle_id(dongle_id)
        self._sensor_type = sensor_info["unique_id"]
        self.entity_id = self.coordinator.build_entity_id("sensor", self._dongle_id, self._sensor_type)
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")
        self._attribute1 = sensor_info.get("attribute1")
        self._attribute2 = sensor_info.get("attribute2")
        self._value1 = 0
        self._value2 = 0

        super().__init__(self.coordinator)

    @property
    def name(self):
        """Return the name of the sensor."""
        # If single dongle (has_entity_name is False), return just the name
        # If multiple dongles (has_entity_name is True), return entity name only
        if self._attr_has_entity_name:
            return self._name
        else:
            # For single dongle, return a clean name without device prefix
            return self._name

    @property
    def unique_id(self):
        return self._unique_id

    @property
    def state(self):
        return self._state
    @property
    def state_class(self):
        return self.sensor_info.get("state_class")

    @property
    def unit_of_measurement(self):
        return self.sensor_info.get("unit_of_measurement")

    @property
    def device_class(self):
        return self.sensor_info.get("device_class")
    
    @property
    def suggested_display_precision(self):
        """Return the suggested display precision for energy sensors."""
        if self.device_class == SensorDeviceClass.ENERGY:
            return 2
        return None


    @property
    def extra_state_attributes(self):
        return {
            self._attribute1: self._value1,
            self._attribute2: self._value2,

        }

    @property
    def device_info(self):
        return self.get_device_info(self._dongle_id, self._manufacturer, self.sensor_info.get("device_group"))

    @callback
    def _handle_coordinator_update(self) -> None:
        """Update sensor with latest data from coordinator."""
        attr1_entity_id = self.coordinator.build_entity_id("sensor", self._dongle_id, self._attribute1)
        attr2_entity_id = self.coordinator.build_entity_id("sensor", self._dongle_id, self._attribute2)
        if attr1_entity_id in self.coordinator.entities:
            attr1_value = self.coordinator.entities[attr1_entity_id]
            if attr1_value is not None:
                self._value1 = float(attr1_value)
        if attr2_entity_id in self.coordinator.entities:
            attr2_value = self.coordinator.entities[attr2_entity_id]
            if attr2_value is not None:
                self._value2 = float(attr2_value)

        # Calculate the flow value
        if self._value1 > 0:
            self._state = -1 * self._value1
        else:
            self._state = self._value2

        self.throttled_async_write_ha_state()

class CombinedSensor(MonitorMySolarEntity, SensorEntity):
    def __init__(self, sensor_info, hass, entry, dongle_id):
        """Initialize the Combined sensor."""
        self.coordinator = entry.runtime_data
        self.sensor_info = sensor_info
        self._name = sensor_info["name"]
        self._unique_id = f"{entry.entry_id}_{sensor_info['unique_id']}".lower()
        self._state = None
        self._dongle_id = self.coordinator.dongle_id
        self._device_id = self.coordinator.dongle_id
        self._sensor_type = sensor_info["unique_id"]
        self.entity_id = f"sensor.{self._device_id}_{self._sensor_type.lower()}"
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")
        self._attributes = sensor_info.get("attributes", [])
        self._sensor_values = {attr: 0.0 for attr in self._attributes}  # Store individual sensor values

        super().__init__(self.coordinator)

    @property
    def name(self):
        return self._name

    @property
    def unique_id(self):
        return self._unique_id

    @property
    def state(self):
        return self._state
    @property
    def state_class(self):
        return self.sensor_info.get("state_class")

    @property
    def unit_of_measurement(self):
        return self.sensor_info.get("unit_of_measurement")

    @property
    def device_class(self):
        return self.sensor_info.get("device_class")
    
    @property
    def suggested_display_precision(self):
        """Return the suggested display precision for energy sensors."""
        if self.device_class == SensorDeviceClass.ENERGY:
            return 2
        return None


    @property
    def extra_state_attributes(self):
        return self._sensor_values

    @property
    def device_info(self):
        return self.get_device_info(self._dongle_id, self._manufacturer)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Update sensor with latest data from coordinator."""
        LOGGER.warning(f"CombinedSensor id: {self.entity_id}")
        LOGGER.warning(f"sensor_values: {self._sensor_values}")
        if self.data_key in self.coordinator.entities:
            value = self.coordinator.entities[self.data_key]
            if value is not None:

                if self.entity_id in self._sensor_values:
                    self._sensor_values[self.entity_id] = float(value)

                    # Example operation: Summing all sensor values
                    self._state = sum(self._sensor_values.values())
                    self.throttled_async_write_ha_state()

class BankUpdateSensor(MonitorMySolarEntity, SensorEntity):
    def __init__(self, sensor_info, hass, entry, bank_name, dongle_id):
        """Initialize the Bank Update sensor."""
        self.coordinator = entry.runtime_data
        self.sensor_info = sensor_info
        self._name = sensor_info["name"]
        self._unique_id = f"{entry.entry_id}_{dongle_id}_{sensor_info['unique_id']}".lower()
        self._state = None
        self._dongle_id = dongle_id
        self._formatted_dongle_id = self.coordinator.get_formatted_dongle_id(dongle_id)
        self._sensor_type = sensor_info["unique_id"]
        self.entity_id = self.coordinator.build_entity_id("sensor", self._dongle_id, self._sensor_type)
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")
        
        # Set optional entity registry enabled default attribute
        self._attr_entity_registry_enabled_default = sensor_info.get("entity_registry_enabled_default", True)

        # Initialize attributes with None values
        self._attributes = {attr: None for attr in sensor_info.get("attributes", [])}

        super().__init__(self.coordinator)

    @property
    def name(self):
        """Return the name of the sensor."""
        # If single dongle (has_entity_name is False), return just the name
        # If multiple dongles (has_entity_name is True), return entity name only
        if self._attr_has_entity_name:
            return self._name
        else:
            # For single dongle, return a clean name without device prefix
            return self._name

    @property
    def unique_id(self):
        return self._unique_id

    @property
    def state(self):
        """Return the most recent update time."""
        return self._state

    @property
    def device_class(self):
        return self.sensor_info.get("device_class")
    
    @property
    def suggested_display_precision(self):
        """Return the suggested display precision for energy sensors."""
        if self.device_class == SensorDeviceClass.ENERGY:
            return 2
        return None

    @property
    def extra_state_attributes(self):
        return self._attributes

    @property
    def device_info(self):
        return self.get_device_info(self._dongle_id, self._manufacturer, self.sensor_info.get("device_group"))

    @callback
    def _handle_bank_update(self, event):
        """Handle bank update events."""
        # Skip processing if entity is disabled
        if not self.enabled:
            return
            
        bank_name = event.data.get("bank_name")
        event_dongle_id = event.data.get("dongle_id")
        
        # Only process events for our specific dongle
        if event_dongle_id != self._dongle_id:
            return
            
        LOGGER.debug(f"Update Event Called for: {bank_name} on dongle {event_dongle_id}")
        if bank_name:
            current_time = datetime.now().isoformat()
            attr_name = f"{bank_name}_last_update"
            LOGGER.debug(f"Updating Attribute name: {attr_name}")

            if attr_name in self._attributes:
                self._attributes[attr_name] = current_time
                self._state = current_time  # Update state to most recent update
                self.throttled_async_write_ha_state()

    async def async_added_to_hass(self):
        """Subscribe to events when added to hass."""
        await super().async_added_to_hass()
        LOGGER.debug(f"Subscribing to bank update event for {self.entity_id}")
        self.async_on_remove(
            self.hass.bus.async_listen(f"{DOMAIN}_bank_updated", self._handle_bank_update)
        )

class FaultWarningSensor(MonitorMySolarEntity, SensorEntity):
    def __init__(self, sensor_info, hass, entry, bank_name, dongle_id):
        """Initialize the fault/warning sensor."""
        self.coordinator = entry.runtime_data
        self.sensor_info = sensor_info
        self._name = sensor_info["name"]
        self._unique_id = f"{entry.entry_id}_{dongle_id}_{sensor_info['unique_id']}".lower()
        self._state = None
        self._dongle_id = dongle_id
        self._device_id = dongle_id
        self._sensor_type = sensor_info["unique_id"]
        self.entity_id = self.coordinator.build_entity_id("sensor", self._dongle_id, self._sensor_type)
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")
        self._bank_name = bank_name

        self._history = []
        self._state = "No Fault" if "fault" in sensor_info["unique_id"] else "No Warning"
        self._value = 0

        super().__init__(self.coordinator)

    @property
    def name(self):
        return self._name

    @property
    def unique_id(self):
        return self._unique_id

    @property
    def state(self):
        """Return the state of the sensor."""
        if self._value == 0:
            return "No Fault" if "fault" in self._sensor_type else "No Warning"
        return self._state

    @property
    def extra_state_attributes(self):
        """Return the state attributes."""
        attrs = {
            "value": self._value,
            "history": self._history
        }
        return attrs
    @property
    def device_info(self):
        return self.get_device_info(self._dongle_id, self._manufacturer, self.sensor_info.get("device_group"))


    @callback
    def _handle_coordinator_update(self) -> None:
        """Update sensor with latest data from coordinator."""
        if self.data_key in self.coordinator.entities:
            value_data = self.coordinator.entities[self.data_key]
            #LOGGER.debug(f"Value data: {value_data}")
            if isinstance(value_data, dict):
                self._value = value_data.get("value", 0)
                description = value_data.get("description")
                #LOGGER.debug(f"Description: {description}")

                if description:  # New fault/warning
                    self._state = description
                    start_time = value_data.get("start_time", "Unknown")
                    end_time = value_data.get("end_time", "Ongoing")

                    # Check if the last entry in history is ongoing and matches the current description
                    if self._history and self._history[-1]["end_time"] == "Ongoing" and self._history[-1]["description"] == description:
                        # Update the end time of the ongoing event
                        self._history[-1]["end_time"] = end_time
                    else:
                        # Append a new entry for a new event
                        self._history.append({
                            "description": description,
                            "value": self._value,
                            "start_time": start_time,
                            "end_time": end_time
                        })
                    # LOGGER.debug(f"History: {self._history}")
                else:  # Reset state
                    self._state = "No Fault" if "fault" in self._sensor_type else "No Warning"

                    # If there's an ongoing issue in history, mark it as resolved
                    if self._history and self._history[-1]["end_time"] == "Ongoing":
                        self._history[-1]["end_time"] = value_data.get("timestamp", "Unknown")

            self.throttled_async_write_ha_state()

class CalculatedSensor(MonitorMySolarEntity, SensorEntity):
    def __init__(self, sensor_info, hass, entry, bank_name, dongle_id):
        """Initialize the calculated sensor."""
        self.coordinator = entry.runtime_data
        self.sensor_info = sensor_info
        self._name = sensor_info["name"]
        self.entry = entry  # Store the entry for use in event handling
        # Per-dongle entity: unique_id MUST include the dongle_id so it stays
        # distinct across dongles and never collides with the plain-sensor form
        # of the same key (which caused _2 duplicates).
        self._unique_id = f"{entry.entry_id}_{dongle_id}_{sensor_info['unique_id']}".lower()
        self._state = None

        # Store the formatted IDs
        self._dongle_id = dongle_id  # For device_info
        self._formatted_id = self.coordinator.get_formatted_dongle_id(dongle_id)   # For sensor entity matching

        self._sensor_type = sensor_info["unique_id"]
        self.entity_id = self.coordinator.build_entity_id("sensor", self._dongle_id, self._sensor_type)
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")
        self._bank_name = bank_name

        # Get calculation info
        self._calculation = sensor_info.get("calculation", {})
        self._operation = self._calculation.get("operation")
        self._source_sensors = self._calculation.get("sensors", [])
        self._sensor_values = {sensor: 0 for sensor in self._source_sensors}

        super().__init__(self.coordinator)

    @property
    def name(self):
        return self._name

    @property
    def unique_id(self):
        return self._unique_id

    @property
    def state(self):
        return self._state

    @property
    def state_class(self):
        return self.sensor_info.get("state_class")

    @property
    def unit_of_measurement(self):
        return self.sensor_info.get("unit_of_measurement")

    @property
    def device_class(self):
        return self.sensor_info.get("device_class")
    
    @property
    def suggested_display_precision(self):
        """Return the suggested display precision for energy sensors."""
        if self.device_class == SensorDeviceClass.ENERGY:
            return 2
        return None

    @property
    def device_info(self):
        return self.get_device_info(self._dongle_id, self._manufacturer, self.sensor_info.get("device_group"))

    def _calculate_state(self):
        """Calculate the state based on the operation and sensor values."""
        if self._operation == "division":
            numerator = self._sensor_values[self._source_sensors[0]]
            denominator = self._sensor_values[self._source_sensors[1]]
            if denominator and denominator != 0:
                self._state = round(numerator / denominator, 2)
            else:
                self._state = 0

        elif self._operation == "battery_time":
            capacity_ah = self._sensor_values.get("batcapacity", 0)
            voltage = self._sensor_values.get("vbat", 0)
            load_watts = self._sensor_values.get("pload", 0)
            eps_watts = self._sensor_values.get("peps", 0)
            battery_flow = self._sensor_values.get("batteryflow_live", 0)
            soc = self._sensor_values.get("soc", 0)
            pv_power = self._sensor_values.get("pall", 0)

            # Use peps if pload is 0 (grid is down, load is on EPS)
            if load_watts == 0 and eps_watts > 0:
                load_watts = eps_watts

            if capacity_ah > 0 and voltage > 0 and soc > 0:
                usable_energy_wh = (capacity_ah * voltage) * (soc / 100)
                net_load = max(load_watts - pv_power, 0)
                adjusted_load = net_load - battery_flow

                if adjusted_load > 0:
                    self._state = round(usable_energy_wh / adjusted_load, 2)
                else:
                    self._state = "Charging"

                # Calculate attributes
                self._attr_extra_state_attributes = {
                    "calculated_kwh_storage_total": round(capacity_ah * voltage / 1000, 2),
                    "calculated_kwh_left": round((capacity_ah * voltage * (soc / 100)) / 1000, 2),
                }

                # Calculate time battery empty
                if adjusted_load > 0:
                    hours_remaining = usable_energy_wh / adjusted_load
                    current_time = datetime.now()
                    empty_time = current_time + timedelta(hours=hours_remaining)

                    self._attr_extra_state_attributes.update({
                        "time_battery_empty": empty_time.strftime('%Y-%m-%d %H:%M:%S'),
                        "human_readable_time_left": f"{int(hours_remaining)} hours, {int((hours_remaining - int(hours_remaining)) * 60)} minutes"
                    })
            else:
                self._state = "Unavailable"
                self._attr_extra_state_attributes = {
                    "calculated_kwh_storage_total": "Unavailable",
                    "calculated_kwh_left": "Unavailable",
                    "time_battery_empty": "Unavailable",
                    "human_readable_time_left": "Unavailable"
                }

    @callback
    def _handle_coordinator_update(self) -> None:
        """Update sensor with latest data from coordinator."""
        # Get our source sensor IDs using the entry ID format
        source_entity_ids = {
            self.coordinator.build_entity_id("sensor", self._dongle_id, sensor): sensor
            for sensor in self._source_sensors
        }

        for entity_id in source_entity_ids.keys():
            # Check if this event matches one of our source sensors
             if entity_id in self.coordinator.entities:
                value = self.coordinator.entities[entity_id]
                if value is not None:
                    sensor_name = source_entity_ids[entity_id]
                    self._sensor_values[sensor_name] = float(value)

                    # LOGGER.debug(
                    #     f"Updated {sensor_name} value to {value} for calculated sensor {self.entity_id}"
                    # )

                    self._calculate_state()
                    self.throttled_async_write_ha_state()

class TemperatureSensor(MonitorMySolarEntity, SensorEntity):
    def __init__(self, sensor_info, hass, entry, bank_name, dongle_id):
        """Initialize the temperature sensor."""
        LOGGER.debug(f"Initializing sensor with info: {sensor_info}")
        self.coordinator = entry.runtime_data
        self.sensor_info = sensor_info
        self._name = sensor_info["name"]
        # Per-dongle entity: unique_id MUST include the dongle_id (see CalculatedSensor).
        self._unique_id = f"{entry.entry_id}_{dongle_id}_{sensor_info['unique_id']}".lower()
        self._state = None
        self._dongle_id = dongle_id
        self._device_id = dongle_id
        self._sensor_type = sensor_info["unique_id"]
        self._bank_name = bank_name
        self.entity_id = self.coordinator.build_entity_id("sensor", self._dongle_id, self._sensor_type)
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")

       

        super().__init__(self.coordinator)

    @property
    def name(self):
        return self._name

    @property
    def unique_id(self):
        return self._unique_id

    @property
    def native_value(self):
        return self._state

    @property
    def state_class(self):
        return self.sensor_info.get("state_class")

    @property
    def native_unit_of_measurement(self):
        return UnitOfTemperature.CELSIUS

    @property
    def device_class(self):
        return self.sensor_info.get("device_class")

    @property
    def suggested_display_precision(self):
        """Return the suggested display precision."""
        return 1

    @property
    def last_reset(self):
        """Return the time when the sensor was last reset (midnight)."""
        if self.state_class == "total":
            return datetime.min
        return None

    @property
    def device_info(self):
        return self.get_device_info(self._dongle_id, self._manufacturer, self.sensor_info.get("device_group"))

    @callback
    def _handle_coordinator_update(self) -> None:
        """Update sensor with latest data from coordinator."""
        if self.data_key in self.coordinator.entities:
            value = self.coordinator.entities[self.data_key]
            if value is not None:
                self._state = (
                    round(value, 2) if isinstance(value, (float, int)) else value
                )
                LOGGER.debug(f"Sensor {self.entity_id} state updated to {self._state}")
                self.throttled_async_write_ha_state()

class CombinedParallelSensor(MonitorMySolarEntity, SensorEntity):
    """Sensor that combines values from multiple dongles."""
    
    def __init__(self, sensor_info, hass, entry, dongle_ids):
        """Initialize the combined parallel sensor."""
        self.coordinator = entry.runtime_data
        self.sensor_info = sensor_info
        self._name = sensor_info["name"]
        self._unique_id = f"{entry.entry_id}_{sensor_info['unique_id']}".lower()
        self._state = None
        self._dongle_ids = dongle_ids
        self._virtual_id = "combined_parallel"
        self._formatted_dongle_id = "combined"
        self._sensor_type = sensor_info["unique_id"]
        self.entity_id = f"sensor.{self._formatted_dongle_id}_{self._sensor_type.lower()}"
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")
        
        # Get calculation info
        self._calculation = sensor_info.get("calculation", {})
        self._operation = self._calculation.get("operation")
        self._source_entity = self._calculation.get("source_entity")
        self._source_entities = self._calculation.get("source_entities", [])
        self._source_values = {}
        
        # Track source entities that we need to monitor
        self._tracked_entities = []
        
        if self._source_entities:
            # Handle multiple source entities (for NET calculations)
            for dongle_id in dongle_ids:
                for source_entity in self._source_entities:
                    source_entity_id = self.coordinator.build_entity_id("sensor", dongle_id, source_entity)
                    self._tracked_entities.append(source_entity_id)
                    self._source_values[source_entity_id] = None
        else:
            # Handle single source entity (for standard combined calculations)
            for dongle_id in dongle_ids:
                source_entity_id = self.coordinator.build_entity_id("sensor", dongle_id, self._source_entity)
                self._tracked_entities.append(source_entity_id)
                self._source_values[source_entity_id] = None
        
        # Set up state tracking
        for entity_id in self._tracked_entities:
            self._async_add_entity_listener(entity_id)
        
        super().__init__(self.coordinator)
        
        # Initialize the state based on current source values
        self.hass.async_create_task(self._initialize_state())
    
    def _async_add_entity_listener(self, entity_id):
        """Set up a listener for a source entity."""
        # Check if the entity exists before setting up the listener
        if entity_id not in self.coordinator.entities:
            LOGGER.debug(f"Source entity {entity_id} does not exist yet, skipping listener setup")
            return
            
        @callback
        def async_state_changed_listener(event: Event[EventStateChangedData]) -> None:
            """Handle entity state changes."""
            if (new_state := event.data["new_state"]) is None:
                return
                
            try:
                value = float(new_state.state)
                self._source_values[entity_id] = value
                # Use create_task to run the async method from a sync callback
                self.hass.async_create_task(self._update_combined_state())
            except (ValueError, TypeError):
                LOGGER.warning(f"Invalid state value for {entity_id}: {new_state.state}")
                
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, entity_id, async_state_changed_listener
            )
        )
    
    async def _update_combined_state(self):
        """Calculate the combined state based on source entities."""
        # Filter out None values
        values = [v for v in self._source_values.values() if v is not None]
        
        if not values:
            LOGGER.debug(f"No values available for combined sensor {self._name}")
            self._state = None
            self.throttled_async_write_ha_state()
            return
            
        if self._operation == "addition":
            self._state = sum(values)
        elif self._operation == "average":
            self._state = sum(values) / len(values)
        elif self._operation == "net_power":
            # For NET power calculations (L1 + L2)
            self._state = sum(values)
        elif self._operation == "net_current":
            # For NET current calculations (L1 + L2)
            self._state = sum(values)
        else:
            LOGGER.warning(f"Unknown operation {self._operation} for combined sensor {self._name}")
            return
            
        # Round to 2 decimal places
        if isinstance(self._state, float):
            self._state = round(self._state, 2)
            
        self.throttled_async_write_ha_state()
    
    async def _initialize_state(self):
        """Initialize the state based on current source entity states."""
        await asyncio.sleep(2)  # Give entities time to load
        
        for entity_id in self._tracked_entities:
            state = self.hass.states.get(entity_id)
            if state and state.state not in [STATE_UNKNOWN, "unavailable"]:
                try:
                    value = float(state.state)
                    self._source_values[entity_id] = value
                except (ValueError, TypeError):
                    LOGGER.debug(f"Could not parse state for {entity_id}: {state.state}")
        
        await self._update_combined_state()
        
    @property
    def name(self):
        return self._name
        
    @property
    def unique_id(self):
        return self._unique_id
        
    @property
    def state(self):
        return self._state
        
    @property
    def state_class(self):
        return self.sensor_info.get("state_class")
        
    @property
    def unit_of_measurement(self):
        return self.sensor_info.get("unit_of_measurement")
        
    @property
    def device_class(self):
        return self.sensor_info.get("device_class")
    
    @property
    def suggested_display_precision(self):
        """Return the suggested display precision for energy sensors."""
        if self.device_class == SensorDeviceClass.ENERGY:
            return 2
        return None
        
    @property
    def available(self):
        # At least one source value should be available
        return any(v is not None for v in self._source_values.values())
        
    @property
    def extra_state_attributes(self):
        """Return extra attributes about the combined sensor."""
        # Format the dongle values for display
        dongle_values = {}
        for entity_id, value in self._source_values.items():
            # Extract dongle ID from entity_id (e.g., sensor.dongle_12_34_56_78_90_12_pall)
            parts = entity_id.split('.')[-1].split('_')
            if len(parts) >= 6:  # dongle_XX_XX_XX_XX_XX + setting name
                dongle_id = '_'.join(parts[:6]).replace('_', ':')
                dongle_values[f"{dongle_id}"] = str(value) if value is not None else "unknown"
        
        return {
            **dongle_values,
            "source_entities": self._tracked_entities,
            "operation": self._operation
        }
        
    @property
    def device_info(self):
        # Create a custom device info for the virtual combined device
        device_info = {
            "identifiers": {(DOMAIN, self._virtual_id)},
            "name": "Combined Parallel Inverters",
            "manufacturer": f"{self._manufacturer}",
            "model": f"Virtual Combined Device ({len(self._dongle_ids)} inverters)"
        }
        return device_info
        
    @callback
    def _handle_coordinator_update(self) -> None:
        """Override to prevent looking for combined entity in coordinator."""
        # Combined entities don't receive direct MQTT updates
        # They only update based on their source entities
        pass


class SyncStatusSensor(MonitorMySolarEntity, SensorEntity):
    """Sensor that shows the synchronization status of multiple inverters."""
    
    def __init__(self, hass, entry: MonitorMySolarEntry, dongle_ids):
        """Initialize the sync status sensor."""
        self.coordinator = entry.runtime_data
        self._name = "Inverter Sync Status"
        self._unique_id = f"{entry.entry_id}_sync_status".lower()
        self._state = "unknown"
        self._dongle_ids = dongle_ids
        self._virtual_id = "combined_parallel"
        self._formatted_dongle_id = "combined"
        self.entity_id = f"sensor.{self._formatted_dongle_id}_sync_status"
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")
        
        # Sync status tracking
        self._total_settings = 0
        self._out_of_sync_count = 0
        self._last_check_time = None
        self._sync_details = {}  # {setting_id: {dongle_id: value}}
        self._monitored_settings = {}  # {unique_id: entity_type}
        
        # Get entity configuration for monitoring
        inverter_brand = self.coordinator.inverter_brand
        brand_entities = ENTITIES.get(inverter_brand, {})
        
        # Build list of settings to monitor
        monitored_types = ["switch", "number", "select", "time", "time_hhmm"]
        for entity_type in monitored_types:
            if entity_type not in brand_entities:
                continue
                
            for bank_name, entities in brand_entities[entity_type].items():
                # Skip combined entities
                if bank_name == "combined":
                    continue
                    
                for entity_config in entities:
                    unique_id = entity_config["unique_id"]
                    self._monitored_settings[unique_id] = entity_type
        
        self._total_settings = len(self._monitored_settings)
        
        super().__init__(self.coordinator)
        
        # Start periodic sync status check (but not during startup)
        if self.coordinator._hass_startup_complete:
            self.hass.async_create_task(self._start_monitoring())
        else:
            # Schedule to start after startup is complete
            from homeassistant.helpers.event import async_call_later
            async def start_after_startup(now=None):
                if self.coordinator._hass_startup_complete:
                    self.hass.async_create_task(self._start_monitoring())
                else:
                    # If still not ready, schedule again
                    async_call_later(self.hass, 5, start_after_startup)
            async_call_later(self.hass, 35, start_after_startup)  # Start after our 30s startup delay
    
    async def _start_monitoring(self):
        """Start monitoring sync status."""
        # Initial delay to let entities load
        await asyncio.sleep(10)
        
        # Initial check
        await self._check_sync_status()
        
        # Set up periodic check every 30 seconds using async_call_later instead of blocking loop
        self._schedule_next_check()
    
    def _schedule_next_check(self):
        """Schedule the next sync status check."""
        from homeassistant.helpers.event import async_call_later
        
        async def check_and_schedule(_):
            await self._check_sync_status()
            self._schedule_next_check()  # Schedule the next check
        
        # Schedule next check in 30 seconds
        async_call_later(self.hass, 30, check_and_schedule)
    
    async def _check_sync_status(self):
        """Check the sync status of all monitored settings."""
        self._last_check_time = datetime.now().isoformat()
        self._sync_details = {}
        self._out_of_sync_count = 0
        
        for unique_id, entity_type in self._monitored_settings.items():
            setting_values = {}
            
            # Get values from all dongles for this setting
            for dongle_id in self._dongle_ids:
                # Determine entity ID based on type
                if entity_type == "time_hhmm":
                    entity_id = self.coordinator.build_entity_id("time", dongle_id, unique_id)
                else:
                    entity_id = self.coordinator.build_entity_id(entity_type, dongle_id, unique_id)
                
                state = self.hass.states.get(entity_id)
                if state and state.state not in [STATE_UNKNOWN, "unavailable"]:
                    setting_values[dongle_id] = state.state
                else:
                    setting_values[dongle_id] = "unknown"
            
            self._sync_details[unique_id] = setting_values
            
            # Check if values are different (excluding unknowns)
            known_values = [v for v in setting_values.values() if v != "unknown"]
            if known_values and len(set(known_values)) > 1:
                self._out_of_sync_count += 1
        
        # Update state
        if self._out_of_sync_count == 0:
            self._state = "synced"
        else:
            self._state = f"{self._out_of_sync_count} unsynced"
        
        self.throttled_async_write_ha_state()
        LOGGER.debug(f"Sync status check complete: {self._out_of_sync_count} out of sync settings")
    
    @property
    def name(self):
        return self._name
        
    @property
    def unique_id(self):
        return self._unique_id
        
    @property
    def state(self):
        return self._state
        
    @property
    def icon(self):
        if self._state == "synced":
            return "mdi:check-circle"
        elif self._state == "unknown":
            return "mdi:help-circle"
        else:
            return "mdi:alert-circle"
        
    @property
    def available(self):
        return True
        
    @property
    def extra_state_attributes(self):
        """Return detailed sync status attributes."""
        attributes = {
            "last_check": self._last_check_time,
            "total_settings": self._total_settings,
            "out_of_sync_count": self._out_of_sync_count,
            "sync_enabled": self.coordinator.get_sync_settings_enabled()
        }
        
        # Create sync status grid
        if self._sync_details:
            # Create header row with dongle IDs
            grid_data = {}
            
            # Group settings by their sync status
            synced_settings = {}
            unsynced_settings = {}
            
            for setting_id, values in self._sync_details.items():
                # Get all non-unknown values
                known_values = {k: v for k, v in values.items() if v != "unknown"}
                
                if not known_values:
                    continue
                    
                # Check if all known values are the same
                unique_values = set(known_values.values())
                if len(unique_values) == 1:
                    synced_settings[setting_id] = values
                else:
                    unsynced_settings[setting_id] = values
            
            # Add unsynced settings first
            if unsynced_settings:
                attributes["unsynced_settings"] = {}
                for setting_id, values in unsynced_settings.items():
                    row = {}
                    for dongle_id, value in values.items():
                        # Format dongle ID for display
                        display_id = dongle_id.split('-')[1] if '-' in dongle_id else dongle_id
                        row[display_id] = f"❌ {value}"
                    attributes["unsynced_settings"][setting_id] = row
            
            # Add synced settings count
            attributes["synced_settings_count"] = len(synced_settings)
            
            # Optionally show some synced settings (first 5)
            if synced_settings:
                attributes["synced_settings_sample"] = {}
                for i, (setting_id, values) in enumerate(synced_settings.items()):
                    if i >= 5:  # Only show first 5
                        break
                    row = {}
                    for dongle_id, value in values.items():
                        display_id = dongle_id.split('-')[1] if '-' in dongle_id else dongle_id
                        row[display_id] = f"✅ {value}"
                    attributes["synced_settings_sample"][setting_id] = row
        
        return attributes
        
    @property
    def device_info(self):
        # Create a custom device info for the virtual combined device
        device_info = {
            "identifiers": {(DOMAIN, self._virtual_id)},
            "name": "Combined Parallel Inverters",
            "manufacturer": f"{self._manufacturer}",
            "model": f"Virtual Combined Device ({len(self._dongle_ids)} inverters)"
        }
        return device_info
    
    @callback
    def _handle_coordinator_update(self) -> None:
        """Override to prevent looking for entity in coordinator."""
        # This sensor doesn't receive direct MQTT updates
        pass


class BatteryDetailSensor(MonitorMySolarEntity, SensorEntity):
    """Sensor for extended battery data received on dongleid/batteries topic."""

    def __init__(self, hass, entry, dongle_id, bat_index, key, sensor_def, initial_value):
        """Initialize the battery detail sensor."""
        self.coordinator = entry.runtime_data
        self._dongle_id = dongle_id
        self._formatted_dongle_id = self.coordinator.get_formatted_dongle_id(dongle_id)
        self._bat_index = bat_index
        self._key = key
        self._sensor_def = sensor_def
        self._name = f"Battery {bat_index + 1} {sensor_def['name']}"
        self._unique_id = f"{entry.entry_id}_{dongle_id}_battery_{bat_index}_{key}".lower()
        self._state = initial_value
        self.entity_id = self.coordinator.build_entity_id("sensor", self._dongle_id, f"battery_{bat_index}_{key}")
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")

        super().__init__(self.coordinator)

    @property
    def name(self):
        return self._name

    @property
    def unique_id(self):
        return self._unique_id

    @property
    def state(self):
        return self._state

    @property
    def state_class(self):
        return self._sensor_def.get("state_class")

    @property
    def unit_of_measurement(self):
        return self._sensor_def.get("unit")

    @property
    def device_class(self):
        return self._sensor_def.get("device_class")

    @property
    def device_info(self):
        """Return device info linking to a single battery device per dongle."""
        return {
            "identifiers": {(DOMAIN, f"{self._dongle_id}_batteries")},
            "name": f"{self._dongle_id} - Batteries",
            "manufacturer": self._manufacturer,
            "model": "Extended Battery Data",
            "via_device": (DOMAIN, self._dongle_id),
        }

    @callback
    def _handle_coordinator_update(self) -> None:
        """Update sensor with latest data from coordinator."""
        if self.data_key in self.coordinator.entities:
            value = self.coordinator.entities[self.data_key]
            if value is not None:
                self._state = (
                    round(value, 2) if isinstance(value, (float, int)) else value
                )
                self.throttled_async_write_ha_state()


class CellHealthSensor(MonitorMySolarEntity, SensorEntity):
    """One value of a JK device (balancer or JK BMS) from <id>/cellhealth."""

    def __init__(self, hass, entry, dongle_id, mac, slug, device, sensor_def, initial_value):
        self.coordinator = entry.runtime_data
        self._dongle_id = dongle_id
        self._formatted_dongle_id = self.coordinator.get_formatted_dongle_id(dongle_id)
        self._mac = mac
        self._slug = slug
        self._key = sensor_def["key"]
        self._sensor_def = sensor_def
        self._role = device.get("role") or "battery"
        self._model = device.get("model") or ("JK balancer" if self._role == "balancer" else "JK BMS")
        label = "Balancer" if self._role == "balancer" else "JK BMS"
        self._name = f"{label} {mac[-5:]} {sensor_def['name']}"
        self._unique_id = f"{entry.entry_id}_{dongle_id}_cellhealth_{slug}_{self._key}".lower()
        self._state = initial_value
        self.entity_id = self.coordinator.build_entity_id("sensor", dongle_id, f"cellhealth_{slug}_{self._key}")
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")
        super().__init__(self.coordinator)

    @property
    def name(self):
        return self._name

    @property
    def unique_id(self):
        return self._unique_id

    @property
    def state(self):
        return self._state

    @property
    def state_class(self):
        return self._sensor_def.get("state_class")

    @property
    def unit_of_measurement(self):
        return self._sensor_def.get("unit")

    @property
    def device_class(self):
        return self._sensor_def.get("device_class")

    @property
    def extra_state_attributes(self):
        attrs = {"mac": self._mac, "role": self._role}
        for key in self._sensor_def.get("attributes", []):
            attrs[key] = self.coordinator.entities.get(
                self.coordinator.build_entity_id("sensor", self._dongle_id, f"cellhealth_{self._slug}_{key}")
            )
        if self._key == "res_flagged_count" and self._state:
            attrs["advice"] = "check that busbar or sense lead"
        return attrs

    @property
    def device_info(self):
        """One device per JK MAC, under the dongle. Balancers are NOT part of
        the battery bank device."""
        return {
            "identifiers": {(DOMAIN, f"{self._dongle_id}_cellhealth_{self._slug}")},
            "name": f"{self._dongle_id} - {'Balancer' if self._role == 'balancer' else 'JK BMS'} {self._mac}",
            "manufacturer": "JiKong",
            "model": self._model,
            "via_device": (DOMAIN, self._dongle_id),
        }

    @callback
    def _handle_coordinator_update(self) -> None:
        if self.data_key in self.coordinator.entities:
            value = self.coordinator.entities[self.data_key]
            if value is not None:
                self._state = round(value, 3) if isinstance(value, float) else value
                self.throttled_async_write_ha_state()


class QuickChargeRemainingSensor(MonitorMySolarEntity, SensorEntity):
    """Minutes left on an active quick charge boost.

    The inverter never reports remaining time; the coordinator stamps ends_at
    locally when it sees the enable bit turn on (hold delta or /setting/updated
    echo, whoever initiated the write). This entity just counts down against
    that timestamp — 0 whenever no boost is running. A 30s local tick keeps the
    countdown moving between MQTT messages.
    """

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES

    def __init__(self, sensor_info, hass, entry, bank_name, dongle_id):
        self.coordinator = entry.runtime_data
        self.sensor_info = sensor_info
        self._name = sensor_info["name"]
        self._unique_id = f"{entry.entry_id}_{dongle_id}_{sensor_info['unique_id']}".lower()
        self._dongle_id = dongle_id
        self._formatted_dongle_id = self.coordinator.get_formatted_dongle_id(dongle_id)
        self.entity_id = self.coordinator.build_entity_id("sensor", self._dongle_id, sensor_info["unique_id"])
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")
        self._unsub_tick = None

        super().__init__(self.coordinator)

    @property
    def name(self):
        return self._name

    @property
    def unique_id(self):
        return self._unique_id

    @property
    def device_info(self):
        return self.get_device_info(self._dongle_id, self._manufacturer, self.sensor_info.get("device_group"))

    def _quick_charge_state(self):
        return self.coordinator.quick_charge.get(self._dongle_id)

    @property
    def native_value(self):
        state = self._quick_charge_state()
        if not state or not state.get("active"):
            return 0
        remaining = (state["ends_at"] - dt_util.utcnow()).total_seconds()
        if remaining <= 0:
            # ends_at passed but the inverter hasn't cleared the bit yet
            # (or our estimate ran long) — pin at 0 until the off arrives.
            return 0
        return int((remaining + 59) // 60)  # ceil to whole minutes

    @property
    def extra_state_attributes(self):
        state = self._quick_charge_state()
        if not state or not state.get("active"):
            return {}
        return {
            "started_at": state["started_at"].isoformat(),
            "ends_at": state["ends_at"].isoformat(),
            "duration_minutes": state["duration"],
            "estimated": state.get("estimated", False),
        }

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self._unsub_tick = async_track_time_interval(
            self.hass, self._tick, timedelta(seconds=30)
        )

    async def async_will_remove_from_hass(self):
        if self._unsub_tick is not None:
            self._unsub_tick()
            self._unsub_tick = None
        await super().async_will_remove_from_hass()

    @callback
    def _tick(self, now):
        state = self._quick_charge_state()
        if state and state.get("active"):
            self.throttled_async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        self.throttled_async_write_ha_state()
