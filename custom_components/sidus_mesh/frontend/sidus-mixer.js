import { EDITOR_STYLE, EffectEditor } from "./effect-editor.js";
import {
  PATTERN_TYPE,
  createElement,
  kelvinToCssColor,
  toCssColor,
  toDots,
  toLoopingGradient,
  toPatternGradient,
} from "./helpers.js";

const PLATFORM = "sidus_mesh";
const PRESET_COUNT = 8;
const HOLD_MS = 600;
const INTENT_MS = 3000;
const MAX_SPEED = 640;
const BAR_LENGTH_CM = 120;
const STORAGE_KEY = "sidus_mixer_presets";

const COLORS = [
  ["Rot", 0, 100],
  ["Orange", 25, 100],
  ["Gelb", 50, 100],
  ["Grün", 120, 100],
  ["Türkis", 165, 100],
  ["Cyan", 185, 100],
  ["Blau", 230, 100],
  ["Violett", 270, 100],
  ["Magenta", 300, 100],
  ["Pink", 335, 80],
];
const WHITES = [
  ["Kerze", 2000],
  ["Warm", 3200],
  ["Tageslicht", 5600],
  ["Kalt", 9000],
];

const BUILT_IN_PIXEL_EFFECTS = {
  "Pixel: Color fade": { type: "color_fade", colors: [[0, 0], [120, 100]] },
  "Pixel: Color cycle": { type: "color_cycle", colors: [[0, 0], [120, 100]] },
  "Pixel: One pixel chase": { type: "one_pixel_chase", colors: [[120, 100]] },
  "Pixel: Two pixel chase": {
    type: "two_pixel_chase",
    colors: [[120, 100], [240, 100]],
  },
  "Pixel: Three pixel chase": {
    type: "three_pixel_chase",
    colors: [[120, 100], [240, 100], [0, 100]],
  },
  "Pixel: Rainbow": {
    type: "rainbow",
    colors: [[0, 100], [60, 100], [120, 100], [180, 100], [240, 100], [300, 100]],
  },
  "Pixel: Fire": { type: "fire", colors: [[10, 100], [35, 100], [20, 100]] },
};
const LIGHT_EFFECT_COLORS = [
  [/fire(?!work)|candle/i, [[15, 100], [35, 90]]],
  [/cop/i, [[0, 100], [230, 100]]],
  [/club|party|chase|fireworks/i, [[300, 100], [185, 100], [50, 100]]],
  [/explosion|welding/i, [[30, 80], [210, 30]]],
  [/tv/i, [[210, 60], [230, 80]]],
];

const FLASHES = [
  { key: "strobe", label: "Strobe", look: { effect: "Strobe" } },
  {
    key: "blinder",
    label: "Blinder",
    look: { color_temp_kelvin: 5600, brightness: 255 },
  },
  { key: "turbo", label: "Turbo", speed: MAX_SPEED },
  { key: "blackout", label: "Blackout", look: null },
];
const TABS = [
  ["own", "Eigene"],
  ["pixel", "Pixel"],
  ["light", "Licht-FX"],
];

