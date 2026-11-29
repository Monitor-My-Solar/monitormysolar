/*
 * Monitor My Solar — Working Mode card for Home Assistant.
 *
 * Shows the inverter's working mode for the day the same way the MMS web
 * dashboard does, and lets you edit it:
 *   - the 48 half-hour schedule slots (paint a mode across slots, then save),
 *   - each mode's on/off switch,
 *   - each mode's time windows (and the dongle's Hold windows when present).
 * Everything updates live from the integration's entities.
 *
 * Only modes this inverter has are shown: the integration only creates the
 * entities a model supports, so "entity exists" means "mode supported".
 * A mode whose switch is off is drawn faded and striped ("set but off").
 *
 * Config:
 *   type: custom:mms-working-mode-card
 *   entity_prefix: my_dongle   # optional; auto-detected when there is one dongle
 *   title: Working mode         # optional
 *   editable: true              # optional, default true
 */

const SLOT_COUNT = 48;

// Slot select option label -> mode id (the integration's Time0..47 selects).
const SLOT_OPTIONS = {
  "Does Not Operate": "self_use",
  "AC Charge": "ac_charge",
  "PV Charge": "pv_charge",
  Discharge: "force_discharge",
};
const MODE_TO_OPTION = Object.fromEntries(Object.entries(SLOT_OPTIONS).map(([k, v]) => [v, k]));

// Colours match the MMS web dashboard's working-mode timeline.
const MODES = [
  { id: "self_use", label: "Self consumption", color: "#60a5fa", slot: true },
  {
    id: "ac_charge",
    label: "AC charge",
    color: "#4ade80",
    slot: true,
    enable: "accharge",
    windows: [
      ["acchgstart", "acchgend"],
      ["acchgstart1", "acchgend1"],
      ["acchgstart2", "acchgend2"],
    ],
  },
  {
    id: "pv_charge",
    label: "PV charge",
    color: "#facc15",
    slot: true,
    enable: "forcedchg",
    windows: [
      ["chgfirststart", "chgfirstend"],
      ["chgfirststart1", "chgfirstend1"],
      ["chgfirststart2", "chgfirstend2"],
    ],
  },
  {
    id: "force_discharge",
    label: "Forced discharge",
    color: "#c084fc",
    slot: true,
    enable: "forceddischg",
    windows: [
      ["forceddischgstart", "forceddischgend"],
      ["forceddischgstart1", "forceddischgend1"],
      ["forceddischgstart2", "forceddischgend2"],
    ],
  },
  { id: "peak_shaving", label: "Grid peak shaving", color: "#f472b6", enable: "ubgridpeakshaving", windows: [] },
  {
    id: "ac_first",
    label: "AC first",
    color: "#fb923c",
    windows: [
      ["acfirststart", "acfirstend"],
      ["acfirststart1", "acfirstend1"],
      ["acfirststart2", "acfirstend2"],
    ],
  },
  {
    id: "hold",
    label: "Hold (no discharge)",
    color: "#2dd4bf",
    enable: "holdenable",
    windows: [
      ["hold1start", "hold1end"],
      ["hold2start", "hold2end"],
      ["hold3start", "hold3end"],
    ],
  },
];
const MODE_BY_ID = Object.fromEntries(MODES.map((m) => [m.id, m]));

const pad = (n) => String(n).padStart(2, "0");
const slotTime = (i) => `${pad(Math.floor(i / 2))}:${i % 2 ? "30" : "00"}`;
const toMinutes = (hhmm) => {
  const m = /^(\d{1,2}):(\d{2})/.exec(String(hhmm || ""));
  return m ? Number(m[1]) * 60 + Number(m[2]) : null;
};
const minToHhmm = (m) => `${pad(Math.floor(m / 60) % 24)}:${pad(m % 60)}`;
const hhmm = (v) => {
  const m = /^(\d{1,2}):(\d{2})/.exec(String(v || ""));
  return m ? `${pad(m[1])}:${m[2]}` : "";
};

