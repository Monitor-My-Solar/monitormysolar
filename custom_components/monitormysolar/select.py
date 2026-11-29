from homeassistant.components.select import SelectEntity
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import (
    async_track_state_change_event,
)
from homeassistant.const import (
    STATE_UNKNOWN,
)
from .const import DOMAIN, ENTITIES, LOGGER
from .coordinator import MonitorMySolarEntry
from .entity import MonitorMySolarEntity
from .inverter_clock import build_entities as build_inverter_clock_entities


def option_to_value(options, option_values, option):
    """Value to send for a chosen option.

    By default a select's options are positional (index == sent value).
    `option_values` (same length as `options`) overrides that for settings
    whose valid values are not contiguous — e.g. PV Input Mode on GEN3 ciaa.
    """
    index = options.index(option)
    if option_values:
        return option_values[index]
    return index


def value_to_option(options, option_values, value, value_mask=None):
    """Option label for an incoming value, or None when it is not one of this
    select's values. `value_mask` strips bits that belong to a different
    field packed in the same setting word before the lookup.
    """
    if isinstance(value, bool):
        value = int(value)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int):
        return None
    if value_mask is not None:
        value = value & value_mask
    if option_values:
        if value in option_values:
            return options[option_values.index(value)]
        return None
    if 0 <= value < len(options):
        return options[value]
    return None

async def async_setup_entry(hass, entry: MonitorMySolarEntry, async_add_entities):
    coordinator = entry.runtime_data
    inverter_brand = coordinator.inverter_brand
    dongle_ids = coordinator._dongle_ids
    
    brand_entities = ENTITIES.get(inverter_brand, {})
    select_config = brand_entities.get("select", {})

    entities = []
    
    # Loop through each dongle ID
    for dongle_id in dongle_ids:
        firmware_code = coordinator.get_firmware_code(dongle_id)
        
        # Only create entities if we have a firmware code
        if not firmware_code:
            LOGGER.debug(f"Skipping entity creation for {dongle_id} - no firmware code available yet")
            continue
        
        # Process selects for this dongle
        for bank_name, selects in select_config.items():
            for select in selects:
                # Group-based firmware gating (replaces exact allowed_firmware_codes).
                if not coordinator.entity_allowed_for_dongle(dongle_id, select):
                    continue

                try:
                    sensor_class_key = select.get("sensor_class", bank_name)
                    if sensor_class_key == "holdbank6":
                        entities.append(QuickChargeDurationSelect(select, hass, entry, bank_name, dongle_id))
                    else:
                        entities.append(InverterSelect(select, hass, entry, dongle_id))
                except Exception as e:
                    LOGGER.error(f"Error setting up select {select} for dongle {dongle_id}: {e}")

    # Inverter clock (dongle fw 4.5.1+): starts unavailable until the dongle answers.
    entities.extend(build_inverter_clock_entities(hass, entry, "select"))

    async_add_entities(entities, True)