const STYLE = `
  :host { display: block; --accent: var(--sidus-mixer-accent, #a78bfa); }
  * { box-sizing: border-box; }
  .mixer {
    background: #161616; color: #ececf1; padding: 16px; border-radius: 16px;
    font-family: var(--primary-font-family, system-ui, sans-serif);
    display: grid; gap: 20px; max-width: 1280px; margin: 0 auto;
    -webkit-user-select: none; user-select: none;
  }
  button {
    font: inherit; color: inherit; border: 0; cursor: pointer;
    touch-action: manipulation; -webkit-tap-highlight-color: transparent;
  }
  button:focus-visible, input:focus-visible {
    outline: 2px solid var(--accent); outline-offset: 3px;
  }
  h2 { font-size: 13px; font-weight: 600; margin: 0; color: #a3a3ad; }
  .bars { display: grid; gap: 12px; }
  .bar {
    background: #1f1f22; border-radius: 14px; padding: 12px 14px 14px;
    display: grid; gap: 10px; text-align: left; opacity: .5;
    box-shadow: inset 0 0 0 1px transparent; transition: opacity .15s;
  }
  .bar[aria-pressed="true"] { opacity: 1; box-shadow: inset 0 0 0 1px var(--accent); }
  .bar-info { display: flex; gap: 12px; align-items: baseline; font-size: 14px; }
  .bar-info strong { font-weight: 600; }
  .bar-look { color: #a3a3ad; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .bar-battery { color: #a3a3ad; font-variant-numeric: tabular-nums; }
  .tube { height: 18px; border-radius: 9px; background-color: #0b0b0c; overflow: hidden; }
  .glow { height: 100%; background-size: 200% 100%; }
  .main { display: grid; gap: 20px; }
  .panel { display: grid; gap: 12px; align-content: start; min-width: 0; }
  .panel-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 36px; }
  .tabs { display: flex; gap: 4px; background: #1f1f22; padding: 4px; border-radius: 10px; }
  .tabs button { background: none; padding: 7px 12px; border-radius: 7px; font-size: 13px; color: #a3a3ad; }
  .tabs button[aria-selected="true"] { background: #34343a; color: #fff; }
  .pads { display: grid; gap: 8px; grid-template-columns: repeat(auto-fill, minmax(104px, 1fr)); }
  .colors .pads { grid-template-columns: repeat(5, 1fr); }
  .colors .whites { grid-template-columns: repeat(4, 1fr); }
  .pad {
    background: #26262a; border-radius: 10px; min-height: 60px; padding: 9px 10px;
    font-size: 13px; line-height: 1.25; text-align: left; display: flex;
    flex-direction: column; justify-content: space-between; gap: 8px;
    overflow-wrap: anywhere; transition: transform .06s;
  }
  .pad:active, .flash:active, .tap:active { transform: scale(.97); }
  .pad.active { box-shadow: 0 0 0 2px #161616, 0 0 0 4px var(--accent); }
  .pad .swatch { height: 5px; border-radius: 3px; }
  .pad.color { min-height: 52px; padding: 0; }
  .whites .pad.color { min-height: 44px; }
  .faders { display: grid; gap: 14px; }
  .fader { display: grid; grid-template-columns: 1fr auto; gap: 8px 12px; font-size: 14px; }
  .fader output { font-variant-numeric: tabular-nums; font-weight: 600; }
  .fader input {
    grid-column: 1 / -1; appearance: none; -webkit-appearance: none; width: 100%;
    height: 40px; margin: 0; border-radius: 10px; cursor: pointer; touch-action: pan-y;
    background: linear-gradient(90deg, var(--accent) var(--fill, 0%), #26262a var(--fill, 0%));
  }
  .fader input::-webkit-slider-thumb {
    -webkit-appearance: none; width: 10px; height: 40px; border-radius: 5px; background: #fff;
  }
  .fader input::-moz-range-thumb {
    width: 10px; height: 40px; border: 0; border-radius: 5px; background: #fff;
  }
  .tempo { display: grid; grid-template-columns: 1.4fr repeat(3, 1fr); gap: 8px; }
  .tap, .tempo button { background: #26262a; border-radius: 10px; min-height: 48px; font-size: 14px; }
  .tap { font-weight: 600; font-variant-numeric: tabular-nums; }
  .tempo button[aria-pressed="true"] { background: #44386b; }
  .hint { font-size: 12px; color: #a3a3ad; margin: 0; line-height: 1.4; }
  .presets { grid-template-columns: repeat(4, 1fr); }
  .preset.empty { background: none; box-shadow: inset 0 0 0 1px #34343a; color: #8d8d97; }
  .pad.saving { background: var(--accent); color: #161616; }
  .flashes {
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; position: sticky;
    bottom: 0; padding: 12px 0 max(4px, env(safe-area-inset-bottom)); background: #161616; z-index: 1;
  }
  .flash {
    background: #33333a; border-radius: 12px; min-height: 68px; font-weight: 600;
    font-size: 14px; padding: 4px; touch-action: none; -webkit-touch-callout: none;
  }
  .flash.held { background: #fff; color: #161616; }
  .power { background: #26262a; border-radius: 10px; padding: 9px 16px; font-size: 13px; }
  .message { background: #4a2330; border-radius: 10px; padding: 10px 14px; font-size: 14px; margin: 0; }
  .message[hidden] { display: none; }
  @media (min-width: 700px) {
    .bars { grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); }
    .main { grid-template-columns: 1.25fr 1fr; }
    .presets { grid-template-columns: repeat(8, 1fr); }
    .effects .pads { grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); }
    .effects .pad { min-height: 96px; font-size: 14px; }
  }
  @media (max-width: 420px) {
    .mixer { padding: 12px; }
    .tabs button { padding: 7px 9px; }
  }
  .pad.new { background: none; box-shadow: inset 0 0 0 1px #55555f; }
  @media (prefers-reduced-motion: reduce) { .pad, .flash, .tap { transition: none; } }
`;