class MmsWorkingModeCard extends HTMLElement {
  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    this._config = { editable: true, title: "Working mode", ...(config || {}) };
    this._pending = {}; // slot index -> mode id (unsaved paint)
    this._brush = null;
    this._busy = false;
    this._error = "";
    this._confirmAction = null; // edit waiting for "Change anyway" while MMS manages the battery
    this._ackManaged = false; // user accepted the risk for this card (until the page reloads)
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._signature = "";
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const sig = this._stateSignature();
    if (sig === this._signature) return;
    this._signature = sig;
    // Don't redraw under a focused time input: the user is typing.
    if (this.shadowRoot && this.shadowRoot.activeElement?.tagName === "INPUT") {
      this._deferred = true;
      return;
    }
    this._render();
  }

  getCardSize() {
    return 6;
  }

  // ---- entity helpers -------------------------------------------------------

  _prefix() {
    if (this._config?.entity_prefix !== undefined && this._config.entity_prefix !== null) {
      return String(this._config.entity_prefix).replace(/_$/, "");
    }
    if (this._autoPrefix !== undefined) return this._autoPrefix;
    const hass = this._hass;
    if (!hass) return null;
    for (const eid of Object.keys(hass.states)) {
      const m = /^select\.(?:(.+)_)?time0$/.exec(eid);
      if (!m) continue;
      const reg = hass.entities?.[eid];
      if (reg && reg.platform && reg.platform !== "monitormysolar") continue;
      this._autoPrefix = m[1] || "";
      return this._autoPrefix;
    }
    return null;
  }

  _eid(platform, suffix) {
    const p = this._prefix();
    if (p === null) return null;
    return p ? `${platform}.${p}_${suffix}` : `${platform}.${suffix}`;
  }

  _state(platform, suffix) {
    const eid = this._eid(platform, suffix);
    return eid ? this._hass?.states?.[eid] : undefined;
  }

  _usable(st) {
    return st && st.state !== "unavailable" && st.state !== "unknown";
  }

  _stateSignature() {
    const hass = this._hass;
    if (!hass || this._prefix() === null) return "none";
    const parts = [];
    for (let i = 0; i < SLOT_COUNT; i++) parts.push(this._state("select", `time${i}`)?.state);
    for (const m of MODES) {
      if (m.enable) parts.push(this._state("switch", m.enable)?.state);
      for (const [s, e] of m.windows || []) {
        parts.push(this._state("time", s)?.state, this._state("time", e)?.state);
      }
    }
    parts.push(this._managedState()?.state, this._holdState()?.state, this._state("sensor", "hold_ends")?.state);
    return parts.join("|");
  }

  _managedState() {
    return this._state("sensor", "control_mode");
  }

  _holdState() {
    return this._state("sensor", "hold_state");
  }

  // ---- model ----------------------------------------------------------------

  _model() {
    const slots = [];
    for (let i = 0; i < SLOT_COUNT; i++) {
      const st = this._state("select", `time${i}`);
      slots.push(this._usable(st) ? SLOT_OPTIONS[st.state] || "self_use" : null);
    }
    const hasSlots = slots.some((s) => s !== null);
    const modes = [];
    for (const m of MODES) {
      const enableSt = m.enable ? this._state("switch", m.enable) : undefined;
      const windows = (m.windows || [])
        .map(([s, e], idx) => {
          const sSt = this._state("time", s);
          const eSt = this._state("time", e);
          if (!sSt || !eSt) return null;
          return { idx, start: hhmm(sSt.state), end: hhmm(eSt.state), startEid: sSt.entity_id, endEid: eSt.entity_id };
        })
        .filter(Boolean);
      const supported =
        m.id === "self_use" ? hasSlots : (m.slot && hasSlots && !!enableSt) || !!enableSt || windows.length > 0;
      if (!supported) continue;
      modes.push({
        ...m,
        enabled: m.enable ? enableSt?.state === "on" : true,
        enableEid: enableSt?.entity_id,
        windowsState: windows,
      });
    }
    return { slots, hasSlots, modes };
  }

  /**
   * Split the day into segments where the set of modes is constant. A minute
   * belongs to a mode when its schedule slot says so or one of the mode's
   * windows covers it. Each layer records where it came from (slot / window N)
   * and whether that mode's switch is off. Pending (unsaved) paint is shown.
   */
  _segments(model) {
    const cuts = new Set([0, 1440]);
    if (model.hasSlots) for (let i = 1; i < SLOT_COUNT; i++) cuts.add(i * 30);
    const wins = [];
    for (const m of model.modes) {
      for (const w of m.windowsState) {
        const s = toMinutes(w.start);
        const e = toMinutes(w.end);
        if (s === null || e === null || s === e) continue;
        cuts.add(s);
        cuts.add(e);
        wins.push({ mode: m.id, s, e, label: `window ${w.idx + 1}` });
      }
    }
    const inWin = (w, t) => (w.e > w.s ? t >= w.s && t < w.e : t >= w.s || t < w.e);
    const points = [...cuts].sort((a, b) => a - b);
    const segs = [];
    for (let k = 0; k < points.length - 1; k++) {
      const from = points[k];
      const to = points[k + 1];
      const byMode = new Map();
      const add = (mode, via) => {
        if (!byMode.has(mode)) byMode.set(mode, []);
        byMode.get(mode).push(via);
      };
      if (model.hasSlots) {
        const i = Math.floor(from / 30);
        const slotMode = this._pending[i] ?? model.slots[i];
        if (slotMode && slotMode !== "self_use") add(slotMode, "schedule slot");
      }
      for (const w of wins) if (inWin(w, from)) add(w.mode, w.label);
      const layers = [...byMode.entries()].map(([mode, via]) => ({
        mode,
        via,
        off: !this._enabledFor(model, mode),
      }));
      // Switched-on modes first, so the bar reads "what happens" at a glance.
      layers.sort((a, b) => Number(a.off) - Number(b.off));
      const key = layers.map((l) => `${l.mode}:${l.off}:${l.via.join("/")}`).join("|");
      const prev = segs[segs.length - 1];
      if (prev && prev.key === key) prev.to = to;
      else segs.push({ from, to, layers, key });
    }
    return segs;
  }

  _enabledFor(model, modeId) {
    if (modeId === "self_use") return true;
    const m = model.modes.find((x) => x.id === modeId);
    return m ? m.enabled : false;
  }

  // ---- actions --------------------------------------------------------------

  /** MMS is managing the battery (cloud planner or a plan running on the dongle). */
  _mmsManaged() {
    const st = this._managedState();
    return this._usable(st) && (st.state === "mms_cloud" || st.state === "mms_plan");
  }

  /**
   * Run an edit, but while MMS manages the battery ask first: the plan owns
   * these settings and a manual change can upset it or be overwritten. Once
   * the user says "Change anyway" the card stops asking until the page reloads.
   */
  _guard(action) {
    if (this._mmsManaged() && !this._ackManaged) {
      this._confirmAction = action;
      this._render();
      return;
    }
    action();
  }

  async _call(domain, service, data) {
    this._busy = true;
    this._error = "";
    this._render();
    try {
      await this._hass.callService(domain, service, data);
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy = false;
      this._render();
    }
  }

  async _saveSlots() {
    const entries = Object.entries(this._pending);
    if (!entries.length) return;
    this._busy = true;
    this._error = "";
    this._render();
    try {
      // One write per slot; the dongle confirms each and the entities update.
      for (const [i, mode] of entries) {
        const eid = this._eid("select", `time${i}`);
        await this._hass.callService("select", "select_option", { entity_id: eid, option: MODE_TO_OPTION[mode] });
        delete this._pending[i];
      }
      this._brush = null;
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy = false;
      this._render();
    }
  }

  _paint(i) {
    if (!this._brush || !this._config.editable) return;
    const current = this._model().slots[i];
    if (current === this._brush) delete this._pending[i];
    else this._pending[i] = this._brush;
    this._render();
  }

  // ---- render ---------------------------------------------------------------

  _render() {
    if (!this.shadowRoot) return;
    this._deferred = false;
    const hass = this._hass;
    const cfg = this._config || {};
    if (!hass) {
      this.shadowRoot.innerHTML = "";
      return;
    }
    if (this._prefix() === null) {
      this.shadowRoot.innerHTML = `${STYLE}<ha-card header="${esc(cfg.title)}"><div class="body muted">
        No Monitor My Solar schedule entities found. Set <code>entity_prefix</code> to your dongle's entity prefix.
      </div></ha-card>`;
      return;
    }

    const model = this._model();
    const editable = cfg.editable !== false;
    const nowMin = new Date().getHours() * 60 + new Date().getMinutes();
    // status.control.managed_by (dongle firmware with the control block):
    // local | mms_plan (the dongle runs an MMS plan) | mms_cloud (MMS claims it).
    const managed = this._managedState();
    const confirmNote = this._confirmAction
      ? `<div class="note confirm" role="alertdialog">
          <strong>${
            managed?.state === "mms_plan"
              ? "A Monitor My Solar battery plan is running on this dongle."
              : "Your battery is managed by Monitor My Solar energy management."
          }</strong>
          Changing these settings yourself can upset the plan, and the plan may change them back. Change them anyway?
          <div class="row"><button class="primary" data-action="confirm">Change anyway</button>
          <button data-action="confirm-cancel">Cancel</button></div>
        </div>`
      : "";
    const managedNote = confirmNote
      ? confirmNote
      : this._usable(managed) && managed.state !== "local"
        ? `<div class="note">${
            managed.state === "mms_plan"
              ? "A Monitor My Solar battery plan is running on this dongle. Changes you make here may be replaced by the plan."
              : managed.state === "mms_cloud"
                ? "Your Monitor My Solar battery plan is managing these settings. Changes you make here may be replaced at the next plan update."
                : `These settings are managed elsewhere (${esc(managed.state)}). Changes you make here may be replaced.`
          }</div>`
        : "";
    const hold = this._holdState();
    const holdEnds = this._state("sensor", "hold_ends");
    const holdNote =
      this._usable(hold) && hold.state === "holding"
        ? `<div class="note hold">Hold is active: the battery is not discharging${
            this._usable(holdEnds) && holdEnds.state ? ` until ${esc(holdEnds.state)}` : ""
          }.</div>`
        : this._usable(hold) && (hold.state === "override" || hold.state === "blocked")
          ? `<div class="note hold">Hold is ${
              hold.state === "override"
                ? "paused for this window because the discharge limit was changed"
                : "blocked: the inverter refused it"
            }.</div>`
          : "";

    // ONE bar for the whole day: what the inverter does at each minute, from
    // the 48 schedule slots AND every mode's time windows together (the same
    // picture the MMS web timeline draws). Overlapping modes split the height.
    const segments = this._segments(model);
    const nowPct = (nowMin / 1440) * 100;
    const bar = segments
      .map((seg) => {
        const left = (seg.from / 1440) * 100;
        const width = ((seg.to - seg.from) / 1440) * 100;
        const layers = seg.layers.length ? seg.layers : [{ mode: "self_use", off: false, via: [] }];
        const title = `${minToHhmm(seg.from)}–${minToHhmm(seg.to)} · ${layers
          .map((l) => `${MODE_BY_ID[l.mode].label}${l.off ? " (switched off)" : ""}${l.via.length ? ` [${l.via.join(", ")}]` : ""}`)
          .join(" + ")}`;
        return `<div class="seg" style="left:${left}%;width:${width}%" title="${esc(title)}">${layers
          .map((l) => `<div class="layer${l.off ? " off" : ""}" style="--c:${MODE_BY_ID[l.mode].color}"></div>`)
          .join("")}</div>`;
      })
      .join("");
    // Transparent half-hour grid on top, only for painting the slot schedule.
    const grid = model.hasSlots
      ? Array.from({ length: SLOT_COUNT }, (_, i) => {
          const pending = this._pending[i];
          return `<div class="cell${this._brush ? " paintable" : ""}${pending ? " pending" : ""}" data-slot="${i}"${
            pending ? ` style="--c:${MODE_BY_ID[pending].color}"` : ""
          }></div>`;
        }).join("")
      : "";

    // Brush chips
    const pendingCount = Object.keys(this._pending).length;
    const brushes =
      editable && model.hasSlots
        ? `<div class="row brushes">
            <span class="muted">Paint the half-hour schedule:</span>
            ${model.modes
              .filter((m) => m.slot)
              .map(
                (m) => `<button class="chip${this._brush === m.id ? " active" : ""}" data-brush="${m.id}"
                  style="--c:${m.color}" ${this._busy ? "disabled" : ""}>${esc(m.label)}</button>`,
              )
              .join("")}
            ${
              pendingCount
                ? `<button class="primary" data-action="save" ${this._busy ? "disabled" : ""}>Save ${pendingCount} slot${
                    pendingCount === 1 ? "" : "s"
                  }</button>
                   <button data-action="cancel" ${this._busy ? "disabled" : ""}>Cancel</button>`
                : ""
            }
          </div>`
        : "";

    // Mode list
    const modeList = model.modes
      .filter((m) => m.id !== "self_use")
      .map((m) => {
        const toggle = m.enableEid
          ? `<label class="toggle"><input type="checkbox" data-enable="${m.enableEid}" ${m.enabled ? "checked" : ""}
              ${editable && !this._busy ? "" : "disabled"}><span>${m.enabled ? "On" : "Off"}</span></label>`
          : "";
        const wins = m.windowsState
          .map((w) => {
            const unused = w.start === w.end;
            return `<div class="win">
              <span class="muted">Window ${w.idx + 1}</span>
              <input type="time" data-time="${w.startEid}" value="${w.start}" ${editable && !this._busy ? "" : "disabled"}>
              <span>–</span>
              <input type="time" data-time="${w.endEid}" value="${w.end}" ${editable && !this._busy ? "" : "disabled"}>
              ${unused ? `<span class="muted small">not used</span>` : ""}
            </div>`;
          })
          .join("");
        return `<div class="mode">
          <div class="mode-head"><span class="dot" style="--c:${m.color}"></span>
            <span class="name">${esc(m.label)}</span>${toggle}</div>
          ${wins}
        </div>`;
      })
      .join("");

    const legend = model.modes
      .map((m) => `<span class="leg"><span class="dot" style="--c:${m.color}"></span>${esc(m.label)}</span>`)
      .join("");

    this.shadowRoot.innerHTML = `${STYLE}
      <ha-card header="${esc(cfg.title)}">
        <div class="body">
          ${managedNote}${holdNote}
          <div class="bar-wrap"><div class="bar">${bar}</div>
            ${grid ? `<div class="grid">${grid}</div>` : ""}
            <div class="now" style="left:${nowPct}%" title="Now"></div></div>
          <div class="hours">${[0, 3, 6, 9, 12, 15, 18, 21, 24]
            .map((h) => `<span style="left:${(h / 24) * 100}%">${pad(h % 24)}:00</span>`)
            .join("")}</div>
          <div class="legend">${legend}<span class="leg"><span class="dot off-dot"></span>Switched off</span></div>
          ${brushes}
          ${this._error ? `<div class="error" role="alert">${esc(this._error)}</div>` : ""}
          <div class="modes">${modeList}</div>
        </div>
      </ha-card>`;

    this._bind();
  }

  _bind() {
    const root = this.shadowRoot;
    root.querySelectorAll("[data-brush]").forEach((el) =>
      el.addEventListener("click", () => {
        const pick = this._brush === el.dataset.brush ? null : el.dataset.brush;
        const apply = () => {
          this._brush = pick;
          this._render();
        };
        if (pick) this._guard(apply);
        else apply();
      }),
    );
    let painting = false;
    root.querySelectorAll("[data-slot]").forEach((el) => {
      el.addEventListener("pointerdown", (ev) => {
        if (!this._brush) return;
        painting = true;
        ev.preventDefault();
        this._paint(Number(el.dataset.slot));
      });
      el.addEventListener("pointerenter", () => {
        if (painting) this._paint(Number(el.dataset.slot));
      });
    });
    root.addEventListener("pointerup", () => (painting = false), { once: true });
    root.querySelector('[data-action="save"]')?.addEventListener("click", () => this._saveSlots());
    root.querySelector('[data-action="confirm"]')?.addEventListener("click", () => {
      const action = this._confirmAction;
      this._confirmAction = null;
      this._ackManaged = true;
      if (action) action();
      else this._render();
    });
    root.querySelector('[data-action="confirm-cancel"]')?.addEventListener("click", () => {
      this._confirmAction = null;
      this._render(); // puts a toggled switch / edited time back to the real value
    });
    root.querySelector('[data-action="cancel"]')?.addEventListener("click", () => {
      this._pending = {};
      this._brush = null;
      this._render();
    });
    root.querySelectorAll("[data-enable]").forEach((el) =>
      el.addEventListener("change", () => {
        const on = el.checked;
        this._guard(() => this._call("switch", on ? "turn_on" : "turn_off", { entity_id: el.dataset.enable }));
      }),
    );
    root.querySelectorAll("[data-time]").forEach((el) => {
      el.addEventListener("change", () => {
        if (!el.value) return;
        const value = el.value;
        this._guard(() => this._call("time", "set_value", { entity_id: el.dataset.time, time: `${value}:00` }));
      });
      el.addEventListener("blur", () => {
        if (this._deferred) this._render();
      });
    });
  }
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