class InverterSelect(MonitorMySolarEntity, SelectEntity):
    def __init__(self, entity_info, hass, entry: MonitorMySolarEntry, dongle_id):
        """Initialize the select entity."""
        LOGGER.debug(f"Initializing select with info: {entity_info} for dongle {dongle_id}")
        self.coordinator = entry.runtime_data
        self.entity_info = entity_info
        self._name = entity_info["name"]
        self._unique_id = f"{entry.entry_id}_{dongle_id}_{entity_info['unique_id']}".lower()
        self._state = None
        self._dongle_id = dongle_id
        self._formatted_dongle_id = self.coordinator.get_formatted_dongle_id(dongle_id)
        self._entity_type = entity_info["unique_id"]
        self.entity_id = self.coordinator.build_entity_id("select", self._dongle_id, self._entity_type)
        self.hass = hass
        self._options = entity_info["options"]
        # Optional non-positional register values (see option_to_value) and a
        # mask for registers that pack another field in the same word.
        self._option_values = entity_info.get("option_values")
        self._value_mask = entity_info.get("value_mask")
        self._manufacturer = entry.data.get("inverter_brand")
        self._attr_entity_registry_enabled_default = entity_info.get("entity_registry_enabled_default", True)

        super().__init__(self.coordinator)

    @property
    def name(self):
        return self._name

    @property
    def unique_id(self):
        return self._unique_id

    @property
    def current_option(self):
        return self._state

    @property
    def options(self):
        return self._options

    @property
    def device_info(self):
        return self.get_device_info(self._dongle_id, self._manufacturer, self.entity_info.get("device_group"))

    @property
    def available(self) -> bool:
        """Return if entity is available."""
        # Always return True - we'll use HomeAssistantError for conditional logic
        return self.coordinator.last_update_success

    @property
    def device_state_attributes(self) -> dict:
        """Return device state attributes."""
        attrs = {}
        availability_info = self.coordinator.get_entity_availability_info(self._dongle_id, self._entity_type)
        if not availability_info["available"] and availability_info["reason"]:
            attrs["unavailable_reason"] = availability_info["reason"]
        return attrs

    async def async_select_option(self, option):
        """Update the select option."""
        LOGGER.info(f"Setting select option for {self.entity_id} to {option}")
        
        # Check if entity should be available based on conditional settings
        availability_info = self.coordinator.get_entity_availability_info(self._dongle_id, self._entity_type)
        if not availability_info["available"] and availability_info["reason"]:
            raise HomeAssistantError(availability_info["reason"])
        
        # Store the previous state before changing
        self._previous_state = self._state
        self._state = option
        
        # Set a flag to indicate this is a user-initiated change
        self._user_initiated_change = True
        
        self.throttled_async_write_ha_state()

        bit_value = option_to_value(self._options, self._option_values, option)
        LOGGER.info(f"Setting Select value for {self.entity_id} to {option}")
        
        # Initialize smartload_number for Port Mode logic
        smartload_number = None
        
        # If this is a Port Mode change, trigger immediate availability update
        if "PortMode" in self.entity_info["unique_id"]:
            LOGGER.info(f"Port Mode changed to {option} (value: {bit_value}), triggering immediate availability update")
            # Update the Port Mode data immediately for availability logic
            if "SmartLoad1" in self.entity_info["unique_id"]:
                smartload_number = 1
            elif "SmartLoad2" in self.entity_info["unique_id"]:
                smartload_number = 2
            elif "SmartLoad3" in self.entity_info["unique_id"]:
                smartload_number = 3
            elif "SmartLoad4" in self.entity_info["unique_id"]:
                smartload_number = 4
        
        # If this is a charge/discharge control change, trigger immediate availability update
        elif self.entity_info["unique_id"] == "ubBatChgcontrol":
            LOGGER.info(f"Charge Control changed to {option}, triggering immediate availability update")
            self.coordinator.update_charge_control_setting(self._dongle_id, option)
        elif self.entity_info["unique_id"] == "ubBatDischgControl":
            LOGGER.info(f"Discharge Control changed to {option}, triggering immediate availability update")
            self.coordinator.update_discharge_control_setting(self._dongle_id, option)
        elif self.entity_info["unique_id"] == "ACChargeType":
            LOGGER.info(f"Charge Type changed to {option}, triggering immediate availability update")
            self.coordinator.update_charge_type_setting(self._dongle_id, option)
            LOGGER.info(f"Current charge type setting after update: {self.coordinator.get_charge_type_setting(self._dongle_id)}")
        
        # Handle Port Mode updates
        if smartload_number is not None:
            # Update the Port Mode data immediately
            port_modes = self.coordinator.get_port_modes(self._dongle_id)
            port_modes[f"SmartLoad{smartload_number}_PortMode"] = bit_value
            self.coordinator.update_port_modes(self._dongle_id, port_modes)
            
            # Log what entities should become available
            if bit_value == 1:  # Smart Load mode
                LOGGER.info(f"SmartLoad{smartload_number} set to Smart Load mode - SmartLoad{smartload_number} Enable switch and SOC/Volt mode select should become available")
            elif bit_value == 2:  # AC Coupled mode
                LOGGER.info(f"SmartLoad{smartload_number} set to AC Coupled mode - AC Coupled{smartload_number} Enable switch and SOC/Volt mode select should become available")
            elif bit_value == 0:  # Does Not Operate mode
                LOGGER.info(f"SmartLoad{smartload_number} set to Does Not Operate mode - all related entities should become unavailable")
        
        # If this is a SOC/Volt mode change, trigger immediate availability update
        elif "SOC_Volt" in self.entity_info["unique_id"]:
            LOGGER.info(f"SOC/Volt mode changed to {option} (value: {bit_value}), triggering immediate availability update")
            # Update the SOC/Volt mode data immediately for availability logic
            smartload_number = None
            if "SmartLoad1" in self.entity_info["unique_id"]:
                smartload_number = 1
            elif "SmartLoad2" in self.entity_info["unique_id"]:
                smartload_number = 2
            elif "SmartLoad3" in self.entity_info["unique_id"]:
                smartload_number = 3
            elif "SmartLoad4" in self.entity_info["unique_id"]:
                smartload_number = 4
            
            if smartload_number is not None:
                # Update the SOC/Volt mode data immediately
                soc_volt_bits = self.coordinator.get_smart_soc_volt_bits(self._dongle_id)
                soc_volt_bits[f"SmartLoad{smartload_number}_SOC_Volt"] = bit_value == 1  # True for SOC/Volt, False for Time
                self.coordinator.update_smart_soc_volt_bits(self._dongle_id, soc_volt_bits)
                
                # Log what entities should become available
                if bit_value == 1:  # SOC/Volt mode
                    LOGGER.info(f"SmartLoad{smartload_number} set to SOC/Volt mode - SOC/Volt entities should become available, Time entities should become unavailable")
                elif bit_value == 0:  # Time mode
                    LOGGER.info(f"SmartLoad{smartload_number} set to Time mode - Time entities should become available, SOC/Volt entities should become unavailable")
        
        await self.coordinator.mqtt_handler.send_update(
            self._dongle_id,
            self.entity_info["unique_id"],
            bit_value,
            self,
        )

    def revert_state(self):
        """Revert to the previous state."""
        if hasattr(self, '_previous_state') and self._previous_state is not None:
            LOGGER.info(f"Reverting state for {self.entity_id} from {self._state} to {self._previous_state}")
            self._state = self._previous_state
            # Clear the user-initiated flag since we're reverting
            if hasattr(self, '_user_initiated_change'):
                self._user_initiated_change = False
            self.throttled_async_write_ha_state()
        else:
            LOGGER.warning(f"No previous state to revert to for {self.entity_id}")

    def confirm_option(self):
        """Commit the option the user just sent, after the dongle replied success.

        The dongle's `success` reply is authoritative: the value we sent IS the
        value now. We keep `_state` on the sent option and mirror it into the
        coordinator as the option INDEX (the same int representation a /hold
        register carries), so a later coordinator refresh re-derives the same
        option instead of a stale/out-of-range value that renders as 'unknown'.
        The user_initiated guard stays UP so no in-flight stale payload can
        clobber the confirmed value.
        """
        option = getattr(self, "_state", None)
        if option not in self._options:
            LOGGER.warning(f"Select {self.entity_id}: confirm_option got non-option {option!r}; ignoring")
            return
        index = option_to_value(self._options, self._option_values, option)
        # Mirror as int so _handle_coordinator_update decodes it back to the option.
        self.coordinator.entities[self.data_key] = index
        LOGGER.debug(f"Select {self.entity_id}: confirmed option {option!r} (value {index})")
        self.throttled_async_write_ha_state()

    def clear_user_initiated_flag(self):
        """Deprecated: retained for compatibility.

        We no longer drop the user_initiated guard on the success reply — the
        dongle's echo of the register (or a matching coordinator value) clears
        it in _handle_coordinator_update once the two agree. Clearing it here
        opened a window where a stale in-flight payload reverted the entity.
        """
        return

    @callback
    def _handle_coordinator_update(self) -> None:
        """Update sensor with latest data from coordinator."""

        # This method is called by your DataUpdateCoordinator when a successful update runs.
        if self.data_key in self.coordinator.entities:
            value = self.coordinator.entities[self.data_key]
            if value is not None:
                # Handle different value types for different select types
                if "SOC_Volt" in self.entity_info["unique_id"]:
                    # For SOC/Volt mode selects, value might be boolean (True/False) or int (0/1)
                    if isinstance(value, bool):
                        new_state = "SOC/Volt" if value else "Time"
                    elif isinstance(value, int):
                        new_state = self._options[value] if value < len(self._options) else value
                    else:
                        new_state = value
                else:
                    # For other selects (like Port Mode), value is typically int
                    mapped = value_to_option(self._options, self._option_values, value, self._value_mask)
                    if mapped is not None:
                        new_state = mapped
                    elif value in self._options:
                        # Already an option label (e.g. mirrored back as a string).
                        new_state = value
                    else:
                        # Unknown/out-of-range value: don't render as-is (that shows
                        # 'unknown' in HA). Keep our current option instead.
                        LOGGER.debug(
                            f"Select {self.entity_id}: coordinator value {value!r} is not a valid "
                            f"option/index; keeping current state {self._state!r}"
                        )
                        return
                
                # Debug logging to see what's happening
                # LOGGER.info(f"Select {self.entity_id}: Coordinator update - current state: {self._state}, coordinator value: {value}, new state: {new_state}, user_initiated: {getattr(self, '_user_initiated_change', False)}")
                
                # If this is a user-initiated change, don't override it with coordinator data
                # unless the coordinator data matches what the user selected
                if hasattr(self, '_user_initiated_change') and self._user_initiated_change:
                    if new_state == self._state:
                        # Coordinator data matches user selection, clear the flag
                        LOGGER.debug(f"Select {self.entity_id}: Coordinator data matches user selection, clearing user_initiated flag")
                        self._user_initiated_change = False
                    else:
                        # Coordinator data doesn't match, this might be stale data
                        LOGGER.warning(f"Select {self.entity_id}: Ignoring coordinator update during user-initiated change (coordinator: {new_state}, user: {self._state})")
                        return
                
                # Only update if the state actually changed to prevent unnecessary updates
                if new_state != self._state:
                    # Only log if this isn't the initial state setup (when _state was None)
                    if self._state is not None:
                        LOGGER.info(f"Select {self.entity_id}: Updating state from {self._state} to {new_state} (coordinator value: {value})")
                    else:
                        LOGGER.debug(f"Select {self.entity_id}: Initializing state to {new_state} (coordinator value: {value})")
                    self._state = new_state
                    # Schedule state update on the main thread
                    self.hass.loop.call_soon_threadsafe(self.throttled_async_write_ha_state)
                else:
                    # LOGGER.debug(f"Select {self.entity_id}: No state change needed (already {self._state})")
                    pass