class SidusMixer extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._selected = new Set();
    this._intents = new Map();
    this._pending = new Map();
    this._presets = [];
    this._taps = [];
    this._tempoFactor = 1;
    this._releaseFlash = this._releaseFlash.bind(this);
  }

  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    if (config.entities && !Array.isArray(config.entities)) {
      throw new Error("entities muss eine Liste sein");
    }
    this._config = config;
    this._structure = undefined;
    if (this._hass) this.hass = this._hass;
  }

  getCardSize() {
    return 12;
  }

  getGridOptions() {
    return { columns: "full" };
  }

  connectedCallback() {
    window.addEventListener("blur", this._releaseFlash);
  }

  disconnectedCallback() {
    window.removeEventListener("blur", this._releaseFlash);
    this._releaseFlash();
    clearTimeout(this._messageTimer);
  }

  set hass(hass) {
    const isFirst = !this._hass;
    this._hass = hass;
    if (isFirst) this._loadPresets();
    const lights = this._findLights();
    const structure = JSON.stringify(lights);
    if (structure !== this._structure) {
      this._structure = structure;
      this._lights = lights;
      this._selected = new Set(lights);
      this._render();
    }
    this._updateEffectPads();
    this._update();
  }

  _findLights() {
    const { states, entities = {} } = this._hass;
    const configured = this._config.entities;
    if (configured) return configured.filter((id) => states[id]);
    return Object.keys(states)
      .filter((id) => id.startsWith("light.") && entities[id]?.platform === PLATFORM)
      .sort();
  }

  _findRelated(light, domain, suffix, label) {
    const id = `${domain}.${light.split(".")[1]}_${suffix}`;
    if (this._hass.states[id]) return id;
    const name = `${this._name(light)} ${label}`;
    return Object.keys(this._hass.states).find(
      (candidate) =>
        candidate.startsWith(`${domain}.`) &&
        this._hass.states[candidate].attributes.friendly_name === name,
    );
  }

  _speedEntity(light) {
    return this._findRelated(light, "number", "pixel_tempo", "Pixel-Tempo");
  }

  _name(light) {
    return this._hass.states[light].attributes.friendly_name ?? light;
  }

  _targets() {
    return this._lights.filter((id) => this._selected.has(id));
  }

  // The lights take a moment, so only the latest command per channel is sent.
  _enqueue(channel, command) {
    this._pending.delete(channel);
    this._pending.set(channel, command);
    if (!this._worker) {
      this._worker = this._work().finally(() => {
        this._worker = undefined;
      });
    }
  }

  async _work() {
    while (this._pending.size) {
      const [channel, command] = this._pending.entries().next().value;
      this._pending.delete(channel);
      try {
        await command();
      } catch (error) {
        this._showMessage(error?.message ?? "Der Befehl kam nicht an.");
      }
    }
  }

  _readLook(light) {
    const intent = this._intents.get(light);
    if (intent && Date.now() - intent.time < INTENT_MS) return intent.look;
    const { state, attributes } = this._hass.states[light];
    if (state !== "on") return null;
    const { effect, brightness, hs_color, color_temp_kelvin } = attributes;
    const level = brightness ? { brightness } : {};
    if (effect && effect !== "off") return { effect, ...level };
    if (color_temp_kelvin) return { color_temp_kelvin, ...level };
    return hs_color ? { hs_color, ...level } : level;
  }

  _applyLooks(looks) {
    const time = Date.now();
    for (const [light, look] of looks) this._intents.set(light, { look, time });
    this._enqueue("look", async () => {
      const groups = new Map();
      for (const [light, look] of looks) {
        const key = JSON.stringify(look);
        groups.set(key, [...(groups.get(key) ?? []), light]);
      }
      const results = await Promise.allSettled(
        [...groups].map(([key, entity_id]) => {
          const look = JSON.parse(key);
          return look
            ? this._hass.callService("light", "turn_on", look, { entity_id })
            : this._hass.callService("light", "turn_off", {}, { entity_id });
        }),
      );
      const finished = Date.now();
      for (const [light, look] of looks) {
        const intent = this._intents.get(light);
        if (intent?.look === look) intent.time = finished;
      }
      const failure = results.find((result) => result.status === "rejected");
      if (failure) {
        for (const [light] of looks) this._intents.delete(light);
        throw failure.reason;
      }
    });
    this._update();
  }

  _applyLook(look) {
    if (this._flash) return;
    this._applyLooks(
      this._targets().map((light) => {
        const { brightness } = this._readLook(light) ?? {};
        return [light, brightness ? { brightness, ...look } : { ...look }];
      }),
    );
  }

  _applyBrightness(percentage) {
    if (this._flash) return;
    const brightness = Math.max(1, Math.round(percentage * 2.55));
    const targets = this._targets();
    for (const light of targets) {
      const look = { ...this._readLook(light), brightness };
      this._intents.set(light, { look, time: Date.now() });
    }
    this._enqueue("brightness", () =>
      this._hass.callService("light", "turn_on", { brightness }, { entity_id: targets }),
    );
  }

  _applySpeeds(speeds) {
    this._enqueue("speed", () =>
      Promise.all(
        speeds.map(([entity_id, value]) =>
          this._hass.callService("number", "set_value", { value }, { entity_id }),
        ),
      ),
    );
  }

  _setSpeed(value) {
    const speed = Math.min(MAX_SPEED, Math.max(1, Math.round(value)));
    this._applySpeeds(
      this._targets()
        .map((light) => this._speedEntity(light))
        .filter(Boolean)
        .map((id) => [id, speed]),
    );
    this._setFader(this._speedFader, speed);
    this._speedFader.heldUntil = Date.now() + INTENT_MS;
  }

  _readSpeeds(lights) {
    return lights
      .map((light) => this._speedEntity(light))
      .filter(Boolean)
      .map((id) => [id, Number(this._hass.states[id].state)])
      .filter(([, value]) => Number.isFinite(value));
  }

  _pressFlash(flash, button) {
    if (this._flash) return;
    const targets = this._targets();
    this._flash = { button };
    button.classList.add("held");
    if (flash.speed) {
      // A quick second press must not store the raised speed as the normal one.
      const isRestoring = Date.now() - (this._speedRestore?.time ?? 0) < INTENT_MS;
      const speeds = isRestoring ? this._speedRestore.speeds : this._readSpeeds(targets);
      this._flash.speeds = speeds;
      this._applySpeeds(speeds.map(([id]) => [id, flash.speed]));
      return;
    }
    this._flash.looks = targets.map((light) => [light, this._readLook(light)]);
    this._applyLooks(targets.map((light) => [light, this._flashLook(flash, light)]));
  }

  _flashLook(flash, light) {
    if (!flash.look) return null;
    const { brightness } = this._readLook(light) ?? {};
    return brightness ? { brightness, ...flash.look } : { ...flash.look };
  }

  _releaseFlash() {
    const flash = this._flash;
    if (!flash) return;
    this._flash = undefined;
    flash.button.classList.remove("held");
    if (flash.speeds) {
      this._speedRestore = { speeds: flash.speeds, time: Date.now() };
      this._applySpeeds(flash.speeds);
    } else {
      this._applyLooks(flash.looks);
    }
  }

  async _loadPresets() {
    try {
      const { value } = await this._hass.callWS({
        type: "frontend/get_user_data",
        key: STORAGE_KEY,
      });
      if (Array.isArray(value)) this._presets = value;
      this._updatePresets();
    } catch {
      this._showMessage("Die Presets konnten nicht geladen werden.");
    }
  }

  async _savePreset(index) {
    const looks = this._lights.map((light) => [light, this._readLook(light)]);
    const presets = Array.from(
      { length: PRESET_COUNT },
      (_, slot) => this._presets[slot] ?? null,
    );
    presets[index] = { looks, speeds: this._readSpeeds(this._lights) };
    try {
      await this._hass.callWS({
        type: "frontend/set_user_data",
        key: STORAGE_KEY,
        value: presets,
      });
      this._presets = presets;
      this._updatePresets();
    } catch {
      this._showMessage("Das Preset konnte nicht gespeichert werden.");
    }
  }

  _recallPreset(index) {
    const preset = this._presets[index];
    if (!preset) {
      this._showMessage("Dieser Platz ist leer. Zum Speichern gedrückt halten.");
      return;
    }
    if (this._flash) return;
    const { states } = this._hass;
    const speeds = preset.speeds.filter(([id]) => states[id]);
    const isChanged = speeds.some(([id, value]) => Number(states[id].state) !== value);
    this._applyLooks(preset.looks.filter(([light]) => states[light]));
    if (isChanged) this._applySpeeds(speeds);
  }

  _tap() {
    const now = performance.now();
    if (now - (this._taps.at(-1) ?? 0) > 2000) this._taps = [];
    this._taps = [...this._taps, now].slice(-6);
    if (this._taps.length < 3) {
      this._tapButton.textContent = "Weiter tippen";
      return;
    }
    const interval = (now - this._taps[0]) / (this._taps.length - 1);
    this._bpm = Math.round(60000 / interval);
    this._applyTempo();
  }

  _applyTempo() {
    if (!this._bpm) return;
    this._tapButton.textContent = `${this._bpm} BPM`;
    this._setSpeed(((BAR_LENGTH_CM * this._bpm) / 60) * this._tempoFactor);
  }

  _describeEffect(name) {
    if (name === "Vorschau" && this._previewEffect) return this._previewEffect;
    for (const light of this._lights) {
      const own = this._hass.states[light].attributes.pixel_effects?.[name];
      if (own) return own;
    }
    if (BUILT_IN_PIXEL_EFFECTS[name]) return BUILT_IN_PIXEL_EFFECTS[name];
    const match = LIGHT_EFFECT_COLORS.find(([pattern]) => pattern.test(name));
    return { type: "light", colors: match?.[1] ?? [[0, 0], [220, 20]] };
  }

  _listEffects(tab) {
    const names = new Set(
      this._lights.flatMap(
        (light) => this._hass.states[light].attributes.effect_list ?? [],
      ),
    );
    const own = new Set(
      this._lights.flatMap((light) =>
        Object.keys(this._hass.states[light].attributes.pixel_effects ?? {}),
      ),
    );
    return [...names].filter((name) => {
      if (name === "off") return false;
      if (own.has(name)) return tab === "own";
      return tab === (name.startsWith("Pixel: ") ? "pixel" : "light");
    });
  }

  _render() {
    const style = createElement("style");
    style.textContent = STYLE + EDITOR_STYLE;
    const mixer = createElement("section", "mixer");
    mixer.setAttribute("aria-label", "Lichtmixer");
    this._message = createElement("p", "message");
    this._message.hidden = true;
    this._message.setAttribute("role", "status");
    mixer.append(this._message);
    this.shadowRoot.replaceChildren(style, mixer);
    if (!this._lights.length) {
      mixer.append(
        createElement("p", "hint", "Keine Lampen der Integration Sidus Mesh gefunden."),
      );
      return;
    }

    this._tab = TABS.find(([key]) => this._listEffects(key).length)?.[0] ?? "own";
    const main = createElement("div", "main");
    const side = createElement("div", "panel");
    side.append(this._renderColors(), this._renderFaders());
    main.append(this._renderEffects(), side);
    mixer.append(this._renderBars(), main, this._renderPresets(), this._renderFlashes());
    this._editor = new EffectEditor({
      onTest: (effect) => this._testEffect(effect),
      onSave: (effect, previousName) => this._saveEffect(effect, previousName),
      onDelete: (name) => this._deleteEffect(name),
      onClose: (isSaved) => this._closeEditor(isSaved),
    });
    mixer.append(this._editor.element);
    this._effectSignature = undefined;
  }

  _renderBars() {
    const bars = createElement("div", "bars");
    this._bars = this._lights.map((light) => {
      const button = createElement("button", "bar");
      const info = createElement("span", "bar-info");
      const look = createElement("span", "bar-look");
      const battery = createElement("span", "bar-battery");
      info.append(createElement("strong", "", this._name(light)), look, battery);
      const tube = createElement("span", "tube");
      tube.style.display = "block";
      const glow = createElement("span", "glow");
      glow.style.display = "block";
      tube.append(glow);
      button.append(info, tube);
      button.addEventListener("click", () => this._toggleSelection(light));
      bars.append(button);
      return { light, button, look, battery, glow };
    });
    return bars;
  }

  _toggleSelection(light) {
    if (this._flash) return;
    if (!this._selected.has(light)) this._selected.add(light);
    else if (this._selected.size > 1) this._selected.delete(light);
    this._update();
  }

  _renderPanel(title, ...headItems) {
    const panel = createElement("section", "panel");
    const head = createElement("div", "panel-head");
    head.append(createElement("h2", "", title), ...headItems);
    panel.append(head);
    return panel;
  }

  _renderEffects() {
    const tabs = createElement("div", "tabs");
    tabs.setAttribute("role", "tablist");
    this._tabButtons = TABS.map(([key, label]) => {
      const button = createElement("button", "", label);
      button.setAttribute("role", "tab");
      button.addEventListener("click", () => {
        this._tab = key;
        this._effectSignature = undefined;
        this._updateEffectPads();
        this._update();
      });
      tabs.append(button);
      return [key, button];
    });
    const panel = this._renderPanel("Effekte", tabs);
    panel.classList.add("effects");
    this._effectGrid = createElement("div", "pads");
    this._effectHint = createElement("p", "hint", "Eigene Pads zum Bearbeiten gedrückt halten.");
    this._effectHint.hidden = true;
    panel.append(this._effectGrid, this._effectHint);
    return panel;
  }

  _updateEffectPads() {
    if (!this._lights?.length) return;
    const signature = JSON.stringify(
      this._lights.map((id) => {
        const { effect_list, pixel_effects, editable_effects } =
          this._hass.states[id].attributes;
        return [effect_list, pixel_effects, editable_effects];
      }),
    );
    if (signature === this._effectSignature) return;
    // Lights without a connection report no effects; keep the pads until they return.
    const names = this._listEffects(this._tab);
    if (this._effectSignature && !this._hasEffectLists()) return;
    this._effectSignature = signature;

    for (const [key, button] of this._tabButtons) {
      button.setAttribute("aria-selected", String(key === this._tab));
    }
    this._effectPads = names.map((name) => this._createEffectPad(name));
    const pads = this._effectPads.map(({ pad }) => pad);
    if (this._tab === "own" && this._hass.user?.is_admin) {
      const newPad = createElement("button", "pad new", "Neuer Effekt");
      newPad.addEventListener("click", () => this._openEditor());
      pads.push(newPad);
    }
    this._effectGrid.replaceChildren(...pads);
    if (!pads.length) {
      this._effectGrid.append(createElement("p", "hint", "Hier gibt es noch keine Effekte."));
    }
    this._effectHint.hidden = !this._editableEffects().size || this._tab !== "own";
  }

  _hasEffectLists() {
    return this._lights.some((id) => this._hass.states[id].attributes.effect_list);
  }

  _editableEffects() {
    const isAdmin = this._hass.user?.is_admin;
    return new Set(
      this._lights.flatMap((id) =>
        isAdmin ? (this._hass.states[id].attributes.editable_effects ?? []) : [],
      ),
    );
  }

  _createEffectPad(name) {
    const pad = createElement("button", "pad", name.replace("Pixel: ", ""));
    const swatch = createElement("span", "swatch");
    swatch.style.background = this._effectBackground(name);
    pad.append(swatch);
    const start = () => this._applyLook({ effect: name });
    if (this._editableEffects().has(name)) {
      this._addHold(pad, start, () => this._openEditor(this._describeEffect(name)));
    } else {
      pad.addEventListener("click", start);
    }
    return { name, pad };
  }

  _effectBackground(name) {
    const { type, colors, pixels } = this._describeEffect(name);
    if (type === PATTERN_TYPE) return toPatternGradient(pixels);
    return toLoopingGradient(colors);
  }

  _openEditor(effect) {
    if (this._flash) return;
    this._looksBeforeEditing = this._lights.map((light) => [light, this._readLook(light)]);
    this._isTested = false;
    this._editor.open(effect);
  }

  _closeEditor(isSaved) {
    if (this._isTested && !isSaved) this._applyLooks(this._looksBeforeEditing);
  }

  async _testEffect(effect) {
    const { effect: name } = await this._hass.callWS({
      type: "sidus_mesh/effect/preview",
      effect,
    });
    this._isTested = true;
    this._previewEffect = effect;
    this._applyLook({ effect: name });
  }

  async _saveEffect(effect, previousName) {
    await this._hass.callWS({
      type: "sidus_mesh/effect/save",
      effect,
      ...(previousName && { previous_name: previousName }),
    });
    this._applyLook({ effect: effect.name });
  }

  _deleteEffect(name) {
    return this._hass.callWS({ type: "sidus_mesh/effect/delete", name });
  }

  _renderColors() {
    this._powerButton = createElement("button", "power");
    this._powerButton.addEventListener("click", () => this._togglePower());
    const panel = this._renderPanel("Farben", this._powerButton);
    panel.classList.add("colors");
    const createPad = (name, background, look) => {
      const pad = createElement("button", "pad color");
      pad.style.background = background;
      pad.title = name;
      pad.setAttribute("aria-label", name);
      pad.addEventListener("click", () => this._applyLook(look));
      return { pad, look };
    };
    const colors = COLORS.map(([name, ...color]) =>
      createPad(name, toCssColor(color), { hs_color: color }),
    );
    const whites = WHITES.map(([name, kelvin]) =>
      createPad(name, kelvinToCssColor(kelvin), { color_temp_kelvin: kelvin }),
    );
    this._colorPads = [...colors, ...whites];
    const colorGrid = createElement("div", "pads");
    colorGrid.append(...colors.map(({ pad }) => pad));
    const whiteGrid = createElement("div", "pads whites");
    whiteGrid.append(...whites.map(({ pad }) => pad));
    panel.append(colorGrid, whiteGrid);
    return panel;
  }

  _togglePower() {
    if (this._flash) return;
    const isOn = this._targets().some((light) => this._readLook(light));
    this._applyLooks(this._targets().map((light) => [light, isOn ? null : {}]));
  }

  _renderFaders() {
    const faders = createElement("div", "faders");
    this._brightnessFader = this._createFader("Dimmer", 1, 100, "%", (value) =>
      this._applyBrightness(value),
    );
    this._speedFader = this._createFader("Pixel-Tempo", 1, MAX_SPEED, "cm/s", (value) =>
      this._setSpeed(value),
    );

    const tempo = createElement("div", "tempo");
    this._tapButton = createElement("button", "tap", "Tap-Tempo");
    this._tapButton.addEventListener("pointerdown", (event) => {
      if (event.isPrimary) this._tap();
    });
    this._tapButton.addEventListener("keydown", (event) => {
      if ((event.key === " " || event.key === "Enter") && !event.repeat) {
        event.preventDefault();
        this._tap();
      }
    });
    const factors = [
      ["½", 0.5, "Halbes Tempo"],
      ["1×", 1, "Normales Tempo"],
      ["2×", 2, "Doppeltes Tempo"],
    ].map(([text, factor, label]) => {
      const button = createElement("button", "", text);
      button.setAttribute("aria-label", label);
      button.addEventListener("click", () => {
        this._tempoFactor = factor;
        this._applyTempo();
        this._update();
      });
      return { button, factor };
    });
    this._factorButtons = factors;
    tempo.append(this._tapButton, ...factors.map(({ button }) => button));
    faders.append(
      this._brightnessFader.element,
      this._speedFader.element,
      tempo,
      createElement(
        "p",
        "hint",
        "Eigene Effekte mit fester speed-Angabe und Color cycle folgen dem Tempo nicht.",
      ),
    );
    return faders;
  }

  _createFader(label, min, max, unit, onChange) {
    const element = createElement("label", "fader");
    const output = createElement("output");
    const input = createElement("input");
    Object.assign(input, { type: "range", min, max, step: 1 });
    element.append(createElement("span", "", label), output, input);
    const fader = { element, input, output, unit, max, heldUntil: 0 };
    input.addEventListener("input", () => {
      fader.heldUntil = Date.now() + INTENT_MS;
      this._setFader(fader, Number(input.value));
    });
    input.addEventListener("change", () => onChange(Number(input.value)));
    return fader;
  }

  _setFader(fader, value) {
    fader.input.value = value;
    fader.input.style.setProperty("--fill", `${(value / fader.max) * 100}%`);
    fader.output.textContent = `${value} ${fader.unit}`;
  }

  _renderPresets() {
    const panel = this._renderPanel("Presets", createElement("p", "hint", "Halten speichert"));
    const grid = createElement("div", "pads presets");
    this._presetPads = Array.from({ length: PRESET_COUNT }, (_, index) => {
      const pad = createElement("button", "pad preset");
      const label = createElement("span");
      const swatch = createElement("span", "swatch");
      pad.append(label, swatch);
      this._addHold(pad, () => this._recallPreset(index), () => this._savePreset(index));
      grid.append(pad);
      return { pad, label, swatch };
    });
    panel.append(grid);
    this._updatePresets();
    return panel;
  }

  _addHold(pad, onTap, onHold) {
    let timer;
    let isHeld = false;
    const cancel = () => {
      clearTimeout(timer);
      pad.classList.remove("saving");
    };
    const start = () => {
      isHeld = false;
      clearTimeout(timer);
      timer = setTimeout(() => {
        isHeld = true;
        pad.classList.add("saving");
        setTimeout(() => pad.classList.remove("saving"), HOLD_MS);
        onHold();
      }, HOLD_MS);
    };
    pad.addEventListener("pointerdown", start);
    pad.addEventListener("keydown", (event) => {
      if ((event.key === " " || event.key === "Enter") && !event.repeat) start();
      // Enter would otherwise recall the preset right away.
      if (event.key === "Enter") event.preventDefault();
    });
    pad.addEventListener("keyup", (event) => {
      cancel();
      if (event.key === "Enter" && !isHeld) onTap();
    });
    for (const type of ["pointerup", "pointerleave", "pointercancel"]) {
      pad.addEventListener(type, cancel);
    }
    pad.addEventListener("contextmenu", (event) => event.preventDefault());
    pad.addEventListener("click", () => {
      if (!isHeld) onTap();
      isHeld = false;
    });
  }

  _renderFlashes() {
    const row = createElement("div", "flashes");
    for (const flash of FLASHES) {
      const button = createElement("button", "flash", flash.label);
      button.title = "Wirkt, solange du gedrückt hältst";
      button.addEventListener("pointerdown", (event) => {
        button.setPointerCapture(event.pointerId);
        this._pressFlash(flash, button);
      });
      const release = () => {
        if (this._flash?.button === button) this._releaseFlash();
      };
      for (const type of ["pointerup", "pointercancel", "lostpointercapture", "blur"]) {
        button.addEventListener(type, release);
      }
      button.addEventListener("keydown", (event) => {
        if (event.key !== " " && event.key !== "Enter") return;
        event.preventDefault();
        if (!event.repeat) this._pressFlash(flash, button);
      });
      button.addEventListener("keyup", release);
      button.addEventListener("contextmenu", (event) => event.preventDefault());
      row.append(button);
    }
    return row;
  }

  _update() {
    if (!this._lights?.length) return;
    const { states } = this._hass;
    for (const bar of this._bars) this._updateBar(bar);

    const targets = this._targets();
    const looks = targets.map((light) => this._readLook(light));
    const isEverywhere = (matches) => looks.every((look) => look && matches(look));
    for (const { name, pad } of this._effectPads) {
      pad.classList.toggle("active", isEverywhere((look) => look.effect === name));
    }
    for (const { pad, look: padLook } of this._colorPads) {
      const [[key, value]] = Object.entries(padLook);
      const isActive = isEverywhere((look) => String(look[key]) === String(value));
      pad.classList.toggle("active", isActive);
    }
    for (const { button, factor } of this._factorButtons) {
      button.setAttribute("aria-pressed", String(factor === this._tempoFactor));
    }
    this._powerButton.textContent = looks.some(Boolean) ? "Ausschalten" : "Einschalten";

    const now = Date.now();
    const brightness = looks.find((look) => look?.brightness)?.brightness;
    if (brightness && !this._flash && now > this._brightnessFader.heldUntil) {
      this._setFader(this._brightnessFader, Math.max(1, Math.round(brightness / 2.55)));
    }
    const [speed] = this._readSpeeds(targets);
    if (speed && now > this._speedFader.heldUntil) this._setFader(this._speedFader, speed[1]);

    const isUnavailable = this._lights.every((id) => states[id].state === "unavailable");
    if (isUnavailable) {
      this._showMessage(
        "Die Lampen sind nicht erreichbar. Läuft amaran Desktop oder Sidus Link noch?",
        true,
      );
    } else if (this._isMessagePermanent) {
      this._hideMessage();
    }
  }

  _updateBar({ light, button, look: text, battery, glow }) {
    const { states } = this._hass;
    button.setAttribute("aria-pressed", String(this._selected.has(light)));
    const isUnavailable = states[light].state === "unavailable";
    const look = isUnavailable ? null : this._readLook(light);
    const level = look?.brightness ? ` · ${Math.round(look.brightness / 2.55)} %` : "";
    let label = look ? "Weiß" : "Aus";
    if (isUnavailable) label = "Nicht erreichbar";
    else if (look?.effect) label = look.effect.replace("Pixel: ", "");
    else if (look?.hs_color) label = "Farbe";
    else if (look?.color_temp_kelvin) label = `${look.color_temp_kelvin} K`;
    text.textContent = label + level;

    const charge = states[this._findRelated(light, "sensor", "akku", "Akku")]?.state;
    battery.textContent = Number.isFinite(Number.parseFloat(charge))
      ? `Akku ${Math.round(charge)} %`
      : "";
    this._updateGlow(glow, look);
  }

  _updateGlow(glow, look) {
    glow.style.opacity = look?.brightness ? 0.35 + (0.65 * look.brightness) / 255 : 1;
    const { brightness: _brightness, ...appearance } = look ?? { off: true };
    const isPreview = look?.effect === "Vorschau";
    const key = JSON.stringify([appearance, isPreview && this._previewEffect]);
    if (glow.dataset.look === key) return;
    glow.dataset.look = key;
    glow.getAnimations().forEach((animation) => animation.cancel());
    if (!look) {
      glow.style.background = "none";
      return;
    }
    if (!look.effect) {
      glow.style.background = look.hs_color
        ? toCssColor(look.hs_color)
        : kelvinToCssColor(look.color_temp_kelvin ?? 5600);
      return;
    }
    const { type, colors, pixels } = this._describeEffect(look.effect);
    if (type === PATTERN_TYPE) {
      glow.style.background = toPatternGradient(pixels);
      glow.style.backgroundSize = "100% 100%";
      return;
    }
    const isChase = type.endsWith("_chase");
    glow.style.background = isChase ? toDots(colors) : toLoopingGradient(colors);
    glow.style.backgroundSize = "200% 100%";
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    glow.animate(
      { backgroundPosition: ["100% 0", "0% 0"] },
      { duration: isChase ? 2000 : 6000, iterations: Infinity },
    );
  }

  _updatePresets() {
    if (!this._presetPads) return;
    this._presetPads.forEach(({ pad, label, swatch }, index) => {
      const preset = this._presets[index];
      pad.classList.toggle("empty", !preset);
      const look = preset?.looks.map(([, value]) => value).find(Boolean);
      label.textContent = preset ? `${index + 1} ${this._describeLook(look)}` : `${index + 1}`;
      swatch.style.background = look ? this._lookBackground(look) : "none";
    });
  }

  _describeLook(look) {
    if (!look) return "Aus";
    if (look.effect) return look.effect.replace("Pixel: ", "");
    return look.hs_color ? "Farbe" : "Weiß";
  }

  _lookBackground(look) {
    if (look.effect) return this._effectBackground(look.effect);
    if (look.hs_color) return toCssColor(look.hs_color);
    return kelvinToCssColor(look.color_temp_kelvin ?? 5600);
  }

  _showMessage(text, isPermanent = false) {
    if (!this._message) return;
    clearTimeout(this._messageTimer);
    this._message.textContent = text;
    this._message.hidden = false;
    this._isMessagePermanent = isPermanent;
    if (!isPermanent) this._messageTimer = setTimeout(() => this._hideMessage(), 5000);
  }

  _hideMessage() {
    this._message.hidden = true;
    this._isMessagePermanent = false;
  }
}

if (!customElements.get("sidus-mixer")) {
  customElements.define("sidus-mixer", SidusMixer);
  window.customCards = window.customCards ?? [];
  window.customCards.push({
    type: "sidus-mixer",
    name: "Sidus Mixer",
    description: "Lichtmixer für Lampen der Integration Sidus Mesh",
  });
}
