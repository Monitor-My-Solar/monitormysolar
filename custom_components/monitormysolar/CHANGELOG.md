# Changelog
## Unreleased

#### Fixed: voltages set in the EG4 app were refused
- **AC Charge Start (Voltage) goes up to 57 V.** The old maximum was 52 V, so a unit set to 53 or 54 V in the inverter maker's app showed a value Home Assistant would not let you set again.
- **12K / FlexBOSS units (FAAB): the *Period 2* and *Period 3* voltages take 40 to 57 V.**

#### Added: FlexBOSS time periods 2 and 3 have their own settings
- **12K / FlexBOSS units (FAAB) on inverter firmware 2A2B or newer get 22 new number entities**, one per value for *Period 2* and *Period 3*: AC Charge Rate (kW), AC Charge Start SOC, AC Charge Stop SOC, AC Charge Start / End (Voltage), Charge First Rate (kW), Charge First Stop SOC, Charge First End (Voltage), Force Discharge Power Rate (kW), Force Discharge SOC Limit and Stop Discharge (Voltage). On that firmware the inverter no longer uses the un-numbered values for the second and third time windows (an integrator found window 2 charging to its own 20 / 100 % thresholds while the entities showed something else). Period 1 keeps the existing entities. The dongle offers these from firmware 4.6.1 (builds 110 S3 / 87 C6).
- **They stay unavailable until the inverter reports a new enough firmware.** The gate reads the *Com Version* and *Control Version* sensors (at least 42 and 43). Older FAAB firmware reads the whole block as 0, so writing to it would do nothing; the entities say so instead.
- Settings list regenerated from the Monitor My Solar catalogue: AC-coupled units (BAAA / BAAB) are listed with *AC Charge Start SOC* again (the inverter has it and enforces Start < Stop).

#### Changed
- **Three-phase GBaA units no longer get *EPS Voltage*.** The inverter maker's app has no EPS voltage setting on that model.

#### Fixed: settings stayed unknown for 5+ minutes after every restart (#116)
- **Settings entities fill in about 30 seconds after a restart again.** Once the integration had remembered your inverter's firmware code, every restart hit an internal error (`'MonitorMySolar' object has no attribute '_create_entities_for_all_dongles'`). Start-up stopped half way, live data was held back, and settings such as *AC Charge Stop SOC* stayed unknown until a safety timer opened things up minutes later. Battery-control tools such as Predbat could not act on the inverter in that time.
- **The firmware code is now remembered properly.** It was usually not saved at all, and a changed code was never saved. That is why some installs saw the delay on every restart and others never did.

#### Fixed since 4.0.9.0 Beta
- **No setting disappears unless it genuinely does not apply to your inverter.** 4.0.9.0 removed settings that a model did not have in the per-model list, including some that model really has. The per-model list now only adds settings. Everything your inverter had in 4.0.8.3 comes back, except:
  - *Lead acid Charge Rate (A)* and *Lead Acid Discharge Rate (A)*, on every Lux model. They never showed a value, because the dongle reports these limits as *Charge Current DC(A)* and *Discharge Current DC(A) Lead Acid*. Those two entities carry the values and are now on every model, including 1-phase hybrids (A***) and AC-coupled units (B***), where 4.0.9.0 had dropped them.
  - *Fast Zero Export* and *Grid Peak Shaving Enable* on off-grid units (SNA / 6000XP / 12000XP): an off-grid inverter has no grid export or grid peak shaving.
  - *Eco Mode* on 12K / 8–10K / Gen 1 / Gen3 / GEN 6K units. Battery ECO is an off-grid function: no Lux or EG4 app shows it on a hybrid. It stays on off-grid units.
- **Green Mode is called *Go To Off-Grid* on hybrids.** It is the same switch, but it does a different job depending on the model. On off-grid units it switches the backup output off when the load stays very low (about 60 W for 10 minutes), and it keeps the name *Green Mode* there. On 12K / 8–10K / Gen 1 / Gen3 / GEN 6K / three-phase units, the inverter maker's app calls it *Go to off-grid*: absolute zero export, the battery powers the house first and the grid does not help with loads. Only the name shown changes; the entity id, history and automations stay the same.
- **Settings back from 4.0.8.3:**
  - 12K / 8–10K / Gen units: *Green Mode* (now *Go To Off-Grid*, see above), *Battery Shared*, *System Discharge Power Rate*.
  - Gen 1 units (H***): *Generator Charge Start / End Voltage*.
  - Gen3 (ciaa): the *AC First* times, *Seamless off-grid switching*, *Charge Last*, *Micro Grid*.
  - 1-phase hybrids and AC-coupled units: *Stop Discharge (Voltage)*, *On Grid Battery Voltage Cut off*, *Take Load Together*. AC-coupled units also get back *AC Charge Start SOC*, *Battery Discharge Start Point (W)* and *PV Grid Off*.
  - Off-grid units: *AC Charge Rate*, *AC Couple* thresholds, *EPS*, *Ground neutral detection*, *Force Discharge Power Rate*, *Smart Load On / Off SOC*, *Charge Last*, *Micro Grid*, *CT Offset*, *Stop Discharge (Voltage)*, *Battery Discharge Start Point (W)*, and on some models *Discharge Control* and *Charge Priority*.