class QuickChargeDurationSelect(MonitorMySolarEntity, SelectEntity):
    def __init__(self, entity_info, hass, entry, bank_name, dongle_id):
        """Initialize the select entity."""
        self.coordinator = entry.runtime_data
        self.entity_info = entity_info
        self._attr_name = entity_info["name"]
        self._attr_unique_id = f"{entry.entry_id}_{dongle_id}_{entity_info['unique_id']}".lower()
        self._attr_options = entity_info["options"]
        self._attr_current_option = self._attr_options[0]  # Default to first option
        self._dongle_id = dongle_id
        self._formatted_dongle_id = self.coordinator.get_formatted_dongle_id(dongle_id)
        self._entity_type = entity_info["unique_id"]
        self.entity_id = self.coordinator.build_entity_id("select", self._dongle_id, self._entity_type)
        self.hass = hass
        self._manufacturer = entry.data.get("inverter_brand")
        self._additional_payload = entity_info.get("additional_payload")

        super().__init__(self.coordinator)
        
    @property
    def name(self):
        return self._attr_name

    @property
    def device_info(self):
        return self.get_device_info(self._dongle_id, self._manufacturer, self.entity_info.get("device_group"))

    async def async_select_option(self, option: str) -> None:
        """Change the selected option.

        Written as a named setting; the dongle firmware owns the mapping to
        the actual register. The inverter only accepts the duration while a
        boost is enabled, so when idle the choice is stored locally and the
        Quick Charge Start switch writes it right after the enable.
        """
        try:
            minutes = int(float(option))
        except (TypeError, ValueError):
            LOGGER.error(f"Quick charge duration not numeric: {option!r}")
            return
        # Firmware rule: the duration is only writable WHILE a boost is
        # enabled (writing it first is rejected as illegal data value). While
        # a boost runs, write it now (re-times the countdown); when idle, just
        # remember the choice — the Quick Charge Start switch writes it right
        # after the enable.
        state = self.coordinator.quick_charge.get(self._dongle_id)
        if state and state.get("active"):
            mqtt_handler = self.coordinator.mqtt_handler
            if mqtt_handler is None:
                LOGGER.error("MQTT Handler is not initialized")
                return
            setting_name = self.entity_info.get("mqtt_setting_name", self._entity_type)
            success = await mqtt_handler.send_update(self._dongle_id, setting_name, minutes, self)
            if not success:
                return  # dongle didn't confirm — leave state untouched
        else:
            LOGGER.debug(
                f"Quick charge idle — duration {minutes} min stored, written at next start"
            )
        self.coordinator.quick_charge_duration_pref[self._dongle_id] = minutes
        self._attr_current_option = option
        # Mirror into coordinator data so the quick-charge tracker uses the
        # new duration immediately (the echo/hold delta will confirm it).
        self.coordinator.entities[self.data_key] = option
        self.throttled_async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Update sensor with latest data from coordinator."""

        # This method is called by your DataUpdateCoordinator when a successful update runs.
        if self.data_key in self.coordinator.entities:
            value = self.coordinator.entities[self.data_key]
            if value is not None:
                if value in self._attr_options:
                    self._attr_current_option = value
                    self.throttled_async_write_ha_state()