const STYLE = `<style>
  .body { padding: 0 16px 16px; display: flex; flex-direction: column; gap: 10px; }
  .muted { color: var(--secondary-text-color); }
  .small { font-size: 0.8em; }
  .note { padding: 8px 10px; border-radius: 8px; background: var(--secondary-background-color);
    border-left: 4px solid var(--primary-color); font-size: 0.9em; }
  .note.hold { border-left-color: #2dd4bf; }
  .note.confirm { border-left-color: var(--warning-color, #f59e0b); display: flex; flex-direction: column; gap: 6px; }
  .error { color: var(--error-color); font-size: 0.9em; }
  .bar-wrap { position: relative; }
  .bar { position: relative; height: 38px; border-radius: 6px; overflow: hidden; background: #60a5fa; }
  .seg { position: absolute; top: 0; bottom: 0; display: flex; flex-direction: column;
    border-right: 1px solid rgba(0,0,0,0.08); }
  .layer { flex: 1; background: var(--c); }
  .layer.off { background: repeating-linear-gradient(135deg, var(--c) 0 4px, rgba(255,255,255,0.55) 4px 8px); }
  .grid { position: absolute; inset: 0; display: grid; grid-template-columns: repeat(48, 1fr); touch-action: none; }
  .cell { pointer-events: none; }
  .cell.paintable { pointer-events: auto; cursor: crosshair; }
  .cell.paintable:hover { box-shadow: inset 0 0 0 2px var(--primary-text-color); }
  .cell.pending { box-shadow: inset 0 0 0 2px var(--primary-text-color); }
  .now { position: absolute; top: -3px; bottom: -3px; width: 2px; background: var(--error-color); pointer-events: none; }
  .hours { position: relative; height: 14px; font-size: 0.7em; color: var(--secondary-text-color); }
  .hours span { position: absolute; transform: translateX(-50%); }
  .hours span:first-child { transform: none; }
  .hours span:last-child { transform: translateX(-100%); }
  .legend { display: flex; flex-wrap: wrap; gap: 10px; font-size: 0.8em; }
  .leg { display: inline-flex; align-items: center; gap: 4px; }
  .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--c); display: inline-block; }
  .off-dot { background: repeating-linear-gradient(135deg, var(--secondary-text-color) 0 2px, transparent 2px 4px); }
  .row { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
  button { font: inherit; padding: 4px 10px; border-radius: 14px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); color: var(--primary-text-color); cursor: pointer; }
  button:disabled { opacity: 0.5; cursor: default; }
  .chip { border-left: 6px solid var(--c); }
  .chip.active { background: var(--c); color: #111; }
  .primary { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
  .modes { display: flex; flex-direction: column; gap: 10px; }
  .mode { border: 1px solid var(--divider-color); border-radius: 8px; padding: 8px 10px; display: flex;
    flex-direction: column; gap: 6px; }
  .mode-head { display: flex; align-items: center; gap: 8px; }
  .name { flex: 1; font-weight: 500; }
  .toggle { display: inline-flex; align-items: center; gap: 4px; font-size: 0.85em; }
  .win { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: 0.9em; }
  input[type=time] { font: inherit; padding: 2px 4px; border: 1px solid var(--divider-color); border-radius: 4px;
    background: var(--card-background-color); color: var(--primary-text-color); }
</style>`;

if (!customElements.get("mms-working-mode-card")) {
  customElements.define("mms-working-mode-card", MmsWorkingModeCard);
}
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "mms-working-mode-card")) {
  window.customCards.push({
    type: "mms-working-mode-card",
    name: "Monitor My Solar Working Mode",
    description: "The inverter's working mode for the day: schedule slots, mode switches and time windows. Editable.",
  });
}