- **New, where your model has them** (checked against the inverter maker's app and web portal):
  - *Battery Shared* on 12K / 8–10K / Gen / three-phase units, now for end users too.
  - *Charge Power Rate (%)* on 12K / 8–10K / Gen units.
  - *Discharge Resume SOC / Voltage* on 12K / 8–10K / Gen / three-phase and off-grid units (was Gen3 only).
  - *Generator cool-down time* and the two *Gen Time* windows on off-grid and 12K units (was Gen3 only).
  - *Smart Load On / Off Voltage* next to the SOC pair, and the smart-load SOC pair on off-grid units.
  - *Equalization interval / duration* on Gen3.
  - *AC Couple End SOC / Voltage* on the US off-grid units.
  - *Smart Load Grid Always On* (keeps the smart-load output powered while the grid is up) on 12K / 8–10K / Gen / three-phase and off-grid units. *Smart Load Enable* and *Start PV Power (Smart Load)* are now on three-phase units too.
  - *Export PV Only* (export only ever comes from solar, never from the battery) on 12K / 8–10K / Gen / three-phase units.
  - *Go To Off-Grid* on three-phase units.
  - *CT Direction Reversed* (for a grid CT clamp fitted the wrong way round) on every model except the EU off-grid SNA.
  - *PV Arc Protection* on 12K / 8–10K / Gen 1 / Gen3 and the US off-grid units; *RSD Disable* now also on 1-phase hybrids and the US off-grid units.
  - These were checked against the inverter maker's app and EG4's newer app, which carries a full settings list per model.
- **Not added after all:** *Wind Turbine Mode*, the *SOC calibration curve*, *Export Lock Power*, and on most models *Gen Charge By*. The inverter maker's app and web portal do not offer them on those models.

#### Settings per inverter model (from the Monitor My Solar catalogue)
- **Each inverter model now gets exactly the settings it has.** The integration used to pick settings by the first letter of the firmware code (six broad groups). It now follows the per-model list the Monitor My Solar dashboard uses, which mirrors the inverter maker's own app: for example an off-grid unit no longer shows AC-couple thresholds, EPS or peak shaving it does not have. Firmware codes the list does not know keep the old group rules. Grid-code / grid-protection parameters and machine identity settings are never offered. Entities that disappear for your model show as *no longer provided*; remove them from the entity list.
- **New settings** where a model has them: AC Charge End SOC, EPS Voltage and EPS Frequency (option lists per model), PV Input Mode on every model (per-model option lists; was Gen3 only), Charge Power Rate (%) on 1-phase hybrids and AC-coupled units, Grid Peak Shaving power / SOC / voltage and the two peak-shaving windows, Gen Charge By, generator time windows and cool-down (Gen3), battery-low SOC / voltage thresholds and their recovery values, battery-to-grid transfer thresholds, equalization interval / duration, lead-acid capacity, the SOC calibration curve, export lock power, wind-turbine (DC3) mode, buzzer, on-grid working mode, PV CT sample ratio and Parallel Data Sync.
- Three of the new entities are **disabled by default** (enable them in the entity settings after a test write): *SOC Calibration Voltage 1 / 2* and *Generator Cool-Down Time*. The dongle firmware has paper-checked their write scaling but never written them from a dongle. Equalization Voltage and PV Start-Up Voltage are deliberately not offered yet: dongle firmware up to 4.6.0 writes them in a different scale than Home Assistant sends. Dongle firmware 4.6.1 fixes that; a later release offers both, gated on that build.
- Three-phase units get the kW AC-charge / force-discharge / export power settings; AC-coupled units get the percent versions. *Export Power (%)* on legacy units is now 0–100 % (was labelled % but ranged 0–200 W).
- Selects accept whole-number floats from the dongle (`60.0` → "60 Hz").

#### What changes for your inverter (settings entities only; sensors are untouched)
Compared with 4.0.8.3. Removed entities show as *no longer provided* in Home Assistant and can be deleted from the entity list; nothing is written to the inverter by this update. Users on the production release (4.0.7.2) are not affected until the next production release.
- **1-phase hybrids (A*** e.g. AAAA / AAAB)**: 121 → 131 settings.
  - Removed (5): *Lead acid Charge Rate (A)*, *Lead Acid Discharge Rate (A)* (these never had a value: the dongle reports the same limits as *Charge Current DC(A)* / *Discharge Current DC(A) Lead Acid*, which stay), *Stop Dischage (Voltage)*, *On Grid Battery Voltage Cut off*, *Take Load Together*.
  - Added (15): *Battery Low Recovery SOC (%)*, *Battery Low Recovery Voltage (V)*, *Battery to Grid Transfer SOC (%)*, *Battery to Grid Transfer Voltage (V)*, *System Charge SOC Limit %*, *System Charge Volt limit (v)*, *Charge Power Rate (%)*, *EPS Frequency*, *Lead-Acid Capacity (Ah)*, *PV Input Mode*, *SOC Calibration Voltage 1 (V)*, *SOC Calibration Voltage 2 (V)*, *Battery Inner Resistance (mOhm)*, *SOC Calibration SOC 1 (%)*, *SOC Calibration SOC 2 (%)*.
- **AC-coupled units (B***)**: 111 → 132 settings.
  - Removed (8): *AC Charge Start SOC*, *Lead acid Charge Rate (A)*, *Lead Acid Discharge Rate (A)* (never had a value; *Charge Current DC(A)* / *Discharge Current DC(A) Lead Acid* stay), *Stop Dischage (Voltage)*, *On Grid Battery Voltage Cut off*, *Battery Discharge Start Point (W)*, *Take Load Together*, *PV Grid Off*.
  - Added (29): *AC Charge Rate*, *Battery Low Recovery SOC (%)*, *Battery Low Recovery Voltage (V)*, *Battery to Grid Transfer SOC (%)*, *Battery to Grid Transfer Voltage (V)*, *System Charge SOC Limit %*, *System Charge Volt limit (v)*, *Charge Power Rate (%)*, *Charge Priority End*, *Charge Priority End1*, *Charge Priority End2*, *Charge First Rate*, *Charge First Stop SOC*, *Charge Priority Start*, *Charge Priority Start1*, *Charge Priority Start2*, *EPS Frequency*, *EPS Voltage*, *Equalization Interval (days)*, *Force Discharge Power Rate*, *Lead-Acid Capacity (Ah)*, *Export Power*, *PV CT Sample Ratio*, *PV Input Mode*, *SOC Calibration Voltage 1 (V)*, *SOC Calibration Voltage 2 (V)*, *Battery Inner Resistance (mOhm)*, *SOC Calibration SOC 1 (%)*, *SOC Calibration SOC 2 (%)*.
- **12K / 8–10K hybrids (E***, F***, AC**)**: 149 → 170 settings.
  - Removed (6): *Lead acid Charge Rate (A)*, *System Discharge Power Rate*, *Lead Acid Discharge Rate (A)*, *Eco Mode*, *Green Mode*, *Battery Shared*.
  - Added (27): *AC Charge End (SOC %)*, *Battery Low Recovery SOC (%)*, *Battery Low Recovery Voltage (V)*, *Battery to Grid Transfer SOC (%)*, *Battery to Grid Transfer Voltage (V)*, *Wind Turbine Mode (DC3)*, *EPS Frequency*, *EPS Voltage*, *Gen Charge By*, *Grid Peak Shaving Power 1 (kW)*, *Grid Peak Shaving Power 2 (kW)*, *Grid Peak Shaving SOC 1 (%)*, *Grid Peak Shaving SOC 2 (%)*, *Grid Peak Shaving Voltage 1 (V)*, *Grid Peak Shaving Voltage 2 (V)*, *Lead-Acid Capacity (Ah)*, *PV Input Mode*, *Peak Shaving 1 End*, *Peak Shaving 2 End*, *Peak Shaving 1 Start*, *Peak Shaving 2 Start*, *SOC Calibration Voltage 1 (V)*, *SOC Calibration Voltage 2 (V)*, *Battery Inner Resistance (mOhm)*, *SOC Calibration SOC 1 (%)*, *SOC Calibration SOC 2 (%)*, *Export Lock Power (kW)*.
- **Gen 1 7–10K (H***)**: 149 → 168 settings.
  - Removed (8): *Lead acid Charge Rate (A)*, *System Discharge Power Rate*, *Lead Acid Discharge Rate (A)*, *Eco Mode*, *Generator Charge End Voltage*, *Generator Charge Start Voltage*, *Green Mode*, *Battery Shared*.
  - Added (27): *AC Charge End (SOC %)*, *Battery Low Recovery SOC (%)*, *Battery Low Recovery Voltage (V)*, *Battery to Grid Transfer SOC (%)*, *Battery to Grid Transfer Voltage (V)*, *Wind Turbine Mode (DC3)*, *EPS Frequency*, *EPS Voltage*, *Gen Charge By*, *Grid Peak Shaving Power 1 (kW)*, *Grid Peak Shaving Power 2 (kW)*, *Grid Peak Shaving SOC 1 (%)*, *Grid Peak Shaving SOC 2 (%)*, *Grid Peak Shaving Voltage 1 (V)*, *Grid Peak Shaving Voltage 2 (V)*, *Lead-Acid Capacity (Ah)*, *PV Input Mode*, *Peak Shaving 1 End*, *Peak Shaving 2 End*, *Peak Shaving 1 Start*, *Peak Shaving 2 Start*, *SOC Calibration Voltage 1 (V)*, *SOC Calibration Voltage 2 (V)*, *Battery Inner Resistance (mOhm)*, *SOC Calibration SOC 1 (%)*, *SOC Calibration SOC 2 (%)*, *Export Lock Power (kW)*.
- **Three-phase hybrids (G***)**: 104 → 161 settings.
  - Removed (4): *Lead acid Charge Rate (A)*, *System Discharge Power Rate*, *Lead Acid Discharge Rate (A)*, *Battery Shared*.
  - Added (61): *AC Charge End (SOC %)*, *AC Charge Rate*, *Ac Couple Stop SOC*, *Ac Couple Stop Voltage*, *Ac Couple Start SOC*, *Ac Couple Start Voltage*, *Active Power (Max Output power)*, *Battery Low Recovery SOC (%)*, *Battery Low Recovery Voltage (V)*, *Battery to Grid Transfer SOC (%)*, *Battery to Grid Transfer Voltage (V)*, *System Charge SOC Limit %*, *System Charge Volt limit (v)*, *Charge Priority End*, *Charge Priority End1*, *Charge Priority End2*, *Charge First Rate*, *Charge First Stop SOC*, *Charge Priority Start*, *Charge Priority Start1*, *Charge Priority Start2*, *Wind Turbine Mode (DC3)*, *EPS Frequency*, *EPS Voltage*, *Force Discharge End*, *Force Discharge End1*, *Force Discharge End2*, *Force Discharge Power Rate*, *Force Discharge SOC Limit*, *Force Discharge Start*, *Force Discharge Start1*, *Force Discharge Start2*, *Gen Charge By*, *Generator Charge End SOC*, *Generator Charge Start SOC*, *Generator Ratied Input Power*, *Grid Peak Shaving Power 1 (kW)*, *Grid Peak Shaving Power 2 (kW)*, *Grid Peak Shaving SOC 1 (%)*, *Grid Peak Shaving SOC 2 (%)*, *Grid Peak Shaving Voltage 1 (V)*, *Grid Peak Shaving Voltage 2 (V)*, *Export Power*, *Max Generator Charge Battery Current*, *PV Input Mode*, *Peak Shaving 1 End*, *Peak Shaving 2 End*, *Peak Shaving 1 Start*, *Peak Shaving 2 Start*, *SOC Calibration Voltage 1 (V)*, *SOC Calibration Voltage 2 (V)*, *Battery Inner Resistance (mOhm)*, *SOC Calibration SOC 1 (%)*, *SOC Calibration SOC 2 (%)*, *Smart Load Off SOC*, *Smart Load On SOC*, *Ac Couple Enable*, *Charge Control*, *Export Lock Power (kW)*, *Gen Peak Shaving Enable*, *Grid Peak Shaving Enable*.
- **Off-grid SNA / 6000XP (ccaa, cBaa)**: 136 → 151 settings.
  - Removed (18): *AC Charge Rate*, *Ac Couple Stop SOC*, *Ac Couple Stop Voltage*, *Lead acid Charge Rate (A)*, *System Discharge Power Rate*, *Lead Acid Discharge Rate (A)*, *EPS*, *Stop Dischage (Voltage)*, *Force Discharge Power Rate*, *Ground neutral detectionenable*, *Battery Discharge Start Point (W)*, *Smart Load Off SOC*, *Smart Load On SOC*, *Charge Last*, *Fast Zero Export*, *Grid Peak Shaving Enable*, *Micro Grid On*, *CT Offset (W)*.
  - Added (33): *AC Charge Current (A)*, *AC Charge End (SOC %)*, *Active Power (Max Output power)*, *Battery Low Recovery SOC (%)*, *Battery Low Recovery Voltage (V)*, *Battery Low SOC (%)*, *Battery Low Voltage (V)*, *Battery to Grid Transfer SOC (%)*, *Battery to Grid Transfer Voltage (V)*, *Buzzer*, *Charge First Stop SOC*, *Wind Turbine Mode (DC3)*, *EPS Frequency*, *EPS Voltage*, *Equalization Interval (days)*, *Equalization Duration (hours)*, *Force Discharge End*, *Force Discharge End1*, *Force Discharge End2*, *Force Discharge SOC Limit*, *Force Discharge Start*, *Force Discharge Start1*, *Force Discharge Start2*, *Gen Charge By*, *On-Grid Working Mode*, *PV Input Mode*, *SOC Calibration Voltage 1 (V)*, *SOC Calibration Voltage 2 (V)*, *Battery Inner Resistance (mOhm)*, *SOC Calibration SOC 1 (%)*, *SOC Calibration SOC 2 (%)*, *Charge Control*, *Export Lock Power (kW)*.
- **12000XP (ceaa)**: 136 → 150 settings.
  - Removed (19): *AC Charge Rate*, *Ac Couple Stop SOC*, *Ac Couple Stop Voltage*, *Lead acid Charge Rate (A)*, *System Discharge Power Rate*, *Lead Acid Discharge Rate (A)*, *EPS*, *Stop Dischage (Voltage)*, *Charge Priority*, *Force Discharge Power Rate*, *Ground neutral detectionenable*, *Battery Discharge Start Point (W)*, *Smart Load Off SOC*, *Smart Load On SOC*, *Discharge Control*, *Charge Last*, *Fast Zero Export*, *Grid Peak Shaving Enable*, *Micro Grid On*.
  - Added (33): *AC Charge Current (A)*, *AC Charge End (SOC %)*, *Active Power (Max Output power)*, *Battery Low Recovery SOC (%)*, *Battery Low Recovery Voltage (V)*, *Battery Low SOC (%)*, *Battery Low Voltage (V)*, *Battery to Grid Transfer SOC (%)*, *Battery to Grid Transfer Voltage (V)*, *Buzzer*, *Charge First Stop SOC*, *Wind Turbine Mode (DC3)*, *EPS Frequency*, *EPS Voltage*, *Equalization Interval (days)*, *Equalization Duration (hours)*, *Force Discharge End*, *Force Discharge End1*, *Force Discharge End2*, *Force Discharge SOC Limit*, *Force Discharge Start*, *Force Discharge Start1*, *Force Discharge Start2*, *Gen Charge By*, *On-Grid Working Mode*, *PV Input Mode*, *SOC Calibration Voltage 1 (V)*, *SOC Calibration Voltage 2 (V)*, *Battery Inner Resistance (mOhm)*, *SOC Calibration SOC 1 (%)*, *SOC Calibration SOC 2 (%)*, *Charge Control*, *Export Lock Power (kW)*.
- **Gen3 (ciaa)**: 139 → 175 settings.
  - Removed (13): *AC First End*, *AC First End 1*, *AC First End 2*, *AC First Start*, *AC First Start 1*, *AC First Start 2*, *Lead acid Charge Rate (A)*, *System Discharge Power Rate*, *Lead Acid Discharge Rate (A)*, *Eco Mode*, *seamless off-grid mode switching *, *Charge Last*, *Micro Grid On*.
  - Added (49): *AC Charge End (SOC %)*, *Active Power (Max Output power)*, *Battery Low Recovery SOC (%)*, *Battery Low Recovery Voltage (V)*, *Battery to Grid Transfer SOC (%)*, *Battery to Grid Transfer Voltage (V)*, *Charge Priority End*, *Charge Priority End1*, *Charge Priority End2*, *Charge First Rate*, *Charge First Stop SOC*, *Charge Priority Start*, *Charge Priority Start1*, *Charge Priority Start2*, *Discharge Resume SOC (%)*, *Discharge Resume Voltage (V)*, *EPS Frequency*, *EPS Voltage*, *Force Discharge End*, *Force Discharge End1*, *Force Discharge End2*, *Force Discharge SOC Limit*, *Force Discharge Start*, *Force Discharge Start1*, *Force Discharge Start2*, *Gen Charge By*, *Generator Cool-Down Time (min)*, *Generator Time 1 End*, *Generator Time 2 End*, *Generator Time 1 Start*, *Generator Time 2 Start*, *Grid Peak Shaving Power 1 (kW)*, *Grid Peak Shaving Power 2 (kW)*, *Grid Peak Shaving SOC 1 (%)*, *Grid Peak Shaving SOC 2 (%)*, *Grid Peak Shaving Voltage 1 (V)*, *Grid Peak Shaving Voltage 2 (V)*, *Lead-Acid Capacity (Ah)*, *Parallel Data Sync*, *Peak Shaving 1 End*, *Peak Shaving 2 End*, *Peak Shaving 1 Start*, *Peak Shaving 2 Start*, *SOC Calibration Voltage 1 (V)*, *SOC Calibration Voltage 2 (V)*, *Battery Inner Resistance (mOhm)*, *SOC Calibration SOC 1 (%)*, *SOC Calibration SOC 2 (%)*, *Charge Control*.
- **GridBoss (I***)**: unchanged, it keeps its own entity set.

#### Fixed
- **Off-grid Discharge Cut-off SOC Limit was always unknown** (#112, #115): the dongle publishes this value under a slightly different spelling than the entity has always used, so the entity only ever showed what you last wrote. The published key is now routed onto the entity (and its live setting events too). The entity id does not change, so your history and automations are kept.
- **12000XP / ceaa (#115)**: AC Charge End SOC and AC Charge Battery Current are now offered on off-grid units (they were Gen3 only).
#### Hold (dongle feature, needs a dongle firmware with Hold)
- **New Hold entities**: *Hold Enable (dongle)* and *Hold Window 1–3 Start / End (dongle)*. Inside a Hold window the battery does not discharge, and it goes back to normal afterwards. The dongle runs this on its own clock, so it keeps working without the cloud.
- **These are dongle settings, not inverter settings.** They exist in Home Assistant and Monitor My Solar only, not in the Lux app or the Lux cloud. They sit in their own *Hold (dongle)* group.
- The entities are available only while the dongle reports that it supports Hold (`hold.supported` in its status). There is no firmware-version rule, because Hold is a build option. Otherwise they stay unavailable.
- The Working Mode card shows Hold windows on the day bar, plus a note while a hold is running.
- Three optional diagnostic sensors (disabled by default): *Hold Lever* (which setting Hold uses on this unit), *Hold RAM Support* (whether the inverter accepted the dongle's check of its non-flash discharge command) and *Hold RAM Detail* (why: ok, in_use, exception, out_of_range, no_reply, not_tried).

#### Working Mode card (new)
- **A dashboard card that shows and edits the inverter's working mode**, the same view as the Monitor My Solar web dashboard. Add it from the card picker (*Monitor My Solar Working Mode*) or with `type: custom:mms-working-mode-card`. It loads automatically with the integration; there is no separate resource to install.
- **One bar for the whole day** shows what the inverter does at every minute: the 48 half-hour schedule slots and every mode's time windows together, the same picture as the MMS web timeline. Where two modes overlap, the bar splits to show both. A mode that is set but switched off is drawn faded and striped. Hover a section to see which mode it is and where it comes from (schedule slot or window). There is a marker for now, and it updates live.
- Only shows the modes your inverter has: it uses the entities the integration creates for your model, so there is no peak shaving where the inverter has none.
- Editable: pick a mode and paint it across slots, then save. You can also switch modes on and off, and change window times.
- When the dongle reports that a Monitor My Solar battery plan is managing the battery, the card says so, and the first edit asks you to confirm **Change anyway**: a manual change can upset the plan, and the plan may change it back. **Cancel** writes nothing. The card asks once per page load. It shows when the dongle's Hold mode is running. Both need a dongle firmware that publishes them; the new *Control Mode*, *Hold State* and *Hold Ends* diagnostic sensors appear once it does.
- Options: `entity_prefix` (needed only with more than one dongle), `title`, `editable: false` for a view-only card.

#### Live settings (dongle firmware 4.6.0+)
- **A setting changed anywhere now lands in Home Assistant with the exact value the dongle holds.** From firmware 4.6.0 the dongle's `setting/updated` event carries `oldValue` and `newValue`, typed the same way as the regular settings update. The integration now uses `newValue` when it is there, so a change made in MMS, the Lux app, the dongle page or by a plan updates the entity at once and in the right format (times as `HH:MM`, numbers as numbers). Older firmware keeps working as before.
- **One write that changes many settings arrives as one message.** Repainting the working-mode schedule, or any multi-register write, now comes as a single `Multiple` event listing every changed setting; each one is applied and the entities refresh once.
- **New Home Assistant event `monitormysolar_setting_changed`**, fired once per changed setting with `dongle_id`, `setting`, `entity_id`, `old_value`, `new_value` and `source` (who changed it: `HA`, `MMS`, `Lux`, `HA_TCP`, `Local`, `plan`). Use it as an automation trigger to react to a change and to who made it. `old_value` is empty on firmware older than 4.6.0.

#### Three-phase (G*** firmware) fixes
- **Hourly / Daily Consumption sensors were never created on three-phase (and AC-coupled) units.** They were gated to the GEN, legacy and off-grid groups only, so a `GAAB` unit had no consumption sensors at all. Now created for `threephase` and `ac_coupled` too (the dongle emits them for every Lux unit, integrated from the three-phase-aware `Pload`).
- **New per-phase power sensors** on three-phase units: `pinv_s`/`pinv_t`, `prec_s`/`prec_t`, `ptogrid_s`/`ptogrid_t`, `ptouser_s`/`ptouser_t` (present on all firmware).
- **New whole-system totals** on three-phase units: `pinv_3ph`, `prec_3ph`, `ptouser_3ph`, `ptogrid_3ph` (R+S+T). These need **dongle firmware 4.4.0+**; on older firmware the entities exist but stay unavailable.
- **Documented:** on three-phase inverters the ordinary `pinv`, `prec`, `ptogrid` and `ptouser` are the **R phase only** — a dashboard built on `ptouser` shows about a third of real grid import on such a unit. Use the `_3ph` totals. The base entities are deliberately unchanged so existing history keeps its meaning. See the wiki: *Supported Entities* and *Conditional Entity System → Three-Phase Units*.

## Version 4.0.8
Needs dongle firmware 4.5.1 or later for the new inverter clock entities; on older firmware they stay unavailable and everything else is unchanged.

### Added
- **Inverter clock entities** (`inverter_clock.py`), one set per dongle, using the dongle's `time` admin command
  (firmware 4.5.1+):
  - `switch.*_keep_inverter_time` — the dongle reads the inverter clock every 5 minutes and, when this is on,
    corrects it from its own NTP time whenever it drifts more than 30 s (plain wall-clock compare, so a DST change
    is put right on the next check; three failed corrections in a row fall back to an hourly retry).
  - `button.*_sync_inverter_clock` — with keep on it queues an immediate check; with keep off it writes the
    inverter clock to the dongle's time once. Refuses locally while the dongle is not NTP synced.
  - `select.*_inverter_time_zone` — the zone the clock is kept in. Options are read from the dongle itself
    (`timezones: true`), never hard-coded, so the list follows the firmware.
  - `sensor.*_inverter_clock_drift` — seconds the inverter is behind (positive) or ahead of the dongle, with the
    full status as attributes (inverter time and when it was read, dongle time, zone, NTP state, support, last
    check / correction, corrections since boot, last error).
  - Switch and button are unavailable on inverters the dongle can only read the clock from (`support: read`) or
    not at all (`none`); the drift sensor still shows what it can. Replies are matched on the request id; every
    write re-reads status 5 s later because the dongle's reply carries the previous clock read. Firmware that
    answers `unknown` leaves all four entities unavailable until a later firmware reports 4.5.1+.
  - Tests: `tests/test_inverter_clock.py`.

### Fixed
- **GEN3 "ciaa" charge currents.** `number.*_chargecurr` (Charge Current DC(A)) is back on ciaa, up to 250 A: it is
  the overall charge-current limit from grid, generator and solar. `number.*_acchargebatcurrent` on ciaa is renamed
  "AC Charge Current (A)" — it limits grid charging only. 4.0.7.2 showed only the AC one, labelled as the general
  charge current. Test: `tests/test_firmware_groups.py`.

## Version 4.0.7.2
Best with dongle firmware 4.5.0.87S3 (beta track) on ESP32-S3 dongles; everything here also runs on older firmware, the new entities simply stay absent.
First production release since 4.0.1: it rolls up the 4.0.2B–4.0.7.2B betas, so the 4.0.6 section below (quick charge, CT settings, legacy charge times) is new to production users too.

**Thanks to [RAR](https://github.com/RAR) (Andrew Rankin)** for #110 and #111: settings no longer report a fabricated 0 / off when the connect-time snapshot is lost, lost snapshot requests are verified and retried, and the test suite runs on Python 3.12+.

### Added
- **Firmware Beta update entity.** Every dongle now has a second update entity, `update.*_firmware_update_beta`,
  that follows the beta firmware track (version, release notes, install) alongside the stable `Firmware` entity,
  which always follows the stable track. The "Use Beta Firmware" option is now "Show beta firmware updates": on,
  the beta entity is enabled; off, it is registered disabled and can be enabled from the entity settings. Installs
  with the old option on used to get beta on the single entity; they now get stable there plus the beta entity.
- **JK cell health — active balancers and JK BMS cell resistance** (dongle fw 4.5.0.84S3+, `<id>/cellhealth`,
  once per BLE poll). One HA device per JK MAC (`Balancer xx:xx` / `JK BMS xx:xx`, under the dongle, NOT part of
  the battery bank — from this firmware balancers no longer appear in `/batteries`): status, pack voltage,
  average cell, cell spread, max/min cell, balancing state + current, runtime, faults, model, firmware, per-cell
  **connection resistance** and voltage, resistance median/max and **Cells To Check** (cells above 1.5× the
  device median, the same rule as the dongle's own screen — "check that busbar or sense lead"); from fw 85S3 the
  balancer's own settings (switch, start voltage, trigger spread, max current, read-only) and "Balancer Waiting
  For Top Of Charge". Devices are keyed by MAC so renames keep history. `cell_health.py`,
  `coordinator._handle_cell_health_data`, `sensor.CellHealthSensor`.
- **PV Input Mode select on GEN3 "ciaa"** (`select.*_pv_input_mode`, `PVInputModel`): Empty / Parallel MPPT
  Inputs / Independent MPPT Inputs, the three choices this family offers. Selects can now carry `option_values`
  for settings whose valid values are not contiguous, and `value_mask` to drop another field packed in the same
  setting word. Needs the dongle build that knows the `PVInputModel` write.
- **Grid CT Connection switch on GEN3 "ciaa"** (`switch.*_grid_ct_connection`, `GridCTConnect`): the inverter's
  grid-CT-connected toggle, read-modify-written by the dongle. ciaa only — no other family has been verified.

### Changed
- **GEN3 "ciaa" charge current moves to the `ACChargeBatCurrent` setting.** On this family the inverter's
  charge-current limit is the AC-charge-current setting, not `ChargeCurr` — a Locks Road unit showed 90 A here
  while the inverter was set to 180 A. `ciaa` dongles no longer get `number.*_charge_current_dc_a` and instead
  get **`number.*_charge_current_a`** (`ACChargeBatCurrent`, 0–250 A, raw amps). Every other firmware is
  unchanged. Entity definitions can now carry `excluded_firmware_codes` / `allowed_firmware_codes` (exact codes,
  case-insensitive) on top of the group gates for the odd unit whose settings differ from its group.

### Fixed
- **Settings showed 0 / off when the connect-time snapshot was lost** (RAR, #111). Dongles on firmware 4.3.0+
  send hold registers once, in the snapshot after connecting; if that request was lost nothing re-sent them,
  and number / switch entities seeded with 0 / off looked like real readings. Numbers and switches now start
  `unknown` like selects, the recovery debounce is only recorded once a request has actually been published,
  and a request without a `/snap/hold` reply is re-sent (3 retries, 20 s apart, never during an OTA).
- **Test suite on Python 3.12+** (RAR, #110): `asyncio.run()` replaces the removed implicit event loop.
- **Firmware-code lookups are case-insensitive** ("Ceaa", "cEAA") and every entity looks the code up in the
  same place; blocking calls in the setup path and the firmware version comparator were tidied (4.0.2B/4.0.3B).
- **Review follow-ups (PR #113).** A snapshot retry whose own publish failed (broker briefly down) no longer
  ends the retry chain; the startup-gate failsafe deadline is now stamped when the 30 s timer is armed, not at
  construction, so a slow setup cannot open the gate early; the "Charge Based on:" option lists that gate the
  AC-charge voltage / SOC entities live in two module constants instead of four copies (and the legacy fallback option order is a named constant); a cell-health payload
  that is valid JSON but not an object is ignored instead of raising in the MQTT callback; the quick-charge
  countdown's known overshoot after a re-seen snapshot is documented.
- **"Dongle did not acknowledge the OTA command" while the progress bar was moving.** The install only counted
  a matching reply on the admin response topic as the acknowledgement; if that reply was missed (the dongle
  sends it and reboots straight away, and the subscription can race the publish) or came back without the
  request id, HA raised after 30 s even though progress was streaming. Progress or a result now count as the
  acknowledgement, a reply without an id is accepted, and the command is published half a second after the
  subscriptions are set up.
- **Voltage controls accept tenths of a volt and no longer over-ask the inverter** (issues #105, #104).
  Three battery voltage controls (`BatStopChgVolt`, `CutVoltForDischg`, `OngridEOD_Voltage`) only accepted
  whole volts, so a value like 55.5 was rounded before it was sent and the entity appeared to "revert". Every
  inverter voltage control now has a 0.1 V step. Separately, six voltage controls (`ACChgStartVolt`,
  `ACChgEndVolt`, `GenChgStartVolt`, `GenChgEndVolt`, `ForceDichgEndVolt`, `OngridEOD_Voltage`) were sending
  the value multiplied by ten; the dongle applies that scaling itself for named writes, so those asked the
  inverter for ten times the voltage. They now send volts like every other control. The GridBoss voltage
  controls get the 0.1 V step too.
- **Firmware update entity checks the right chip's channel.** The update check fetched the server's bare
  version endpoint, which is the ESP32-C6 channel, for every dongle — an ESP32-S3 dongle was shown the C6
  build as "latest", never saw its own S3 release, and after an install the versions still disagreed. Each
  dongle now resolves its chip from `/status` (`chipType`, falling back to the version's S3/C6 suffix,
  legacy units are C6) and reads `/version/s3` or `/version/c6`; the installed version is shown as the dongle
  reports it (e.g. `4.5.0.87S3`) so it matches the server's spelling. The entity carries `chip` and `track`
  attributes. `const.dongle_chip_key`, `coordinator.dongle_chip`, `update.UPDATE_URLS`.

## Version 4.0.6
### Fixed
- **AC charge time settings wrongly unavailable on standard/ACS units.** The
  coordinator kept its own copy of the "Charge Based on:" option lists and the
  legacy one had drifted from const.py (a phantom "Off" at index 0), so a unit
  reporting charge type 0 — "Time According To", the most common setting — was
  read as "Off" and the AC charge time entities were blocked. The option list
  is now read from the entity catalog itself so the two can never drift, and
  numeric echo values ("1.00") convert correctly. Three-phase units now also
  get the "Charge Based on:" select (they were missing from its groups).

### CT settings
- **New: PV CT Reuse select** (hybrids/gen + three-phase: repurpose the PV CT
  input for nothing / a specific load / AC-coupled power) and **PV CT
  Function** on ACS models (PV power / specific load) — same device field,
  per-family option sets.
- **CT Offset (W) range now matches the model**: +/-199 W on small hybrids,
  ACS and off-grid, +/-1000 W on the large hybrids (previously +/-1000 for
  everyone, which the smaller units' firmware rejects).

### Quick charge (gen-class units: H/F/E/AC + G three-phase + C offgrid)

- **New: `binary_sensor` Quick Charge** — on while a quick charge boost is
  running. Tracks boosts started from anywhere: HA, the
  MonitorMySolar app/power-flow, the Lux portal, or the inverter's local web UI
  (via hold deltas and the FW 4.3.0+ `/setting/updated` echo).
- **New: `sensor` Quick Charge Time Remaining** — minutes left on the active
  boost, counting down every 30s; 0 when idle. The inverter doesn't report
  remaining time, so the countdown is stamped locally when the enable bit turns
  on and re-timed if the duration is changed mid-boost. Attributes carry
  `started_at`, `ends_at`, `duration_minutes` and `estimated` (true when HA
  first saw a boost already running, e.g. after a restart, so the end time is a
  best-effort estimate).
- **New: `switch` Quick Charge Start** — starts/stops a boost. The inverter
  only accepts a duration while the boost is enabled, so the switch enables
  first and then writes your chosen Quick Charge Duration automatically. The
  inverter clears the bit itself when the boost finishes.
- **Changed: Quick Charge Duration select** — the "0" option and the hidden
  enable piggyback are gone (legacy design; newer firmware rejects a duration
  of 0 with Illegal Data Value). The select now only sets the duration;
  starting is the switch's job. While a boost is running, changing the select
  re-times it; while idle, the choice is stored and written at the next start
  (the inverter rejects duration writes when no boost is enabled). Also now
  correctly hidden on legacy/AC-coupled units that don't support quick charge.

## Version 4.0.0
### Best with dongle firmware 4.3.0+. Some features below REQUIRE 4.3.0.

This is a big release. The headline is that firmware 4.3.0 changes how the dongle
talks to Home Assistant — it now streams only what changed and confirms every
setting write on its own, and it no longer needs the dongle's IP address for
anything. The integration has been reworked to take advantage of that while
staying fully backward compatible with older dongles.

**Upgrading?** Please read the two ⚠️ sections below (dongle IP removed, and the
one-off entity clean-up on first start). Your history and settings are preserved.

#### New Entities added
- Ac Couple Enable
- Smart Load Enable
- RSD Disable
- Grid Peak Shaving Enable
- Gen Peak Shaving Enable
- Smart Load On/Off Voltage
- Smart Load On/off SOC
- Start PV Power (Smart Load)
- Ac Couple Start/stop Voltage
- Ac Couple Start/stop SOC

##### Offgrid only 
- AC First Start and end 

##### Changed Entities
- Some battery/temperature sensors differ by inverter family. For example on
  LuxPower units, battery temperature is reported as **Max/Min Cell Temperature
  (BMS)** rather than a single "Battery Temperature"; on Deye-family units the
  single "Battery Temperature" is provided. You only get the entities your unit
  actually reports — anything left over from an older version that your unit
  doesn't provide will simply show as unavailable and can be removed (see the new
  Restore/clean-up tool below).

#### ⚠️ Breaking change — Dongle IP address removed
- The dongle IP address is **no longer collected or used**. Firmware updates and
  all admin actions now run over MQTT, so an IP is never needed.
- The "Update dongle IPs" option and all IP input fields have been removed from
  setup and options. Existing IP values in your config are ignored.
- **Firmware updates now require dongle firmware 4.3.0 or newer** (the MQTT admin
  command surface). Dongles older than 4.3.0 can no longer be updated from Home
  Assistant — update them once to 4.3.0 by the previous method / app first.

#### Firmware updates over MQTT
- The firmware update entity now triggers OTA via the dongle's MQTT admin command
  (`<dongle_id>/admin {"cmd":"ota"}`) and streams live progress over MQTT
  (`<dongle_id>/ota/progress`), with a final pass/fail on `<dongle_id>/ota/result`.
  No dongle IP, HTTP, or WebSocket involved.
- Added a **Use Beta Firmware** option (Settings) to choose the prod or beta
  track. Updates are selected by track only — since firmware 4.3.0 the version is
  CI-stamped from the build, so the dongle always installs the current build on the
  chosen track (no version targeting).
- The installed-version display strips the chip suffix (e.g. `S3`/`C6`) so it
  compares correctly against the published build version.

#### Optional dongle ID in entity names (with history kept)
- New single-dongle installs get clean entity names without the dongle ID. Existing
  installs are unchanged; opt in via Settings. History (states + statistics) is
  preserved across the change.
- Setup asks whether this is a fresh install or a reconnect so existing history
  lines up automatically.

#### Replace a dongle (transfer history)
- New "Replace a dongle" action (Options → Manage Dongles) moves all entities and
  their full history from a failed/swapped dongle to its replacement.

#### Status diagnostic entities
- The dongle `/status` payload now drives individual diagnostic sensors (firmware
  version, chip type, MQTT/server connection states, memory, boot/crash counts, SD
  health, last reset reason).

#### Deye / SunSynk / SolArk / NeoVolta support
- Added the **Deye** inverter family as a selectable brand (labelled
  "Deye / SunSynk / SolArk / NeoVolta") with a full entity catalog (114 entities:
  84 sensors, 30 numbers, 6 selects, 4 switches), unique_ids mapping 1:1 with the
  dongle's Deye catalog keys.
- Deye TimeSlots (a nested array) currently lands as a single opaque,
  disabled-by-default sensor; per-slot entities are a documented follow-up.

#### Unified `/input` + `/hold` topics (firmware 4.3.0+)
- Firmware 4.3.0+ publishes consolidated `<dongle>/input` and `<dongle>/hold`
  payloads. The coordinator routes these the same way as the legacy per-bank
  topics (the per-key lookup is bank-agnostic), so the same value updates the same
  entity whichever topic it arrives on.
- On connect the integration requests a full snapshot (`<dongle>/snapshot/request`)
  so entities populate immediately. Older firmware ignores the request and keeps
  using the per-bank topics — fully backward compatible.

#### Durable write confirmation (firmware 4.3.0+)
- Firmware 4.3.0+ publishes `<dongle>/setting/updated` on every successful write,
  no matter who initiated it (Home Assistant, the mobile app, the local web UI,
  the Lux server). The integration mirrors that value onto the matching entity so
  Home Assistant converges in ~1 ms instead of waiting for the next `/hold` cycle.
  No-op on older firmware.
- **Values are now normalised to each control's type.** The dongle reports values
  as text (e.g. `"1.00"`); the integration converts them to the right form for the
  entity — a number for a slider, an option for a dropdown, on/off for a switch —
  so controls no longer land on a stray value.
- **The two confirmation channels no longer fight.** On 4.3.0 a Home-Assistant
  write is confirmed on both the classic reply and the new durable channel. The
  integration now recognises its own write and applies it once, instead of
  processing the same change twice.

#### Settings apply cleanly and stay put
- **Fixed dropdowns (selects) briefly going blank / "unknown" after a change.**
  When you set something like a GridBoss Smart Port mode, it now commits to the
  value you chose the moment the dongle confirms success — no flicker, no revert,
  no "unknown".
- The rule is simple now: **a successful write means the value you sent is the
  value.** Home Assistant no longer second-guesses it or reads a stale value back
  over the top. This applies to selects, numbers, switches and time entities.
- Out-of-range or unexpected values coming back from the dongle can no longer blank
  a control — it keeps its current option instead.

#### Entities recover automatically after a dongle restart
- If a dongle reboots or drops off and comes back, Home Assistant now
  automatically re-requests a full snapshot so its entities repopulate instead of
  sitting at "unavailable". This is triggered on any of: the dongle coming back
  online, a detected reboot, or data resuming after a silent gap — and it's
  debounced so a burst of those only sends one request. Fixes entities going
  unavailable and staying that way after a dongle restart.

#### Firmware-group based entity selection
- Which entities a unit gets is now decided by its **firmware group**, derived from
  the firmware code, instead of brittle per-entity allow-lists of exact codes. The
  groups are: **legacy** (A-family hybrids), **ac_coupled** (B units), **GEN**
  (E/F/H — incl. 12K and 8-10K), **threephase** (G), **offgrid** (C — incl. SNA
  6000/12000XP), and **midbox** (GridBoss / I units).
- Each entity declares the groups it applies to; a unit is given an entity when its
  group matches. Membership in a group *is* validity — there's no separate "valid
  codes" list to maintain, and new codes within a known family are handled
  automatically. Matching is case-insensitive, fixing units whose code differed only
  in case.
- GridBoss (midbox) remains a distinct device that only receives its own
  midbox-tagged entities.

#### ⚠️ One-off entity clean-up on first start (no more `_2` duplicates)
- Upgrading from older versions (especially if you'd previously downgraded and come
  back) could leave **duplicate entities with a `_2` on the end** — because the way
  an entity is identified internally changed between versions.
- On the first start after updating, the integration now **automatically cleans
  these up**: it removes the leftover duplicates and moves the live entity back onto
  its clean name, keeping its full history. You should no longer have to rename or
  delete anything by hand.
- This works for **single- and multi-dongle setups alike** (a dongle in a
  GridBoss/FlexBoss combo is treated the same as a standalone one).
- Everything the clean-up does is written to a plain-English log file,
  `monitormysolar_migration.log`, in your Home Assistant config folder — so if
  anything looks off it's easy to see exactly what happened.

#### Restore deleted entities (Options)
- New **"Restore Deleted Entities"** action under the integration's Options. If you
  (or a clean-up) removed or disabled an entity and want it back, this lists them
  and recreates the ones you pick — no need to delete and re-add the whole
  integration. Home Assistant normally refuses to bring a deleted entity back on a
  reload; this handles that for you.

#### Fixes
- **Snapshot now reliably populates all entities on connect.** The full-data
  snapshot (the `{"what":"all"}` reply on `<dongle>/snap/input` and
  `<dongle>/snap/hold`) was being requested before entities had finished
  subscribing, so the reply could land in a window where input sensors missed it —
  leaving values like SOC and other static fields stuck at `unknown` until a later
  change happened to carry that key. The snapshot is now requested once Home
  Assistant has started and entities are subscribed, so every value lands. Entities
  also seed their initial state from the latest snapshot when added, so a value that
  never changes again still shows.
- The snapshot reply (`snap/input` / `snap/hold`) is processed even during the
  startup window rather than being dropped.
- **Multiple batteries**: when a `/batteries` payload contains more than one
  battery, all of them now get their own entities (previously only the first was
  created, because the firmware reports the same battery index for each). A battery
  position is only registered once its sensors are actually built, so a partial
  first payload no longer permanently hides a battery.
- **Duplicate / `_2` entities fixed.** Several sensors (PV power/voltage/current,
  PV energy, temperatures, charge-rate controls, and the "Charge Based on"
  selector) had two catalog definitions that resolved to the same entity, which
  forced Home Assistant to suffix the second with `_2`. Definitions are now scoped
  to the firmware group they apply to, so each unit gets exactly one of each.
- The "Charge Based on" (ACChargeType) selector now shows the correct option set
  per family: offgrid units get the 6-option list, GEN (12K) units the 3-option
  list, and legacy/AC-coupled units their own 3-option list — and the value→label
  mapping follows the same split.
- Firmware updates over MQTT: progress now ignores stale/retained progress
  messages, accepts both `success` and `ok` as a successful result, and the
  installed-version comparison no longer perpetually shows an update available.
- Status diagnostic sensors refresh on the first `/status` after startup; the noisy
  raw-byte memory sensors (heap/PSRAM) are disabled by default to avoid bloating the
  recorder.
- `<dongle>/availability` (the LWT online/offline message) is no longer mis-parsed
  as JSON — it stopped spamming "Invalid JSON" warnings.
- Entity creation no longer aborts on brand registries that contain legacy
  flat-list entries (an `isinstance` guard was added).
- Switch states given as the strings `"0"`/`"1"` are now coerced correctly
  (previously `"0"` evaluated truthy and showed switches as on).
- **kW charge/discharge rate controls now scale correctly.** The AC charge rate
  and forced charge/discharge kW controls display in real kW and send the value the
  dongle expects (e.g. show 8.0 kW, send 80), instead of being off by 10x.
- **SD card sensors only appear where there's an SD card.** SD Health / SD Write
  Failures are shown for S3-chip dongles and are hidden (and disabled by default)
  on C6 dongles, which have no SD card — no more permanently-unknown SD sensors.
- Device grouping: turning grouping **off** now removes the empty sub-devices it
  created, instead of leaving stale, empty devices behind.
- Battery, switch, select and binary-sensor entities are now gated by firmware
  group consistently, so units only get the controls that apply to them.

## Version 3.2.0

### Will require Donlge Firmware 3.2.5 to get the full effect 
As some of the items relate to units and scaling you will need to update the dongle or setting volatage based values will not work
if you are on dongle version 3.1.70 > 3.1.85 you cannot update via the normal methods please contact us for a solution depending on your mobile phone you can update via the android app (on the play store) iOS you will need the public test flight link i think there are only a small number of you affected but i can only see
the firmware versions of users that send data to us. IF YOU DO NOT HEED THIS WARNING AND BLIDLY UPDATE THE DONGLE WITHOUT CHECKING YOUR CURRENT FIRMWARE VERSION YOU WILL BE STUCK AND NEED TO SEND THE DONGLE TO US FOR A REFLASH IM BEING DEADLY SERIOUS WITH THIS.

### Abandonded entities
You might find after updating some entities are no longer provided this is because they have no relevance to your unit (unless you tell me otherwise). Just delete them or contact us if they have been removed by mistake

### New Features

#### Extended Battery Data
- **Dynamic battery device creation**: A separate "Batteries" device is now created automatically when extended battery register data is received on the `dongleid/batteries` MQTT topic
- Not all inverters support this - the device is only created at runtime if battery data is present
- Each battery in the payload gets its own set of sensors including:
  - SOC, SOH, Voltage, Current
  - Remaining Capacity, Full Capacity
  - Max/Min Cell Voltage and Cell Number
  - Max/Min Cell Temperature and Cell Number
  - Charge Voltage Reference, Max Charge Current
  - Cycle Count, Serial Number, Firmware Version
- Battery device is linked to the main dongle device via `via_device`
- Supports multiple batteries per dongle (Battery 1, Battery 2, etc.)

#### Number Input Mode
- Added option to display number entities as text input boxes instead of sliders
- Configurable in Options > Update Settings via the "Use input box for numbers" toggle
- Applies to all 91 number entities across standard and GridBoss configurations
- Defaults to sliders (off) for existing users - no breaking change

#### Device Grouping (Optional)
- Added optional sub-device grouping for entity organisation in the HA UI
- When enabled, entities are grouped into sub-devices: PV, Battery, Grid, EPS, Energy, Temperature, Inverter, Controls, Calculated, GridBoss, GridBoss Controls
- Each sub-device is linked to the main dongle device via `via_device`
- Configurable in Options > Update Settings via the "Enable device grouping" toggle
- Defaults to off - all entities remain on the main device by default

### Entity Organisation
- Reorganised entity definitions in `const.py` into logical banks: `pv`, `battery`, `grid`, `eps`, `energy_daily`, `energy_total`, `temperature_sensors`, `inverter_info`, `calculated`, `powerflow`, `status`, `timestamp`, `fault`, `warning`
- Added `device_group` field to all entity definitions for sub-device grouping support
- Removed duplicated sensor definitions

### Configuration Flow
- Added "Use input box for numbers" toggle to Options > Update Settings
- Added "Enable device grouping" toggle to Options > Update Settings
- Integration reloads automatically when settings are changed

### Fixes
- Added extra support for volatage values to be presented as 40.X but send as 40X
- Fixed scaling on some values
- Fixed units on some values
- **Fixed optimistic update revert issue**: Switch, number, and time entities now retain their user-set values immediately after changing, instead of reverting to the old value for ~30 seconds until the next hold poll. Added `_user_initiated_change` flag (matching the existing select entity pattern) to prevent stale coordinator data from overwriting pending changes.
- **Fixed time entity revert_state**: Time entity `revert_state()` was a no-op that didn't actually restore the previous value. Now properly saves and restores `_previous_state`.
- **Fixed charge type conditional logic**: The error reason messages for charge voltage, SOC, and time entities were checking against option strings that don't exist in any firmware select (`"SOC/Volt According To"`, `"Time and SOC/Volt According To"`). Updated to use the correct consolidated option lists matching both firmware groups.
- **Fixed HAAA firmware code group**: `HAAA` was incorrectly mapped to the 6-option ACChargeType group instead of the 3-option group (`"According To Time"`, `"According To SOC/VOLT"`, `"According To Time and SOC/VOLT"`), matching the const.py entity definition.

---

## Version 3.1.0 - GridBoss Enhancements & Performance Improvements

### 🔄 **Important: GridBoss Upgrade Instructions**
If you are using GridBoss functionality, please follow these steps to upgrade:
1. **Delete the integration** from Home Assistant
2. **Reboot** Home Assistant
3. **Update through HACS** to get the latest version
4. **Re-setup** the integration with your GridBoss configuration

This ensures a clean upgrade and prevents any configuration conflicts with the new GridBoss features.
- **Multi-Inverter**: Enhanced support for parallel inverter configurations with GridBoss

### 🚀 Major Performance Improvements
- **Fixed Home Assistant Slow Startup**: Implemented startup delay to prevent MQTT message processing during HA initialization
- **Eliminated Excessive Coordinator Updates**: Reduced coordinator update frequency from every 1.5 seconds to only when needed
- **Optimized MQTT Processing**: Deferred non-critical MQTT message processing until after HA startup completion
- **Improved Main Thread Performance**: Prevented blocking operations during Home Assistant startup
- **Resolved Bootstrap Timeout**: Fixed blocking `while True:` loop in SyncStatusSensor that was causing 5+ minute startup times
- **Non-Blocking Async Scheduling**: Replaced blocking loops with proper async scheduling using `async_call_later()`

### 🔧 GridBoss Configuration & Setup Fixes
- **Enhanced Config Flow**: Added dedicated GridBoss configuration step with proper dongle selection
- **Improved Error Handling**: Added comprehensive error handling for dongle connectivity and firmware code reception
- **Fixed Entity Creation Logic**: Implemented strict GridBoss entity filtering to prevent creation of unnecessary standard entities
- **Corrected Device Naming**: Fixed GridBoss device naming to display "GridBoss" instead of generic names

### 📡 GridBoss MQTT & Payload Processing
- **Fixed Nested Payload Parsing**: Implemented proper handling of GridBoss nested JSON payload structure
- **Corrected Entity Name Mapping**: Fixed mapping between payload keys and entity unique_ids
- **Enhanced Topic Routing**: Improved MQTT topic routing for GridBoss-specific settings
- **Simplified Payload Processing**: Streamlined nested data processing with recursive flattening

### 🛠️ Technical Improvements
- **Removed Complex Throttling**: Simplified coordinator update mechanism for better performance
- **Enhanced Fault/Warning Deduplication**: Prevented duplicate processing of identical fault/warning data
- **Improved Entity Type Determination**: Optimized entity type detection for better performance
- **Better Error Recovery**: Enhanced error handling and recovery mechanisms

### 🎯 User Experience Enhancements
- **Faster Home Assistant Startup**: Reduced startup time by deferring MQTT processing
- **Cleaner Debug Logs**: Eliminated excessive "Manually updated MonitorySolar Coordinator data" messages
- **More Responsive Interface**: Home Assistant becomes responsive much faster after restart
- **Better Configuration Flow**: Improved GridBoss setup process with clear error messages

### 🔄 Backward Compatibility
- **Maintained All Existing Features**: All previous functionality preserved
- **No Breaking Changes**: Existing configurations continue to work without modification
- **Preserved Entity History**: All entity data and settings remain intact
- **Seamless Upgrade Path**: No manual intervention required for existing users

### 📋 Technical Details
- **Startup Delay**: 30-second delay before MQTT message processing begins
- **Firmware Code Processing**: Still processed immediately for proper entity creation
- **GridBoss Entity Filtering**: Only creates entities explicitly allowed for "IAAB" firmware
- **Payload Structure**: Supports both old and new nested payload formats

### 🐛 Bug Fixes
- **Fixed entity filtering issue**: Corrected `allowed_device_types` to `allowed_firmware_codes` in const.py to ensure proper entity creation filtering based on firmware codes
- **Resolved duplicate entity creation**: Fixed issue where entities with same unique_id but different firmware code requirements were both being created due to incorrect filtering key names
- **Improved firmware code filtering**: All sensor, switch, number, select, and time entities now properly respect firmware code restrictions during entity creation
- Fixed `IndentationError` in sensor.py that prevented integration loading
- Resolved `NameError: name 'data_to_process' is not defined` in coordinator
- Fixed GridBoss entity count issues (was creating ~400 entities, now creates only relevant ones)
- Corrected GridBoss device naming in Home Assistant interface
- Fixed nested payload parsing for GridBoss settings updates
- **Fixed Home Assistant startup timeout**: Replaced blocking `while True:` loop in SyncStatusSensor with non-blocking async scheduling
- **Resolved 5+ minute startup times**: Prevented bootstrap timeout warnings and excessive coordinator updates during startup
- **Fixed GridBoss MQTT routing issue**: GridBoss settings were incorrectly being sent to bank-specific topics instead of the standard `/update` topic, causing settings to be rejected
- **Enhanced GridBoss conditional entity system**: Implemented hierarchical availability logic based on Port Mode → SOC/Volt mode → Enable state
- **Added Port Mode selects**: New SmartLoad1-4 Port Mode selects with proper numeric value mapping (0=Does Not Operate, 1=Smart Load, 2=AC Coupled)
- **Fixed switch availability logic**: Added proper availability checking to switch entities based on Port Mode, SOC/Volt mode, and SmartLoad enable state
- **Firmware code persistence**: Firmware codes are now saved to config entry data and only requested when not already available, improving startup performance
- **Fixed availability timing issue**: Added 0.5s delay to availability updates to prevent blocking legitimate user actions when Port Mode changes
- **Removed availability blocking from user actions**: Availability logic now only affects UI display (grayed out entities) but no longer blocks user actions, preventing the "revert" issue
- **Fixed select entity revert issue**: Select entities now properly store previous state before changing and revert correctly on MQTT failure, preventing the auto-revert issue with Port Mode selects
- **Fixed coordinator override issue**: Added user-initiated change flag to prevent coordinator from overriding user selections during MQTT processing, solving the select revert problem
- **Fixed availability delay issue**: Port Mode changes now trigger immediate availability updates, and enable switches are always available when Port Mode is set to "Smart Load" or "AC Coupled" (both SmartLoad and AC Coupled enable switches)
- **Added SOC/Volt mode select entities**: New SmartLoad1-4 Mode selects with "Time" and "SOC/Volt" options, available when Port Mode is set to "Smart Load" or "AC Coupled"
- **Added enhanced charge control entities**: New charge control system with dual-condition logic:
  - **Charge Control Select**: "Charge Control" select with "Voltage" and "SOC" options
  - **Charge Based On Select**: "Charge Based on" select with "Time According To", "SOC/Volt According To", and "Time and SOC/Volt According To" options (firmware-dependent)
  - **Charge Voltage Entities**: "AC Charge Start (Voltage)" and "AC Charge End (Voltage)" number entities (available when Charge Control = "Voltage" AND Charge Based On = "SOC/Volt According To" or "Time and SOC/Volt According To")
  - **Charge SOC Entities**: "AC Charge Start (SOC)" and "AC Charge End (SOC)" number entities (available when Charge Control = "SOC" AND Charge Based On = "SOC/Volt According To" or "Time and SOC/Volt According To")
  - **Charge Time Entities**: 48 time slot select entities (Time0-Time47) for 30-minute intervals with "Does Not Operate", "AC Charge", "PV Charge", "Discharge" options (available when Charge Based On = "Time According To")
  - **Charge Time Entities**: "AC Charge Start", "AC Charge End", "AC Charge Start1", "AC Charge End1", "AC Charge Start2", "AC Charge End2" time entities (available when Charge Based On = "Time According To")
- **Fixed device page hanging issue**: Resolved invalid min/max range in "Battery Charge Start Point (W)" number entity that was causing device pages to hang when loading entities
- **Migrated to Home Assistant October 2025 service registration API**: Updated service registration to use the new `service.async_register_platform_entity_service` API to ensure compatibility with the latest Home Assistant version

### 📝 Notes
- **Dongle Firmware**: Requires dongle firmware 3.1.0+ for optimal GridBoss functionality
- **Performance**: Significant improvement in Home Assistant startup time
- **GridBoss**: Full support for GridBoss units with firmware code "IAAB"

---

## Version 3.0.1 - GridBoss Support & Enhanced Multi-Inverter Features

### Minimum Requirements include the dongle Firmware 3.0.0> if your dongle is below this then a OTA update will be required. 
- if you do not update your dongle before 02/07/2025 you will need to contact us for a upgrade path 
- OTA updates stop working on FW Below 3.0.0 on the data above. 

### ⚠️ Breaking Changes
- UI version entities removed (no longer needed)
- Update entities changed from brand-specific to dongle-specific
- `current_ui_versions` attribute removed from coordinator

# Migration Guide from v2.x to v3.0.1

## Important: After updating to v3.0.1

If you're upgrading from a previous version and see errors like:
```
AttributeError: 'MonitorMySolar' object has no attribute 'current_ui_versions'
```

You need to:

1. **Restart Home Assistant** - This ensures all code changes are loaded
2. If still having issues:
   - Remove the integration (your settings will be preserved)
   - Restart Home Assistant
   - Re-add the integration with the same dongle IDs

## What Changed in v3.0.1

- UI version tracking has been removed (only firmware versions are tracked)
- Update entities are now per-dongle instead of per-brand
- GridBoss support added for firmware code IAAB
- Improved multi-dongle management
- Updated and added some new settings for select inverters for Generators 

## Breaking Changes

- `current_ui_versions` attribute removed from coordinator
- Update entities changed from brand-specific to dongle-specific

## Notes

- Your entity history will be preserved
- All settings will remain intact
- The integration title will update to show "Inverter" or "Inverters" based on dongle count


### 🎯 Major Features



#### 1. **GridBoss Support (BETA)**
- ✨ Full integration for GridBoss distribution units (firmware code IAAB)
- 📊 Comprehensive monitoring of voltage, current, power, and energy across all phases
- ⚡ Smart load control for up to 6 configurable loads with scheduling
- 🔌 Generator integration with startup/shutdown control
- ☀️ AC coupling support for monitoring external solar systems
- 📈 68 new sensors for real-time monitoring
- 🔧 17 switches for system control
- ⏰ 48 time entities for scheduling
- 🎛️ 56 number entities for configuration

#### 2. **Simplified Firmware Updates**
- 🚀 Firmware update entity now available for all dongles (not brand-specific)
- 📊 Real-time progress tracking with percentage display
- 🔄 WebSocket monitoring for update progress during dongle reboot
- ❌ Fixed "Unknown error" in update entity UI
- 📝 Proper release notes display with changelog support

#### 3. **Advanced Dongle Management**
- ✨ Add or remove dongles after installation via the Options flow
- 🔧 No need to delete and recreate the integration when adding parallel inverters
- 🔍 Live connectivity testing when adding new dongles
- 🔄 Automatic integration reload after dongle changes

#### 4. **Inverter Synchronization (Beta) **
- 🔄 New sync settings switch for automatic inverter synchronization
- 📊 Sync status sensor showing real-time synchronization state
- ⚡ Automatic detection and correction of out-of-sync settings
- 📝 Detailed sync history tracking with timestamps

#### 5. **Enhanced Status Monitoring**
- 📊 New "Check Status" option in configuration showing:
  - Connection status for each dongle (✅ Connected / ❌ Not responding)
  - Firmware versions and codes
  - Total entity count
  - Setup errors and warnings
- 🔍 Sync status sensor with detailed attributes:
  - Out-of-sync settings with ❌ indicators
  - Synced settings sample with ✅ indicators
  - Last check timestamp
  - Individual dongle values for each setting

#### 6. **Entity Filtering by Firmware Code**
- 🎯 All settings entities (switches, numbers, time, select) now respect firmware codes
- 🔍 Entities only created when firmware code matches requirements
- 🚫 Prevents incompatible entities from being created

### 🐛 Bug Fixes

#### 1. **GridBoss & Update Entity Fixes**
- Fixed "Unknown error" when viewing update entities
- Fixed incorrect method name `release_summary` → `release_notes()`
- Fixed missing `UpdateDeviceClass.FIRMWARE` declaration
- Removed problematic AwesomeVersion dependency
- Fixed version comparison logic
- Fixed entity creation to check firmware codes properly
- Fixed MQTT topic subscriptions for GridBoss data
- Removed UI version tracking (only firmware versions now)

#### 2. **Combined Entity Fixes**
- Fixed double "combined" prefix in sync settings entity ID
- Fixed combined switches showing as unavailable on startup
- Fixed combined entity attributes not updating when individual dongles change
- Fixed combined entities looking for MQTT data instead of aggregating from source entities
- Fixed entity ID generation consistency across all combined entity types

#### 3. **Callback & Async Issues**
- Fixed `TypeError: 'NoneType' object is not callable` errors in switches, selects, and time entities
- Fixed incorrect usage of `call_soon_threadsafe` with method calls
- Fixed async/sync callback mixing issues

#### 4. **MQTT Response Handling**
- Fixed dongle ID format mismatches in multi-dongle responses
- Improved response matching for different dongle ID formats (colons vs underscores)
- Added comprehensive logging for multi-dongle operations
- Fixed missing responses from inverters during combined operations

#### 5. **Firmware Update Fixes**
- Fixed update entities showing as "Unavailable"
- Fixed WebSocket firmware update progress parsing
- Changed firmware updates to use HTTP API instead of MQTT
- Added proper error detection for failed updates

### 🔧 Technical Improvements

#### 1. **GridBoss Implementation**
- GridBoss entities integrated into LuxPower brand section
- All GridBoss entities tagged with `allowed_firmware_codes: ["IAAB"]`
- Dynamic MQTT subscriptions based on configuration:
  - `gridboss_inputbank1` - Real-time monitoring
  - `gridboss_inputbank2` - Frequency and mode data
  - `gridboss_holdbank1` - Control settings
- Added GridBoss option to config flow

#### 2. **Update Process Improvements**
- Simplified to basic version comparison
- Uses Home Assistant's built-in version comparison
- Progress monitoring via WebSocket during updates
- Better error messages and logging

#### 3. **Entity State Management**
- Improved state update handling for all entity types
- Enhanced availability checking during entity initialization
- Added retry logic for entity initialization

#### 4. **Error Tracking**
- Added comprehensive error tracking during setup
- Errors are now visible in the configuration flow
- Better error messages for connection issues
- Detailed logging for troubleshooting

#### 5. **Configuration Flow Enhancements**
- New menu-based options flow
- Clearer navigation and user feedback
- Live validation of dongle connections
- Improved translations and help text

### 📝 Configuration Updates

#### GridBoss Setup:
1. **New Installation**: Check "GridBoss Connected" during setup
2. **Existing Installation**: Configure → Options → Update Settings → Check "GridBoss Connected"
3. **Requirements**: 
   - LuxPower inverter
   - Firmware code IAAB
   - GridBoss option enabled

#### Options Flow Menu Structure:
1. **Manage Dongles**
   - Add new dongle (with connectivity test)
   - Remove existing dongle
   - Update dongle IP addresses

2. **Update Settings**
   - Configure update intervals
   - Enable/Disable GridBoss

3. **Check Status**
   - View dongle connectivity
   - See firmware versions
   - Review setup errors
   - Monitor entity counts

### 🚀 Usage Notes

#### GridBoss Features:
- **Monitor**: Track power flow across all phases and loads
- **Control**: Manage generator, smart loads, and AC coupling
- **Schedule**: Set time-based operations for loads and systems
- **Optimize**: Configure power limits and priorities

#### Firmware Updates:
- Updates shown for all dongles automatically
- Click "Install" to begin update
- Progress shown in real-time
- Dongle will reboot during update process

#### Sync Settings Feature:
- Enable via `switch.combined_sync_settings`
- Monitor status via `sensor.combined_sync_status`
- Automatically syncs settings across all parallel inverters
- Prevents manual configuration drift between inverters

#### Adding Dongles:
1. Go to Settings → Devices & Services
2. Find Monitor My Solar → Configure
3. Choose "Manage Dongles" → "Add new dongle"
4. Enter dongle ID (e.g., `dongle-12:34:56:78:90:12`)
5. System will test connectivity before adding


### 📋 Requirements
- MQTT integration configured
- Valid dongle IDs in format `dongle-XX:XX:XX:XX:XX:XX`
- Dongle IP address configured for firmware updates
- Firmware code IAAB for GridBoss features

### 🙏 Acknowledgments
Thanks to all users who reported issues and provided feedback for multi-inverter setups!




## Version 3.0.0 - GridBoss Support & Enhanced Multi-Inverter Features

### Minimum Requirements include the dongle Firmware 3.0.0> if your dongle is below this then a OTA update will be required. 
- if you do not update your dongle before 02/07/2025 you will need to contact us for a upgrade path 
- OTA updates stop working on FW Below 3.0.0 on the data above. 

### ⚠️ Breaking Changes
- UI version entities removed (no longer needed)
- Update entities changed from brand-specific to dongle-specific
- `current_ui_versions` attribute removed from coordinator

# Migration Guide from v2.x to v3.0.0

## Important: After updating to v3.0.0

If you're upgrading from a previous version and see errors like:
```
AttributeError: 'MonitorMySolar' object has no attribute 'current_ui_versions'
```

You need to:

1. **Restart Home Assistant** - This ensures all code changes are loaded
2. If still having issues:
   - Remove the integration (your settings will be preserved)
   - Restart Home Assistant
   - Re-add the integration with the same dongle IDs

## What Changed in v3.0.0

- UI version tracking has been removed (only firmware versions are tracked)
- Update entities are now per-dongle instead of per-brand
- GridBoss support added for firmware code IAAB
- Improved multi-dongle management

## Breaking Changes

- `current_ui_versions` attribute removed from coordinator
- Update entities changed from brand-specific to dongle-specific

## Notes

- Your entity history will be preserved
- All settings will remain intact
- The integration title will update to show "Inverter" or "Inverters" based on dongle count


### 🎯 Major Features



#### 1. **GridBoss Support (BETA)**
- ✨ Full integration for GridBoss distribution units (firmware code IAAB)
- 📊 Comprehensive monitoring of voltage, current, power, and energy across all phases
- ⚡ Smart load control for up to 6 configurable loads with scheduling
- 🔌 Generator integration with startup/shutdown control
- ☀️ AC coupling support for monitoring external solar systems
- 📈 68 new sensors for real-time monitoring
- 🔧 17 switches for system control
- ⏰ 48 time entities for scheduling
- 🎛️ 56 number entities for configuration

#### 2. **Simplified Firmware Updates**
- 🚀 Firmware update entity now available for all dongles (not brand-specific)
- 📊 Real-time progress tracking with percentage display
- 🔄 WebSocket monitoring for update progress during dongle reboot
- ❌ Fixed "Unknown error" in update entity UI
- 📝 Proper release notes display with changelog support

#### 3. **Advanced Dongle Management**
- ✨ Add or remove dongles after installation via the Options flow
- 🔧 No need to delete and recreate the integration when adding parallel inverters
- 🔍 Live connectivity testing when adding new dongles
- 🔄 Automatic integration reload after dongle changes

#### 4. **Inverter Synchronization (Beta) **
- 🔄 New sync settings switch for automatic inverter synchronization
- 📊 Sync status sensor showing real-time synchronization state
- ⚡ Automatic detection and correction of out-of-sync settings
- 📝 Detailed sync history tracking with timestamps

#### 5. **Enhanced Status Monitoring**
- 📊 New "Check Status" option in configuration showing:
  - Connection status for each dongle (✅ Connected / ❌ Not responding)
  - Firmware versions and codes
  - Total entity count
  - Setup errors and warnings
- 🔍 Sync status sensor with detailed attributes:
  - Out-of-sync settings with ❌ indicators
  - Synced settings sample with ✅ indicators
  - Last check timestamp
  - Individual dongle values for each setting

#### 6. **Entity Filtering by Firmware Code**
- 🎯 All settings entities (switches, numbers, time, select) now respect firmware codes
- 🔍 Entities only created when firmware code matches requirements
- 🚫 Prevents incompatible entities from being created

### 🐛 Bug Fixes

#### 1. **GridBoss & Update Entity Fixes**
- Fixed "Unknown error" when viewing update entities
- Fixed incorrect method name `release_summary` → `release_notes()`
- Fixed missing `UpdateDeviceClass.FIRMWARE` declaration
- Removed problematic AwesomeVersion dependency
- Fixed version comparison logic
- Fixed entity creation to check firmware codes properly
- Fixed MQTT topic subscriptions for GridBoss data
- Removed UI version tracking (only firmware versions now)

#### 2. **Combined Entity Fixes**
- Fixed double "combined" prefix in sync settings entity ID
- Fixed combined switches showing as unavailable on startup
- Fixed combined entity attributes not updating when individual dongles change
- Fixed combined entities looking for MQTT data instead of aggregating from source entities
- Fixed entity ID generation consistency across all combined entity types

#### 3. **Callback & Async Issues**
- Fixed `TypeError: 'NoneType' object is not callable` errors in switches, selects, and time entities
- Fixed incorrect usage of `call_soon_threadsafe` with method calls
- Fixed async/sync callback mixing issues

#### 4. **MQTT Response Handling**
- Fixed dongle ID format mismatches in multi-dongle responses
- Improved response matching for different dongle ID formats (colons vs underscores)
- Added comprehensive logging for multi-dongle operations
- Fixed missing responses from inverters during combined operations

#### 5. **Firmware Update Fixes**
- Fixed update entities showing as "Unavailable"
- Fixed WebSocket firmware update progress parsing
- Changed firmware updates to use HTTP API instead of MQTT
- Added proper error detection for failed updates

### 🔧 Technical Improvements

#### 1. **GridBoss Implementation**
- GridBoss entities integrated into LuxPower brand section
- All GridBoss entities tagged with `allowed_firmware_codes: ["IAAB"]`
- Dynamic MQTT subscriptions based on configuration:
  - `gridboss_inputbank1` - Real-time monitoring
  - `gridboss_inputbank2` - Frequency and mode data
  - `gridboss_holdbank1` - Control settings
- Added GridBoss option to config flow

#### 2. **Update Process Improvements**
- Simplified to basic version comparison
- Uses Home Assistant's built-in version comparison
- Progress monitoring via WebSocket during updates
- Better error messages and logging

#### 3. **Entity State Management**
- Improved state update handling for all entity types
- Enhanced availability checking during entity initialization
- Added retry logic for entity initialization

#### 4. **Error Tracking**
- Added comprehensive error tracking during setup
- Errors are now visible in the configuration flow
- Better error messages for connection issues
- Detailed logging for troubleshooting

#### 5. **Configuration Flow Enhancements**
- New menu-based options flow
- Clearer navigation and user feedback
- Live validation of dongle connections
- Improved translations and help text

### 📝 Configuration Updates

#### GridBoss Setup:
1. **New Installation**: Check "GridBoss Connected" during setup
2. **Existing Installation**: Configure → Options → Update Settings → Check "GridBoss Connected"
3. **Requirements**: 
   - LuxPower inverter
   - Firmware code IAAB
   - GridBoss option enabled

#### Options Flow Menu Structure:
1. **Manage Dongles**
   - Add new dongle (with connectivity test)
   - Remove existing dongle
   - Update dongle IP addresses

2. **Update Settings**
   - Configure update intervals
   - Enable/Disable GridBoss

3. **Check Status**
   - View dongle connectivity
   - See firmware versions
   - Review setup errors
   - Monitor entity counts

### 🚀 Usage Notes

#### GridBoss Features:
- **Monitor**: Track power flow across all phases and loads
- **Control**: Manage generator, smart loads, and AC coupling
- **Schedule**: Set time-based operations for loads and systems
- **Optimize**: Configure power limits and priorities

#### Firmware Updates:
- Updates shown for all dongles automatically
- Click "Install" to begin update
- Progress shown in real-time
- Dongle will reboot during update process

#### Sync Settings Feature:
- Enable via `switch.combined_sync_settings`
- Monitor status via `sensor.combined_sync_status`
- Automatically syncs settings across all parallel inverters
- Prevents manual configuration drift between inverters

#### Adding Dongles:
1. Go to Settings → Devices & Services
2. Find Monitor My Solar → Configure
3. Choose "Manage Dongles" → "Add new dongle"
4. Enter dongle ID (e.g., `dongle-12:34:56:78:90:12`)
5. System will test connectivity before adding


### 📋 Requirements
- MQTT integration configured
- Valid dongle IDs in format `dongle-XX:XX:XX:XX:XX:XX`
- Dongle IP address configured for firmware updates
- Firmware code IAAB for GridBoss features

### 🙏 Acknowledgments
Thanks to all users who reported issues and provided feedback for multi-inverter setups!


