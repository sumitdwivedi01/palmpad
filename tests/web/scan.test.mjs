// The scanner with a pretend device, camera and QR reader.
import assert from "node:assert/strict";
import test from "node:test";
import { createScanner } from "../../palmpad/web/scan.js";

const PAGE = "https://palmpad.vercel.app/app/";
const CODE = `${PAGE}#k=${"K".repeat(24)}&f=${"F".repeat(43)}&a=192.168.1.23&p=47800&n=laptop`;
const soon = (ms = 0) => new Promise((resolve) => setTimeout(resolve, ms));

class Dialog extends EventTarget {
  open = false;
  showModal() {
    assert.equal(this.open, false, "opened twice");
    this.open = true;
  }
  close() {
    if (!this.open) return;
    this.open = false;
    this.dispatchEvent(new Event("close"));
  }
}

class Track extends EventTarget {
  running = true;
  stop() {
    this.running = false;
  }
}

// `sees(image)` returns the texts in an image, which is "video" or "negative".
function setup({ touch = true, sees = () => [], formats = ["qr_code"], camera } = {}) {
  const tracks = [];
  const asked = [];
  globalThis.matchMedia = (query) => ({ matches: touch && query === "(pointer: coarse)" });
  globalThis.location = new URL(PAGE);
  globalThis.document = new EventTarget();
  document.hidden = false;
  document.createElement = () => ({ negative: true, getContext: () => ({ drawImage() {}, fillRect() {} }) });
  globalThis.BarcodeDetector = class {
    static getSupportedFormats = async () => formats;
    detect = async (image) => sees(image.negative ? "negative" : "video").map((rawValue) => ({ rawValue }));
  };
  if (!formats) delete globalThis.BarcodeDetector;
  const getUserMedia = async (wanted) => {
    asked.push(wanted);
    await camera?.();
    const track = new Track();
    tracks.push(track);
    return { getTracks: () => [track] };
  };
  Object.defineProperty(globalThis, "navigator", {
    value: { mediaDevices: { getUserMedia } },
    configurable: true,
  });
  const parts = {
    dialog: new Dialog(),
    title: {},
    view: {},
    video: { srcObject: null, play: async () => {} },
    text: {},
    again: new EventTarget(),
  };
  const codes = [];
  const scanner = createScanner(parts, (code) => codes.push(code));
  const cameraOff = () => parts.video.srcObject === null && tracks.every((track) => !track.running);
  return { ...parts, scanner, codes, tracks, asked, cameraOff };
}

const refuse = (name) => async () => {
  throw Object.assign(new Error(name), { name });
};

test("a code on the laptop connects, and the camera goes off", async () => {
  const s = setup({ sees: () => [CODE] });
  await s.scanner.open();
  assert.equal(s.codes.length, 1);
  assert.equal(s.codes[0].pairing.port, 47800);
  assert.equal(s.dialog.open, false);
  assert.ok(s.cameraOff());
  assert.equal(s.asked[0].video.facingMode, "environment");
  assert.equal(s.asked[0].audio, false);
});

test("a code on a light terminal is found in the negative", async () => {
  const s = setup({ sees: (image) => (image === "negative" ? [CODE] : []) });
  await s.scanner.open();
  assert.equal(s.codes.length, 1);
});

test("a laptop is told to use a phone, and its camera stays off", async () => {
  const s = setup({ touch: false });
  await s.scanner.open();
  assert.ok(s.dialog.open);
  assert.equal(s.title.textContent, "Use your phone or tablet");
  assert.ok(s.view.hidden && s.again.hidden);
  assert.equal(s.asked.length, 0);
});

test("browsers that can't read codes point to the camera app", async () => {
  for (const formats of [null, [], ["ean_13"]]) {
    const s = setup({ formats });
    await s.scanner.open();
    assert.equal(s.title.textContent, "Use the camera app");
    assert.equal(s.asked.length, 0);
  }
  const s = setup();
  delete navigator.mediaDevices; // a page without encryption
  await s.scanner.open();
  assert.equal(s.title.textContent, "Use the camera app");
});

test("other codes are named and ignored, and scanning goes on", async () => {
  let found = ["https://example.com/"];
  const s = setup({ sees: () => found });
  const done = s.scanner.open();
  await soon(30);
  assert.equal(s.text.textContent, "That isn't a PalmPad code");
  assert.ok(s.dialog.open);
  found = ["https://example.com/", CODE];
  await done;
  assert.equal(s.codes.length, 1);
});

test("camera trouble is explained, and trying again works", async () => {
  for (const [error, title, canRetry] of [
    ["NotAllowedError", "PalmPad can't use the camera", true],
    ["NotReadableError", "The camera doesn't start", true],
    ["NotFoundError", "No camera found", false],
  ]) {
    let camera = refuse(error);
    const s = setup({ camera: () => camera(), sees: () => [CODE] });
    await s.scanner.open();
    assert.equal(s.title.textContent, title);
    assert.equal(s.again.hidden, !canRetry);
    camera = async () => {};
    s.again.dispatchEvent(new Event("click"));
    await soon(20);
    assert.equal(s.codes.length, 1, error);
  }
});

test("closing it at any moment turns the camera off", async () => {
  for (const ms of [0, 5, 15, 40, 120]) {
    const s = setup({ camera: () => soon(10) });
    const done = s.scanner.open();
    await soon(ms);
    s.dialog.close();
    await done;
    assert.ok(s.cameraOff(), `after ${ms} ms`);
    assert.equal(s.dialog.open, false);
  }
});

test("nothing is accepted after closing", async () => {
  let answer;
  const s = setup();
  globalThis.BarcodeDetector = class {
    static getSupportedFormats = async () => ["qr_code"];
    detect = () => new Promise((resolve) => (answer = resolve));
  };
  const done = s.scanner.open();
  await soon(10);
  s.dialog.close();
  answer([{ rawValue: CODE }]);
  await done;
  assert.equal(s.codes.length, 0);
});

test("leaving the page turns the camera off, the question for permission doesn't", async () => {
  const s = setup({ camera: () => soon(20) });
  const done = s.scanner.open();
  await soon(5);
  document.hidden = true;
  document.dispatchEvent(new Event("visibilitychange"));
  assert.ok(s.dialog.open, "still asking");
  document.hidden = false;
  await soon(40);
  assert.ok(s.dialog.open && !s.cameraOff());
  document.hidden = true;
  document.dispatchEvent(new Event("visibilitychange"));
  await done;
  assert.ok(!s.dialog.open && s.cameraOff());
});

test("a camera another app takes away is noticed", async () => {
  const s = setup();
  const done = s.scanner.open();
  await soon(10);
  s.tracks[0].dispatchEvent(new Event("ended"));
  await done;
  assert.equal(s.title.textContent, "The camera doesn't start");
});

test("a reader that never works gives up instead of looking forever", async () => {
  const s = setup({
    sees: () => {
      throw new Error("service unavailable");
    },
  });
  await s.scanner.open();
  assert.equal(s.title.textContent, "Use the camera app");
  assert.ok(s.cameraOff());
});
