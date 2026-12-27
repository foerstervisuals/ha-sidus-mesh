import {
  PATTERN_TYPE,
  PIXEL_COUNT,
  createElement,
  toCssColor,
  toPatternGradient,
} from "./helpers.js";

const MAX_SPEED = 640;
const MESSAGE_SECONDS = 0.2;
const GRADIENT_STEPS = 8;

const CHASES = ["one_pixel_chase", "two_pixel_chase", "three_pixel_chase"];
const TYPES = [
  ["one_pixel_chase", "Lauflicht 1", 1, 2],
  ["two_pixel_chase", "Lauflicht 2", 2, 2],
  ["three_pixel_chase", "Lauflicht 3", 3, 3],
  ["color_fade", "Farbverlauf", 2, 4],
  ["color_cycle", "Farbwechsel", 2, 4],
  ["rainbow", "Regenbogen", 0, 0],
  [PATTERN_TYPE, "Pixel malen", 0, 0],
];
const NEW_COLORS = [
  [300, 100],
  [185, 100],
  [50, 100],
  [250, 100],
];
const DIRECTIONS = [
  ["left", "Links"],
  ["right", "Rechts"],
  ["loop", "Hin und her"],
];
const LENGTHS = [
  ["short", "Kurz"],
  ["medium", "Mittel"],
  ["long", "Lang"],
];
const TRANSITIONS = [
  ["step", "Hart"],
  ["smooth", "Weich"],
];
const ANIMATIONS = [
  ["none", "Ohne"],
  ["flash", "Flash"],
  ["flicker", "Flackern"],
  ["breathe", "Atem"],
];
const DEFAULT_ANIMATION = {
  duration: [10, 20],
  pause: [1, 3],
  frequency: [1, 2],
  min_brightness: 0,
};

export const EDITOR_STYLE = `
  .editor {
    background: #1b1b1e; color: #ececf1; border: 0; border-radius: 18px; padding: 0;
    width: min(620px, calc(100vw - 24px)); max-height: calc(100dvh - 32px);
  }
  .editor::backdrop { background: rgb(0 0 0 / .65); }
  .editor form { display: grid; gap: 20px; padding: 20px; margin: 0; }
  .editor [hidden] { display: none !important; }
  .editor-title { font-size: 18px; color: #ececf1; }
  .field { display: grid; gap: 8px; border: 0; margin: 0; padding: 0; min-width: 0; }
  .field legend, .field-label { font-size: 13px; color: #a3a3ad; padding: 0; margin-bottom: 8px; }
  .field-label { margin: 0; }
  .editor input[type="text"] {
    font: inherit; color: inherit; background: #29292e; border: 0; border-radius: 10px;
    padding: 12px; width: 100%; user-select: text; -webkit-user-select: text;
  }
  .choices { display: flex; flex-wrap: wrap; gap: 6px; }
  .choices button { background: #29292e; border-radius: 9px; padding: 10px 14px; font-size: 14px; }
  .choices button[aria-pressed="true"] { background: #5b46a0; color: #fff; }
  .choices button:disabled { opacity: .35; cursor: not-allowed; }
  .slots { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .slot { width: 52px; height: 44px; border-radius: 10px; }
  .slot[aria-pressed="true"] { box-shadow: 0 0 0 2px #1b1b1e, 0 0 0 4px #fff; }
  .slot-action { background: #29292e; border-radius: 10px; min-height: 44px; padding: 0 14px; font-size: 14px; }
  .editor .fader input { height: 32px; }
  .editor .fader input::-webkit-slider-thumb { height: 32px; }
  .editor .fader input::-moz-range-thumb { height: 32px; }
  .canvas {
    display: grid; grid-template-columns: repeat(${PIXEL_COUNT}, 1fr); height: 64px;
    border-radius: 10px; overflow: hidden; background: #000; touch-action: none; cursor: crosshair;
  }
  .canvas span { box-shadow: inset -1px 0 0 rgb(255 255 255 / .14); }
  .check { display: flex; gap: 10px; align-items: center; font-size: 14px; }
  .check input { width: 20px; height: 20px; accent-color: var(--accent); margin: 0; }
  .editor-actions { display: flex; flex-wrap: wrap; gap: 8px; position: sticky; bottom: 0; background: #1b1b1e; padding: 12px 0 4px; }
  .editor-actions button { background: #33333a; border-radius: 10px; min-height: 46px; padding: 0 18px; font-size: 14px; }
  .editor-actions .primary { background: var(--accent); color: #161616; font-weight: 600; }
  .editor-actions .delete { margin-left: auto; background: none; color: #ff9aa8; }
  .editor-actions button:disabled { opacity: .5; cursor: progress; }
`;

