import assert from "node:assert/strict";
import test from "node:test";
import { execFileSync } from "node:child_process";
import { KeyLogic, LAYERS, TYPING_KEYS } from "../../palmpad/web/keys.js";
import { parsePairing } from "../../palmpad/web/link.js";
import { system } from "../../palmpad/web/systems.js";
import { difference } from "../../palmpad/web/typing.js";

const CTRL = { code: "ControlLeft", sticky: true };
const SHIFT = { code: "ShiftLeft", sticky: true };
const SUPER = { code: "MetaLeft", modifier: true };
const key = (code, more) => ({ code, ...more });

function run(script) {
  const sent = [];
  const logic = new KeyLogic((code, down) => sent.push((down ? "+" : "-") + code));
  script(logic, sent);
  return sent.join(" ");
}

test("a key", () => {
  assert.equal(run((k) => (k.down(1, key("KeyA")), k.up(1))), "+KeyA -KeyA");
});

test("tapping Ctrl, then a key", () => {
  assert.equal(
    run((k) => (k.down(1, CTRL), k.up(1), k.down(2, key("KeyC")), k.up(2), k.down(3, key("KeyV")), k.up(3))),
    "+ControlLeft +KeyC -KeyC -ControlLeft +KeyV -KeyV",
  );
});

test("holding Ctrl for several keys", () => {
  assert.equal(
    run((k) => {
      k.down(1, CTRL);
      for (const code of ["KeyC", "KeyV"]) k.down(2, key(code)), k.up(2);
      k.up(1);
    }),
    "+ControlLeft +KeyC -KeyC +KeyV -KeyV -ControlLeft",
  );
});

test("tapping Ctrl twice turns it off", () => {
  assert.equal(run((k) => (k.down(1, CTRL), k.up(1), k.down(1, CTRL), k.up(1))), "+ControlLeft -ControlLeft");
});

test("two sticky keys combine", () => {
  assert.equal(
    run((k) => (k.down(1, CTRL), k.up(1), k.down(1, SHIFT), k.up(1), k.down(1, key("KeyT")), k.up(1))),
    "+ControlLeft +ShiftLeft +KeyT -KeyT -ControlLeft -ShiftLeft",
  );
});

test("Super alone is a plain press, so it opens the overview", () => {
  assert.equal(run((k) => (k.down(1, SUPER), k.up(1))), "+MetaLeft -MetaLeft");
});

test("symbols bring their own Shift, unless it is already down", () => {
  const at = key("Digit2", { shift: true });
  assert.equal(run((k) => (k.down(1, at), k.up(1))), "+ShiftLeft +Digit2 -Digit2 -ShiftLeft");
  assert.equal(
    run((k) => (k.down(1, SHIFT), k.up(1), k.down(1, at), k.up(1))),
    "+ShiftLeft +Digit2 -Digit2 -ShiftLeft",
  );
});

test("overlapping keys while typing fast", () => {
  assert.equal(
    run((k) => (k.down(1, key("KeyA")), k.down(2, key("KeyB")), k.up(1), k.up(2))),
    "+KeyA +KeyB -KeyA -KeyB",
  );
});

test("everything is released when the screen closes", () => {
  const sent = run((k) => (k.down(1, CTRL), k.up(1), k.down(2, key("KeyA")), k.releaseAll(), k.up(2)));
  assert.equal(sent, "+ControlLeft +KeyA -KeyA -ControlLeft");
});

test("the laptop knows every key on the phone", () => {
  const python = "from palmpad.keys import KEY_NAMES; print(*KEY_NAMES)";
  const known = new Set(execFileSync("python3", ["-c", python], { encoding: "utf8" }).trim().split(" "));
  const shown = [...Object.values(LAYERS).flat(2), ...TYPING_KEYS].filter((k) => k.code);
  assert.deepEqual(shown.filter((k) => !known.has(k.code)), []);
  for (const { layer } of Object.values(LAYERS).flat(2)) if (layer) assert.ok(LAYERS[layer]);
});

test("typing differences", () => {
  assert.deepEqual(difference("", "a"), { backspaces: 0, text: "a" });
  assert.deepEqual(difference("teh", "the "), { backspaces: 2, text: "he " });
  assert.deepEqual(difference("hello", "hell"), { backspaces: 1, text: "" });
  assert.deepEqual(difference("ok 👍", "ok "), { backspaces: 1, text: "" });
  assert.deepEqual(difference("same", "same"), { backspaces: 0, text: "" });
});

test("pairing links", () => {
  const print = "A".repeat(43);
  assert.equal(parsePairing(""), null);
  assert.deepEqual(parsePairing("#abc_-9"), { key: "abc_-9" });
  assert.deepEqual(parsePairing(`#k=x&f=${print}&a=10.0.0.2,192.168.1.5&p=47800&n=my-laptop`), {
    key: "x",
    fingerprint: print,
    addresses: ["10.0.0.2", "192.168.1.5"],
    port: 47800,
    name: "my-laptop",
  });
  // Nothing from a link may add lines to the connection description.
  for (const bad of ["f=short&a=10.0.0.2&p=1", `f=${print}&a=evil%0D%0Aa&p=1`, `f=${print}&a=1.2.3.4&p=x`]) {
    assert.equal(parsePairing(`#k=x&${bad}`), null);
  }
});

test("every system names keys that exist", () => {
  const codes = new Set(Object.values(LAYERS).flat(2).map((k) => k.code));
  for (const name of ["linux", "windows", "macos"]) {
    for (const code of Object.keys(system(name).keys)) assert.ok(codes.has(code), code);
    assert.ok(system(name).manyFingers);
  }
  assert.notEqual(system("macos"), system("linux"));
  assert.equal(system(undefined), system("linux"));
});

test("on a Mac, tapping Cmd holds it for the next key", () => {
  const cmd = { ...LAYERS.letters[0].find((k) => k.code === "MetaLeft"), ...system("macos").keys.MetaLeft };
  assert.equal(
    run((k) => (k.down(1, cmd), k.up(1), k.down(2, key("KeyC")), k.up(2))),
    "+MetaLeft +KeyC -KeyC -MetaLeft",
  );
});
