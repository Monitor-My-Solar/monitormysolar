from homeassistant.components.number import NumberEntity
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
import json
import asyncio
from homeassistant.helpers.event import (
    async_track_state_change_event,
    Event,
)
from homeassistant.const import (
    STATE_UNKNOWN,
)
from typing import Dict, List, Optional
from .const import DOMAIN, ENTITIES, LOGGER, CONF_USE_INPUT_BOX, DEFAULT_USE_INPUT_BOX, fw_code_get
from .coordinator import MonitorMySolarEntry
from .entity import MonitorMySolarEntity

async def async_setup_entry(hass, entry: MonitorMySolarEntry, async_add_entities):
    coordinator = entry.runtime_data
    inverter_brand = coordinator.inverter_brand
    dongle_ids = coordinator._dongle_ids
    
    brand_entities = ENTITIES.get(inverter_brand, {})
    number_config = brand_entities.get("number", {})

    entities = []
    
    # Loop through each dongle ID
    for dongle_id in dongle_ids:
        firmware_code = coordinator.get_firmware_code(dongle_id)
        
        # Only create entities if we have a firmware code
        if not firmware_code:
            LOGGER.debug(f"Skipping entity creation for {dongle_id} - no firmware code available yet")
            continue
        
        # Process numbers for this dongle
        for bank_name, numbers in number_config.items():
            # Skip combined numbers for individual dongles
            if bank_name == "combined":
                continue
                
            for number in numbers:
                # Group-based firmware gating (replaces exact allowed_firmware_codes).
                if not coordinator.entity_allowed_for_dongle(dongle_id, number):
                    continue

                try:
                    entities.append(
                        InverterNumber(number, hass, entry, bank_name, dongle_id)
                    )
                except Exception as e:
                    LOGGER.error(f"Error setting up number {number} for dongle {dongle_id}: {e}")
                    
    # Create combined numbers if we have multiple dongles
    if len(dongle_ids) > 1:
        LOGGER.info(f"Creating combined number entities for {len(dongle_ids)} dongles")
        combined_numbers = coordinator.get_combined_entities_for_setup_type("number")
        for number in combined_numbers:
            try:
                # Get the appropriate dongle IDs based on the dongle_filter
                dongle_filter = number.get("dongle_filter")
                if dongle_filter:
                    filtered_dongle_ids = coordinator.get_dongles_by_filter(dongle_filter)
                    if not filtered_dongle_ids:
                        LOGGER.debug(f"Skipping combined number {number['name']} - no dongles match filter {dongle_filter}")
                        continue
                else:
                    filtered_dongle_ids = dongle_ids
                
                entities.append(
                    CombinedNumber(number, hass, entry, filtered_dongle_ids)
                )
            except Exception as e:
                LOGGER.error(f"Error setting up combined number {number}: {e}")

    async_add_entities(entities, True)

