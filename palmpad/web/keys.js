// The on-screen laptop keyboard: which keys exist and how presses behave.
// KeyLogic and the layout have no DOM; buildKeys() draws them.

import { system } from "./systems.js";

const key = (code, label, more = {}) => ({ code, label, ...more });
const letters = (text) => [...text].map((c) => key(`Key${c.toUpperCase()}`, c));
const symbol = (code, label, shifted) => key(code, label, { shifted });
// A symbol that needs Shift, offered as a key of its own.
const typed = (code, label) => key(code, label, { shift: true });

const SHIFT = key("ShiftLeft", "Shift", { sticky: true, width: 1.4, icon: "M12 5l7 8h-4v6H9v-6H5z" });
const BACKSPACE = key("Backspace", "Backspace", { width: 1.4, icon: "M9 6h11v12H9l-6-6zM12 9.5l5 5M17 9.5l-5 5" });
const arrow = (code, label, path) => key(code, label, { icon: path });
const ARROWS = [
  arrow("ArrowLeft", "Left", "M14 6l-6 6 6 6"),
  arrow("ArrowDown", "Down", "M6 10l6 6 6-6"),
  arrow("ArrowUp", "Up", "M6 14l6-6 6 6"),
  arrow("ArrowRight", "Right", "M10 6l6 6-6 6"),
];

const TOP = [
  key("Escape", "Esc"),
  key("Tab", "Tab"),
  key("ControlLeft", "Ctrl", { sticky: true }),
  key("AltLeft", "Alt", { sticky: true }),
  key("MetaLeft", "Super", { modifier: true, width: 1.3 }),
  ...ARROWS,
];
const layerKey = (layer, label) => ({ layer, label, width: 1.3 });
const bottom = (first, second) => [
  first,
  second,
  symbol("Comma", ",", "<"),
  key("Space", "Space", { width: 3.6 }),
  symbol("Period", ".", ">"),
  key("Enter", "Enter", { width: 1.8 }),
];

export const LAYERS = {
  letters: [
    TOP,
    letters("qwertyuiop"),
    letters("asdfghjkl"),
    [SHIFT, ...letters("zxcvbnm"), BACKSPACE],
    bottom(layerKey("symbols", "123"), layerKey("functions", "Fn")),
  ],
  symbols: [
    TOP,
    [..."1234567890"].map((d, i) => symbol(`Digit${d}`, d, "!@#$%^&*()"[i])),
    [
      symbol("Minus", "-", "_"),
      symbol("Equal", "=", "+"),
      symbol("BracketLeft", "[", "{"),
      symbol("BracketRight", "]", "}"),
      symbol("Backslash", "\\", "|"),
      symbol("Semicolon", ";", ":"),
      symbol("Quote", "'", '"'),
      symbol("Backquote", "`", "~"),
      symbol("Slash", "/", "?"),
    ],
    [
      SHIFT,
      typed("Digit2", "@"),
      typed("Digit3", "#"),
      typed("Minus", "_"),
      typed("Digit9", "("),
      typed("Digit0", ")"),
      typed("Semicolon", ":"),
      typed("Slash", "?"),
      BACKSPACE,
    ],
    bottom(layerKey("letters", "abc"), layerKey("functions", "Fn")),
  ],
  functions: [
    TOP,
    [1, 2, 3, 4, 5, 6].map((n) => key(`F${n}`, `F${n}`)),
    [7, 8, 9, 10, 11, 12].map((n) => key(`F${n}`, `F${n}`)),
    [
      key("Home", "Home"),
      key("End", "End"),
      key("PageUp", "PgUp"),
      key("PageDown", "PgDn"),
      key("Delete", "Del"),
      BACKSPACE,
    ],
    [
      layerKey("letters", "abc"),
      arrow("AudioVolumeDown", "Volume down", "M4 10v4h3l5 4V6L7 10zM16 12h5"),
      arrow("AudioVolumeUp", "Volume up", "M4 10v4h3l5 4V6L7 10zM16 12h5M18.5 9.5v5"),
      arrow("AudioVolumeMute", "Mute", "M4 10v4h3l5 4V6L7 10zM16 9.5l5 5M21 9.5l-5 5"),
      arrow("MediaPlayPause", "Play or pause", "M5 6l8 6-8 6zM16 6v12M20 6v12"),
      arrow("BrightnessDown", "Dimmer", "M12 9a3 3 0 100 6 3 3 0 000-6zM12 5.5v-.1M12 18.6v-.1M5.5 12h-.1M18.6 12h-.1"),
      arrow("BrightnessUp", "Brighter", "M12 9a3 3 0 100 6 3 3 0 000-6zM12 3v3M12 18v3M3 12h3M18 12h3"),
    ],
  ],
};

export const TYPING_KEYS = [TOP[0], TOP[1], ...ARROWS, key("Enter", "Enter", { width: 1.6 })];

// Behaves like a real keyboard with two conveniences: Ctrl, Alt and Shift stay
// down after a short tap until the next key, and symbols can bring their own Shift.
// `send(code, down)` receives what a physical keyboard would do.
export class KeyLogic {
  #send;
  #pressed = new Map(); // pointerId -> {key, addedShift}
  #modifiers = new Map(); // code -> {pointer, used, unlatch}

