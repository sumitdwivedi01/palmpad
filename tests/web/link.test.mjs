import assert from "node:assert/strict";
import test from "node:test";
import { readCode } from "../../palmpad/web/link.js";

const FIELDS = `k=${"K".repeat(24)}&f=${"F".repeat(43)}&a=192.168.1.23,10.42.0.1&p=47800&n=laptop`;
const LOCAL_KEY = "aB3_-".repeat(5).slice(0, 24);
const website = new URL("https://palmpad.vercel.app/app/");
const laptop = new URL("https://192.168.1.23:47800/");

test("the code on the laptop pairs with it", () => {
  const { pairing, hash } = readCode(`${website}#${FIELDS}`, website);
  assert.deepEqual(pairing, {
    key: "K".repeat(24),
    fingerprint: "F".repeat(43),
    addresses: ["192.168.1.23", "10.42.0.1"],
    port: 47800,
    name: "laptop",
  });
  assert.equal(hash, `#${FIELDS}`);
});

test("the page's own old code in its address doesn't matter", () => {
  assert.ok(readCode(`${website}#${FIELDS}`, new URL(`${website}#k=old`)).pairing);
});

test("a laptop that serves the page itself has a shorter code", () => {
  assert.equal(readCode(`${laptop}#${LOCAL_KEY}`, laptop).pairing.key, LOCAL_KEY);
});

test("codes for the other kind of page need the camera app", () => {
  assert.deepEqual(readCode(`${laptop}#${LOCAL_KEY}`, website), { problem: "elsewhere" });
  assert.deepEqual(readCode(`${website}#${FIELDS}`, laptop), { problem: "elsewhere" });
  assert.deepEqual(readCode(`https://10.0.0.7:47800/#${LOCAL_KEY}`, laptop), { problem: "elsewhere" });
});

test("everything else is refused, and nobody is sent there", () => {
  for (const text of [
    "",
    "hello",
    "WIFI:S:Home;T:WPA;P:secret;;",
    "javascript:alert(1)",
    "https://example.com/",
    `https://example.com/app/#${FIELDS}`,
    `https://palmpad.vercel.app.example.com/app/#${FIELDS}`,
    `https://example.com/#${LOCAL_KEY}`,
    `https://192.168.1.1/login#${LOCAL_KEY}`,
    "https://192.168.1.1/#settings",
    `${website}`,
    `${website}#something`,
    `${website}#${FIELDS.replace("p=47800", "p=99999")}`,
    `${website}#${FIELDS.replace("a=192.168.1.23,10.42.0.1", "a=example.com")}`,
    `${website}#${FIELDS.replace("F".repeat(43), "short")}`,
  ]) {
    assert.deepEqual(readCode(text, website), { problem: "other" }, text);
  }
});