const toHex = (pixel) => pixel.join("/");

export class EffectEditor {
  constructor({ onTest, onSave, onDelete, onClose }) {
    this._callbacks = { onTest, onSave, onDelete, onClose };
    this._updates = [];
    this.element = createElement("dialog", "editor");
    this.element.setAttribute("aria-label", "Effekt bearbeiten");
    this.element.addEventListener("close", () => onClose(this._isSaved));
    this._render();
  }

  open(effect) {
    this._previousName = effect?.name;
    this._isSaved = false;
    this._isDeleteArmed = false;
    this._activeSlot = 0;
    this._draft = {
      name: effect?.name ?? "",
      type: effect?.type ?? "one_pixel_chase",
      colors: (effect?.colors?.length ? effect.colors : NEW_COLORS.slice(0, 1)).map((color) => [
        ...color,
      ]),
      background: effect?.background ? [...effect.background] : null,
      backgroundBrightness: effect?.background_brightness ?? 10,
      speed: effect?.speed ?? 200,
      followsMixer: effect ? effect.speed === undefined : true,
      direction: effect?.direction ?? "right",
      length: effect?.length ?? "medium",
      duration: effect?.duration ?? 2,
      transition: effect?.transition ?? "step",
      pixels: effect?.pixels?.map((pixel) => [...pixel]) ??
        Array.from({ length: PIXEL_COUNT }, () => [0, 0, 0]),
      brush: [300, 100, 100],
      animation: effect?.animation?.mode ?? "none",
      animationSettings: { ...DEFAULT_ANIMATION, ...effect?.animation },
    };
    this._title.textContent = effect ? "Effekt bearbeiten" : "Neuer Effekt";
    this._deleteButton.hidden = !effect;
    this._deleteButton.textContent = "Löschen";
    this._showError("");
    this._nameInput.value = this._draft.name;
    this._fitColors();
    this._update();
    this.element.showModal();
    this.element.scrollTop = 0;
  }