class InverterNumber(MonitorMySolarEntity, NumberEntity):
    def __init__(self, entity_info, hass, entry: MonitorMySolarEntry, bank_name, dongle_id):
        """Initialize the number."""
        self.coordinator = entry.runtime_data
        self.entity_info = entity_info
        self._attr_name = entity_info["name"]
        self._attr_unique_id = f"{entry.entry_id}_{dongle_id}_{entity_info['unique_id']}".lower()
        self._attr_native_value = None
        self._dongle_id = dongle_id
        self._formatted_dongle_id = self.coordinator.get_formatted_dongle_id(dongle_id)
        self._entity_type = entity_info["unique_id"]
        self._bank_name = bank_name
        self.entity_id = self.coordinator.build_entity_id("number", self._dongle_id, self._entity_type)
        self.hass = hass

        # Get firmware-specific max value if available
        firmware_code = self.coordinator.get_firmware_code(dongle_id)
        firmware_max_values = entity_info.get("firmware_max_values", {})

        self._attr_native_min_value = entity_info.get("min", None)
        self._attr_native_max_value = fw_code_get(firmware_max_values, firmware_code, entity_info.get("max", None))
        # Check if user prefers input box over slider
        use_input_box = entry.data.get(CONF_USE_INPUT_BOX, DEFAULT_USE_INPUT_BOX)
        if use_input_box:
            self._attr_mode = "box"
        else:
            self._attr_mode = entity_info.get("mode", "auto")
        self._attr_native_step = entity_info.get("step", None)
        self._attr_native_unit_of_measurement = entity_info.get("unit", None)
        self._attr_device_class = entity_info.get("class", None)
        self._manufacturer = entry.data.get("inverter_brand")
        self._mqtt_multiplier = entity_info.get("mqtt_multiplier", 1)
        # Two-way display scale: some registers arrive RAW and are 10x the real
        # engineering value (e.g. the dongle sends 80 for 8.0 kW). Unlike
        # mqtt_multiplier (send-only, for registers that already arrive pre-scaled),
        # display_scale divides on display AND multiplies on send.
        self._display_scale = entity_info.get("display_scale", 1)
        self._user_initiated_change = False
        self._attr_entity_registry_enabled_default = entity_info.get("entity_registry_enabled_default", True)

        super().__init__(self.coordinator)

    @property
    def available(self) -> bool:
        """Return if entity is available."""
        # Dongle-firmware features: only once the dongle reports a build that has them.
        min_fw = self.entity_info.get("min_dongle_fw")
        if min_fw and self.coordinator.dongle_fw_at_least(self._dongle_id, min_fw) is False:
            return False
        # Inverter-firmware features (FlexBOSS period 2/3 parameters): unavailable until the
        # inverter's version sensors are known AND new enough — a write below the gate would
        # land in a block the inverter ignores.
        min_inv = self.entity_info.get("min_inverter_fw")
        if min_inv and self.coordinator.inverter_fw_at_least(self._dongle_id, min_inv) is not True:
            return False
        # Otherwise follow the coordinator - conditional logic raises HomeAssistantError on write
        return self.coordinator.last_update_success

    @property
    def device_state_attributes(self) -> dict:
        """Return device state attributes."""
        attrs = {}
        availability_info = self.coordinator.get_entity_availability_info(self._dongle_id, self._entity_type)
        if not availability_info["available"] and availability_info["reason"]:
            attrs["unavailable_reason"] = availability_info["reason"]
        return attrs


    @property
    def name(self):
        return self._attr_name

    async def async_set_native_value(self, value):
        """Set the number value."""
        LOGGER.debug(f"Setting value of number {self.entity_id} to {value}")

        # Check if entity should be available based on conditional settings
        availability_info = self.coordinator.get_entity_availability_info(self._dongle_id, self._entity_type)
        if not availability_info["available"] and availability_info["reason"]:
            raise HomeAssistantError(availability_info["reason"])

        mqtt_handler = self.coordinator.mqtt_handler
        if mqtt_handler is None:
            raise HomeAssistantError("MQTT Handler is not initialized")

        # Save old value in case we need to revert
        old_value = self._attr_native_value

        # `value` is the displayed/engineering value (e.g. 8.0 kW). The raw register
        # value the dongle uses is value * display_scale (e.g. 80). The coordinator
        # stores raw values (that's what the dongle reports back), so store raw there
        # while showing the divided value in the UI.
        raw_value = value * self._display_scale if self._display_scale != 1 else value

        # Set the new value optimistically for immediate UI feedback
        self._attr_native_value = value
        self._user_initiated_change = True
        # Update coordinator's stored value so it doesn't overwrite us
        self.coordinator.entities[self.data_key] = raw_value
        self.throttled_async_write_ha_state()

        # Apply multiplier for registers that need integer values (e.g. 46.1V -> 461).
        # display_scale-scaled registers send the raw integer value.
        mqtt_value = int(value * self._mqtt_multiplier) if self._mqtt_multiplier > 1 else raw_value
        if self._display_scale != 1:
            mqtt_value = int(raw_value)

        # Send the update via MQTT and wait for response
        success = await mqtt_handler.send_update(
            self._dongle_id,
            self.entity_info["unique_id"],
            mqtt_value,
            self,
        )

        # If MQTT update failed, revert both UI and coordinator
        if not success:
            LOGGER.error(f"Failed to update {self.entity_id} to {value}, reverting to {old_value}")
            self._user_initiated_change = False
            self._attr_native_value = old_value
            # Coordinator holds raw values, so restore the raw form of old_value.
            old_raw = old_value * self._display_scale if (self._display_scale != 1 and old_value is not None) else old_value
            self.coordinator.entities[self.data_key] = old_raw
            self.throttled_async_write_ha_state()
            raise HomeAssistantError(f"Failed to update {self.entity_id} - no response from inverter")

    def clear_user_initiated_flag(self):
        """Clear the user-initiated change flag when MQTT response is successful."""
        LOGGER.debug(f"Number {self.entity_id}: Clearing user_initiated flag after successful MQTT response")
        self._user_initiated_change = False

    @callback
    def _handle_coordinator_update(self) -> None:
        """Update sensor with latest data from coordinator."""
        if self.data_key in self.coordinator.entities:
            raw = self.coordinator.entities[self.data_key]
            if raw is not None:
                # Coordinator holds the raw register value; divide to the displayed
                # engineering value (e.g. 80 -> 8.0 kW).
                value = raw / self._display_scale if self._display_scale != 1 else raw
                # If this is a user-initiated change, don't override with stale coordinator data
                if self._user_initiated_change:
                    if value == self._attr_native_value:
                        LOGGER.debug(f"Number {self.entity_id}: Coordinator data matches user selection, clearing user_initiated flag")
                        self._user_initiated_change = False
                    else:
                        LOGGER.debug(f"Number {self.entity_id}: Ignoring coordinator update during user-initiated change (coordinator: {value}, user: {self._attr_native_value})")
                        return
                self._attr_native_value = value
                self.hass.loop.call_soon_threadsafe(self.throttled_async_write_ha_state)

    @property
    def device_info(self):
        return self.get_device_info(self._dongle_id, self._manufacturer, self.entity_info.get("device_group"))