  constructor(send) {
    this.#send = send;
  }

  // Codes of the modifiers that are down, for highlighting.
  get active() {
    return new Set(this.#modifiers.keys());
  }

  down(pointerId, key) {
    if (key.sticky || key.modifier) {
      const current = this.#modifiers.get(key.code);
      if (current?.pointer != null) return; // second finger on the same key
      if (current) {
        current.pointer = pointerId;
        current.unlatch = true;
      } else {
        this.#modifiers.set(key.code, { pointer: pointerId, used: !key.sticky, unlatch: false });
        this.#send(key.code, true);
      }
      return;
    }
    if ([...this.#pressed.values()].some((p) => p.key.code === key.code)) return;
    for (const modifier of this.#modifiers.values()) modifier.used = true;
    const addedShift = Boolean(key.shift) && !this.#modifiers.has("ShiftLeft");
    if (addedShift) this.#send("ShiftLeft", true);
    this.#send(key.code, true);
    this.#pressed.set(pointerId, { key, addedShift });
  }

  up(pointerId) {
    for (const [code, modifier] of this.#modifiers) {
      if (modifier.pointer !== pointerId) continue;
      modifier.pointer = null;
      if (modifier.used || modifier.unlatch) this.#release(code);
      return;
    }
    const press = this.#pressed.get(pointerId);
    if (!press) return;
    this.#pressed.delete(pointerId);
    this.#send(press.key.code, false);
    if (press.addedShift) this.#send("ShiftLeft", false);
    if (this.#pressed.size) return;
    for (const [code, modifier] of this.#modifiers) {
      if (modifier.pointer == null) this.#release(code);
    }
  }

  releaseAll() {
    for (const { key, addedShift } of this.#pressed.values()) {
      this.#send(key.code, false);
      if (addedShift) this.#send("ShiftLeft", false);
    }
    this.#pressed.clear();
    for (const code of this.#modifiers.keys()) this.#release(code);
  }

  #release(code) {
    this.#modifiers.delete(code);
    this.#send(code, false);
  }
}

// Draws keyboards into `panels` ([element, rows or null for the full keyboard]).
export function buildKeys(panels, { send, onPress }) {
  const logic = new KeyLogic(send);
  const pressedCaps = new Map(); // pointerId -> element
  const caps = new Map(); // element -> key
  let layer = "letters";
  let names = system().keys; // code -> what this laptop's system calls the key

  const drawFull = (element) => element.replaceChildren(...LAYERS[layer].map(drawRow));

  function drawRow(row) {
    const line = document.createElement("div");
    line.className = "keys-row";
    line.append(...row.map(drawKey));
    return line;
  }

  function drawKey(key) {
    const definition = { ...key, ...names[key.code] };
    const cap = document.createElement("button");
    cap.type = "button";
    cap.tabIndex = -1;
    cap.style.flexGrow = definition.width ?? 1;
    if (definition.icon) {
      cap.setAttribute("aria-label", definition.label);
      cap.append(drawIcon(definition.icon));
    } else {
      cap.textContent = definition.label;
    }
    if (definition.label.length > 1) cap.classList.add("small");
    if (definition.code === "Space") cap.classList.add("space");
    caps.set(cap, definition);
    return cap;
  }

  function showModifiers() {
    const shift = logic.active.has("ShiftLeft");
    for (const [cap, definition] of caps) {
      if (!cap.isConnected) {
        caps.delete(cap);
        continue;
      }
      cap.classList.toggle("on", logic.active.has(definition.code));
      if (definition.icon || definition.label.length > 1) continue;
      cap.textContent = shift ? (definition.shifted ?? definition.label.toUpperCase()) : definition.label;
    }
  }

  function release(event) {
    pressedCaps.get(event.pointerId)?.classList.remove("down");
    pressedCaps.delete(event.pointerId);
    logic.up(event.pointerId);
    showModifiers();
  }

  for (const [element, rows] of panels) {
    if (rows) element.append(...rows.map(drawKey));
    else drawFull(element);

    element.addEventListener("pointerdown", (event) => {
      const cap = event.target.closest("button");
      const definition = caps.get(cap);
      if (!definition) return;
      onPress();
      if (definition.layer) {
        layer = definition.layer;
        drawFull(element);
      } else {
        cap.classList.add("down");
        pressedCaps.set(event.pointerId, cap);
        logic.down(event.pointerId, definition);
      }
      showModifiers();
    });
    element.addEventListener("pointerup", release);
    element.addEventListener("pointercancel", release);
    // Keeps focus in the text field and stops double-tap zoom.
    element.addEventListener("touchstart", (event) => event.preventDefault(), { passive: false });
    element.addEventListener("mousedown", (event) => event.preventDefault());
  }

  function releaseAll() {
    logic.releaseAll();
    for (const cap of pressedCaps.values()) cap.classList.remove("down");
    pressedCaps.clear();
    showModifiers();
  }

  return {
    releaseAll,
    rename(newNames) {
      releaseAll();
      names = newNames;
      for (const [element, rows] of panels) if (!rows) drawFull(element);
    },
  };
}

function drawIcon(path) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.append(document.createElementNS(ns, "path"));
  svg.firstChild.setAttribute("d", path);
  return svg;
}