  _render() {
    const form = createElement("form");
    form.noValidate = true;
    this._title = createElement("h2", "editor-title");

    const nameField = createElement("label", "field");
    this._nameInput = createElement("input");
    this._nameInput.type = "text";
    this._nameInput.maxLength = 40;
    this._nameInput.placeholder = "Zum Beispiel Neonregen";
    this._nameInput.addEventListener("input", () => {
      this._draft.name = this._nameInput.value;
    });
    nameField.append(createElement("span", "field-label", "Name"), this._nameInput);

    form.append(
      this._title,
      nameField,
      this._renderChoices("Art", TYPES, "type", () => true, () => this._fitColors()),
      this._renderCanvas(),
      this._renderColors(),
      this._renderBackground(),
      this._renderMotion(),
      this._renderAnimation(),
      ...this._renderActions(),
    );
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      this._save();
    });
    this.element.append(form);
  }

  _update() {
    for (const update of this._updates) update();
  }

  _change(changes) {
    Object.assign(this._draft, changes);
    this._update();
  }

  _isChase() {
    return CHASES.includes(this._draft.type);
  }

  _isPattern() {
    return this._draft.type === PATTERN_TYPE;
  }

  _colorLimits() {
    return TYPES.find(([type]) => type === this._draft.type).slice(2);
  }

  _fitColors() {
    const [minimum, maximum] = this._colorLimits();
    const { colors } = this._draft;
    while (colors.length < minimum) colors.push([...NEW_COLORS[colors.length]]);
    if (maximum) colors.length = Math.min(colors.length, maximum);
    this._activeSlot = Math.min(this._activeSlot, Math.max(colors.length - 1, 0));
    if (this._draft.direction === "loop" && !this._isChase()) this._draft.direction = "right";
    if (this._isDouble() && this._draft.length === "long") this._draft.length = "medium";
  }

  _isDouble() {
    return this._draft.type === "one_pixel_chase" && this._draft.colors.length === 2;
  }

  _renderChoices(label, options, key, isVisible, onChange, isEnabled = () => true) {
    const field = createElement("fieldset", "field");
    const row = createElement("div", "choices");
    field.append(createElement("legend", "", label), row);
    const buttons = options.map(([value, text]) => {
      const button = createElement("button", "", text);
      button.addEventListener("click", () => {
        this._draft[key] = value;
        onChange?.();
        this._update();
      });
      row.append(button);
      return [value, button];
    });
    this._updates.push(() => {
      field.hidden = !isVisible();
      for (const [value, button] of buttons) {
        button.setAttribute("aria-pressed", String(this._draft[key] === value));
        button.disabled = !isEnabled(value);
        button.hidden = value === "loop" && !this._isChase();
      }
    });
    return field;
  }

  _renderSlider({ label, min, max, step = 1, format, read, write, background, isVisible }) {
    const element = createElement("label", "fader");
    const output = createElement("output");
    const input = createElement("input");
    Object.assign(input, { type: "range", min, max, step });
    input.addEventListener("input", () => {
      write(Number(input.value));
      this._update();
    });
    element.append(createElement("span", "", label), output, input);
    this._updates.push(() => {
      element.hidden = isVisible ? !isVisible() : false;
      if (element.hidden) return;
      const value = read();
      input.value = value;
      output.textContent = format(value);
      input.style.setProperty("--fill", `${((value - min) / (max - min)) * 100}%`);
      if (background) input.style.background = background();
    });
    return element;
  }

  _renderColorSliders(read, write) {
    const hue = this._renderSlider({
      label: "Farbton",
      min: 0,
      max: 360,
      format: (value) => `${value}°`,
      read: () => Math.round(read()[0]),
      write: (value) => write([value, ...read().slice(1)]),
      background: () =>
        `linear-gradient(90deg, ${[0, 60, 120, 180, 240, 300, 360]
          .map((value) => toCssColor([value, read()[1]]))
          .join(", ")})`,
    });
    const saturation = this._renderSlider({
      label: "Sättigung",
      min: 0,
      max: 100,
      format: (value) => `${value} %`,
      read: () => Math.round(read()[1]),
      write: (value) => write([read()[0], value, ...read().slice(2)]),
      background: () =>
        `linear-gradient(90deg, #fff, ${toCssColor([read()[0], 100])})`,
    });
    return [hue, saturation];
  }

  _renderColors() {
    const field = createElement("fieldset", "field");
    const slots = createElement("div", "slots");
    const readColor = () => this._draft.colors[this._activeSlot] ?? [0, 0];
    field.append(
      createElement("legend", "", "Farben"),
      slots,
      ...this._renderColorSliders(readColor, (color) => {
        this._draft.colors[this._activeSlot] = color;
      }),
    );
    const addButton = createElement("button", "slot-action", "Farbe hinzufügen");
    addButton.addEventListener("click", () => {
      const { colors } = this._draft;
      colors.push([...NEW_COLORS[colors.length]]);
      this._activeSlot = colors.length - 1;
      this._fitColors();
      this._update();
    });
    const removeButton = createElement("button", "slot-action", "Entfernen");
    removeButton.addEventListener("click", () => {
      this._draft.colors.splice(this._activeSlot, 1);
      this._fitColors();
      this._update();
    });
    this._updates.push(() => {
      const [minimum, maximum] = this._colorLimits();
      const { colors } = this._draft;
      field.hidden = maximum === 0;
      if (field.hidden) return;
      const buttons = colors.map((color, index) => {
        const slot = createElement("button", "slot");
        slot.style.background = toCssColor(color);
        slot.setAttribute("aria-label", `Farbe ${index + 1}`);
        slot.setAttribute("aria-pressed", String(index === this._activeSlot));
        slot.addEventListener("click", () => {
          this._activeSlot = index;
          this._update();
        });
        return slot;
      });
      addButton.hidden = colors.length >= maximum;
      removeButton.hidden = colors.length <= minimum;
      slots.replaceChildren(...buttons, addButton, removeButton);
    });
    return field;
  }

  _renderBackground() {
    const field = createElement("fieldset", "field");
    const check = createElement("label", "check");
    const input = createElement("input");
    input.type = "checkbox";
    input.addEventListener("change", () =>
      this._change({ background: input.checked ? [250, 100] : null }),
    );
    check.append(input, createElement("span", "", "Farbiger Hintergrund statt Schwarz"));
    const sliders = createElement("div", "field");
    sliders.append(
      ...this._renderColorSliders(
        () => this._draft.background ?? [250, 100],
        (color) => {
          this._draft.background = color;
        },
      ),
      this._renderSlider({
        label: "Helligkeit des Hintergrunds",
        min: 1,
        max: 100,
        format: (value) => `${value} %`,
        read: () => this._draft.backgroundBrightness,
        write: (value) => {
          this._draft.backgroundBrightness = value;
        },
      }),
    );
    field.append(createElement("legend", "", "Hintergrund"), check, sliders);
    this._updates.push(() => {
      field.hidden = !this._isChase();
      input.checked = Boolean(this._draft.background);
      sliders.hidden = !this._draft.background;
    });
    return field;
  }

  _renderMotion() {
    const field = createElement("div", "field");
    const isMoving = () => !this._isPattern();
    const isCycle = () => this._draft.type === "color_cycle";
    const check = createElement("label", "check");
    const follows = createElement("input");
    follows.type = "checkbox";
    follows.addEventListener("change", () => this._change({ followsMixer: follows.checked }));
    check.append(follows, createElement("span", "", "Tempo vom Mixer übernehmen"));
    this._updates.push(() => {
      field.hidden = !isMoving();
      check.hidden = isCycle();
      follows.checked = this._draft.followsMixer;
    });
    field.append(
      this._renderChoices("Richtung", DIRECTIONS, "direction", isMoving),
      this._renderChoices(
        "Länge",
        LENGTHS,
        "length",
        () => this._isChase(),
        undefined,
        (value) => value !== "long" || !this._isDouble(),
      ),
      this._renderChoices("Übergang", TRANSITIONS, "transition", isCycle),
      check,
      this._renderSlider({
        label: "Tempo",
        min: 1,
        max: MAX_SPEED,
        format: (value) => `${value} cm/s`,
        read: () => this._draft.speed,
        write: (value) => {
          this._draft.speed = value;
        },
        isVisible: () => !isCycle() && !this._draft.followsMixer,
      }),
      this._renderSlider({
        label: "Dauer pro Farbe",
        min: 0.1,
        max: 10,
        step: 0.1,
        format: (value) => `${value.toLocaleString("de")} s`,
        read: () => this._draft.duration,
        write: (value) => {
          this._draft.duration = value;
        },
        isVisible: isCycle,
      }),
    );
    return field;
  }

  _renderCanvas() {
    const field = createElement("fieldset", "field");
    const canvas = createElement("div", "canvas");
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", "Pixel der Bar, zum Malen darüberziehen");
    const cells = Array.from({ length: PIXEL_COUNT }, () => createElement("span"));
    canvas.append(...cells);
    let previousIndex;
    const paint = (event) => {
      const { left, width } = canvas.getBoundingClientRect();
      const share = (event.clientX - left) / width;
      const index = Math.min(PIXEL_COUNT - 1, Math.max(0, Math.floor(share * PIXEL_COUNT)));
      const start = previousIndex ?? index;
      // A fast stroke skips cells, so everything in between gets painted too.
      for (let i = Math.min(start, index); i <= Math.max(start, index); i += 1) {
        this._draft.pixels[i] = [...this._draft.brush];
      }
      previousIndex = index;
      this._update();
    };
    canvas.addEventListener("pointerdown", (event) => {
      canvas.setPointerCapture(event.pointerId);
      previousIndex = undefined;
      paint(event);
    });
    canvas.addEventListener("pointermove", (event) => {
      if (canvas.hasPointerCapture(event.pointerId)) paint(event);
    });

    const tools = createElement("div", "slots");
    const addTool = (label, action) => {
      const button = createElement("button", "slot-action", label);
      button.addEventListener("click", () => {
        action();
        this._update();
      });
      tools.append(button);
    };
    addTool("Alles füllen", () => {
      this._draft.pixels = this._draft.pixels.map(() => [...this._draft.brush]);
    });
    addTool("Verlauf", () => this._fillGradient());
    addTool("Spiegeln", () => {
      const half = this._draft.pixels.slice(0, PIXEL_COUNT / 2);
      this._draft.pixels = [...half, ...half.toReversed()].map((pixel) => [...pixel]);
    });
    addTool("Alles aus", () => {
      this._draft.pixels = this._draft.pixels.map(() => [0, 0, 0]);
    });

    const hint = createElement("p", "hint");
    field.append(
      createElement("legend", "", "Pixel"),
      canvas,
      tools,
      createElement("span", "field-label", "Pinsel"),
      ...this._renderColorSliders(
        () => this._draft.brush,
        (brush) => {
          this._draft.brush = brush;
        },
      ),
      this._renderSlider({
        label: "Helligkeit",
        min: 0,
        max: 100,
        format: (value) => (value ? `${value} %` : "Aus"),
        read: () => this._draft.brush[2],
        write: (value) => {
          this._draft.brush[2] = value;
        },
      }),
      hint,
    );
    this._updates.push(() => {
      field.hidden = !this._isPattern();
      if (field.hidden) return;
      canvas.style.background = toPatternGradient(this._draft.pixels);
      const colorCount = new Set(this._draft.pixels.map(toHex)).size;
      const seconds = (colorCount + 2) * MESSAGE_SECONDS;
      hint.textContent = `${colorCount} ${colorCount === 1 ? "Farbe" : "Farben"}, Übertragung etwa ${seconds.toLocaleString("de", { maximumFractionDigits: 1 })} s pro Bar.`;
    });
    return field;
  }

  _fillGradient() {
    const { pixels, brush } = this._draft;
    const isLit = (pixel) => pixel[2] > 0;
    const from = isLit(pixels[0]) ? pixels[0] : brush;
    const to = isLit(pixels.at(-1)) ? pixels.at(-1) : [(from[0] + 120) % 360, from[1], from[2]];
    const hueDistance = ((to[0] - from[0] + 540) % 360) - 180;
    this._draft.pixels = pixels.map((_, index) => {
      const step = Math.floor((index / PIXEL_COUNT) * GRADIENT_STEPS);
      const share = step / (GRADIENT_STEPS - 1);
      return [
        Math.round(from[0] + hueDistance * share + 360) % 360,
        Math.round(from[1] + (to[1] - from[1]) * share),
        Math.round(from[2] + (to[2] - from[2]) * share),
      ];
    });
  }

  _renderAnimation() {
    const field = createElement("div", "field");
    const isAnimated = () => this._isPattern() && this._draft.animation !== "none";
    const createRange = (label, key, max, unit) =>
      ["Mindestens", "Höchstens"].map((prefix, index) =>
        this._renderSlider({
          label: `${label}, ${prefix.toLowerCase()}`,
          min: 1,
          max,
          format: (value) => `${value} ${unit}`,
          read: () => this._draft.animationSettings[key][index],
          write: (value) => {
            const limits = [...this._draft.animationSettings[key]];
            limits[index] = value;
            if (limits[0] > limits[1]) limits[1 - index] = value;
            this._draft.animationSettings[key] = limits;
          },
          isVisible: isAnimated,
        }),
      );
    field.append(
      this._renderChoices("Animation", ANIMATIONS, "animation", () => this._isPattern()),
      ...createRange("Frequenz", "frequency", 10, "Hz"),
      ...createRange("Dauer", "duration", 30, "s"),
      ...createRange("Pause", "pause", 30, "s"),
      this._renderSlider({
        label: "Minimale Helligkeit",
        min: 0,
        max: 100,
        format: (value) => `${value} %`,
        read: () => this._draft.animationSettings.min_brightness,
        write: (value) => {
          this._draft.animationSettings.min_brightness = value;
        },
        isVisible: isAnimated,
      }),
    );
    this._updates.push(() => {
      field.hidden = !this._isPattern();
    });
    return field;
  }

  _renderActions() {
    this._error = createElement("p", "message");
    this._error.setAttribute("role", "alert");
    const warning = createElement(
      "p",
      "hint",
      "Schnelles Blinken kann bei lichtempfindlicher Epilepsie Anfälle auslösen.",
    );
    this._updates.push(() => {
      const { type, duration, transition, animation, animationSettings } = this._draft;
      const isFastCycle = type === "color_cycle" && transition === "step" && duration < 0.4;
      const isFastAnimation =
        this._isPattern() && animation !== "none" && animationSettings.frequency[1] > 3;
      warning.hidden = !isFastCycle && !isFastAnimation;
    });

    const actions = createElement("div", "editor-actions");
    const saveButton = createElement("button", "primary", "Speichern");
    saveButton.type = "submit";
    const testButton = createElement("button", "", "Testen");
    testButton.addEventListener("click", () =>
      this._run(() => this._callbacks.onTest(this._buildEffect())),
    );
    const cancelButton = createElement("button", "", "Abbrechen");
    cancelButton.addEventListener("click", () => this.element.close());
    this._deleteButton = createElement("button", "delete", "Löschen");
    this._deleteButton.addEventListener("click", () => this._delete());
    this._buttons = [saveButton, testButton, this._deleteButton];
    actions.append(saveButton, testButton, cancelButton, this._deleteButton);
    return [this._error, warning, actions];
  }

  _buildEffect() {
    const draft = this._draft;
    const name = draft.name.trim();
    if (this._isPattern()) {
      const animation = { mode: draft.animation, ...this._readAnimationSettings() };
      return {
        name,
        type: PATTERN_TYPE,
        pixels: draft.pixels,
        ...(draft.animation !== "none" && { animation }),
      };
    }
    const isCycle = draft.type === "color_cycle";
    return {
      name,
      type: draft.type,
      colors: this._colorLimits()[1] ? draft.colors : [],
      direction: draft.direction,
      ...(this._isChase() && { length: draft.length }),
      ...(this._isChase() &&
        draft.background && {
          background: draft.background,
          background_brightness: draft.backgroundBrightness,
        }),
      ...(isCycle && { duration: draft.duration, transition: draft.transition }),
      ...(!isCycle && !draft.followsMixer && { speed: draft.speed }),
    };
  }

  _readAnimationSettings() {
    const { duration, pause, frequency, min_brightness } = this._draft.animationSettings;
    return { duration, pause, frequency, min_brightness };
  }

  async _run(action) {
    this._showError("");
    for (const button of this._buttons) button.disabled = true;
    try {
      await action();
      return true;
    } catch (error) {
      this._showError(this._translate(error?.message ?? ""));
      return false;
    } finally {
      for (const button of this._buttons) button.disabled = false;
    }
  }

  _translate(message) {
    if (/already (exists|used)/.test(message)) return "Diesen Namen gibt es schon.";
    if (/Unknown command/i.test(message)) return "Bitte Home Assistant neu starten.";
    return `Das hat nicht geklappt: ${message}`;
  }

  async _save() {
    if (!this._draft.name.trim()) {
      this._showError("Gib dem Effekt einen Namen.");
      this._nameInput.focus();
      return;
    }
    const effect = this._buildEffect();
    if (await this._run(() => this._callbacks.onSave(effect, this._previousName))) {
      this._isSaved = true;
      this.element.close();
    }
  }

  async _delete() {
    if (!this._isDeleteArmed) {
      this._isDeleteArmed = true;
      this._deleteButton.textContent = "Wirklich löschen?";
      return;
    }
    if (await this._run(() => this._callbacks.onDelete(this._previousName))) {
      this.element.close();
    }
  }

  _showError(text) {
    this._error.textContent = text;
    this._error.hidden = !text;
  }
}