class CombinedNumber(MonitorMySolarEntity, NumberEntity):
    """Number entity that controls multiple dongles at once."""
    
    def __init__(self, entity_info, hass, entry: MonitorMySolarEntry, dongle_ids):
        """Initialize the combined number."""
        self.coordinator = entry.runtime_data
        self.entity_info = entity_info
        self._name = entity_info["name"]
        self._unique_id = f"{entry.entry_id}_{entity_info['unique_id']}".lower()
        self._attr_native_value = None
        self._dongle_ids = dongle_ids
        self._virtual_id = "combined_parallel"
        self._formatted_dongle_id = "combined"
        self._entity_type = entity_info["unique_id"]
        self._source_entity = entity_info.get("source_entity", "")
        # Remove 'combined_' prefix from unique_id for entity_id
        entity_suffix = self._entity_type.lower().replace("combined_", "", 1)
        self.entity_id = self.coordinator.build_entity_id("number", self._dongle_id, entity_suffix)
        self.hass = hass
        self._attr_native_min_value = entity_info.get("min", None)
        self._attr_native_max_value = entity_info.get("max", None)
        # Check if user prefers input box over slider
        use_input_box = entry.data.get(CONF_USE_INPUT_BOX, DEFAULT_USE_INPUT_BOX)
        if use_input_box:
            self._attr_mode = "box"
        else:
            self._attr_mode = entity_info.get("mode", "auto")
        self._attr_native_unit_of_measurement = entity_info.get("unit", None)
        self._attr_device_class = entity_info.get("class", None)
        self._manufacturer = entry.data.get("inverter_brand")
        self._previous_value = self._attr_native_value  # Track the previous value for revert

        # Track source entities that we need to monitor
        self._tracked_entities = []
        self._source_values = {}
        for dongle_id in dongle_ids:
            source_entity_id = self.coordinator.build_entity_id("number", dongle_id, self._source_entity)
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
        @callback
        def async_state_changed_listener(event: Event) -> None:
            """Handle entity state changes."""
            # Handle generic Event data structure
            if not hasattr(event, 'data'):
                return
                
            new_state = event.data.get("new_state")
            if new_state is None:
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
        """Update the combined state based on source entities.

        Takes the average of all current values.
        """
        # Filter out None values
        values = [v for v in self._source_values.values() if v is not None]

        if not values:
            LOGGER.debug(f"No values available for combined number {self._name}")
            return

        # Take the average for the display state
        avg_value = sum(values) / len(values)

        if avg_value != self._attr_native_value:
            self._attr_native_value = avg_value
            self.throttled_async_write_ha_state()
        
    @property
    def name(self):
        return self._name
        
    @property
    def unique_id(self):
        return self._unique_id
        
    @property
    def available(self):
        # At least one source value should be available
        return any(v is not None for v in self._source_values.values())
        
    @property
    def extra_state_attributes(self):
        """Return extra attributes about the number."""
        return {
            "source_entities": self._tracked_entities,
            "source_values": {k: v for k, v in self._source_values.items() if v is not None}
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
        
    async def async_set_native_value(self, value):
        """Set the value on all dongles."""
        mqtt_handler = self.coordinator.mqtt_handler
        if mqtt_handler is None:
            raise HomeAssistantError("MQTT Handler is not initialized")

        # Save old value in case we need to revert
        old_value = self._attr_native_value

        # Set the new value optimistically for immediate UI feedback
        self._attr_native_value = value
        # Update all source values to prevent them from overwriting us
        for entity_id in self._source_values.keys():
            self._source_values[entity_id] = value
        self.throttled_async_write_ha_state()

        LOGGER.info(f"Setting Combined Number value for {self.entity_id} to {value} across {len(self._dongle_ids)} dongles")
        success = await mqtt_handler.send_update_to_multiple_dongles(
            self._dongle_ids, self._source_entity, value, self
        )

        # If MQTT update failed, revert and raise error
        if not success:
            LOGGER.error(f"Failed to update {self.entity_id} to {value}, reverting to {old_value}")
            self._attr_native_value = old_value
            # Revert source values - they'll update from coordinator naturally
            for entity_id in self._source_values.keys():
                state = self.hass.states.get(entity_id)
                if state:
                    try:
                        self._source_values[entity_id] = float(state.state)
                    except (ValueError, TypeError):
                        pass
            self.throttled_async_write_ha_state()
            raise HomeAssistantError(f"Failed to update {self.entity_id} - no response from inverter")
    
    @property
    def extra_state_attributes(self):
        """Return extra attributes about the combined number."""
        # Format the dongle values for display
        dongle_values = {}
        for entity_id, value in self._source_values.items():
            # Extract dongle ID from entity_id
            parts = entity_id.split('.')[-1].split('_')
            if len(parts) >= 6:  # dongle_XX_XX_XX_XX_XX + setting name
                dongle_id = '_'.join(parts[:6]).replace('_', ':')
                dongle_values[f"{dongle_id}"] = str(value) if value is not None else "unknown"
        
        return {
            **dongle_values,
            "source_entities": self._tracked_entities,
            "operation": "average"
        }
    
    async def _initialize_state(self):
        """Initialize the state based on current source entity states."""
        await asyncio.sleep(2)  # Give entities time to load
        
        for entity_id in self._tracked_entities:
            state = self.hass.states.get(entity_id)
            if state:
                try:
                    value = float(state.state)
                    self._source_values[entity_id] = value
                except (ValueError, TypeError):
                    LOGGER.debug(f"Could not parse state for {entity_id}: {state.state}")
        
        await self._update_combined_state()
    
    @callback
    def _handle_coordinator_update(self) -> None:
        """Override to prevent looking for combined entity in coordinator."""
        # Combined entities don't receive direct MQTT updates
        # They only update based on their source entities
        pass