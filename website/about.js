// The phone and laptop at the top of the page, and below, the install commands.
//
// The demo shows the two ideas behind PalmPad: moving is relative, like a touchpad,
// and the palm rest ignores touches.

const $ = (id) => document.getElementById(id);
const phone = $("phone");
const screen = $("screen");

const pointer = { x: 0.42, y: 0.4 }; // 0 to 1 across the laptop's screen
const finger = { x: 0.5, y: 0.35 }; // 0 to 1 across the phone
let rest = 0.3;

function draw() {
  $("pointer").style.transform = `translate(${pointer.x * screen.clientWidth}px, ${pointer.y * screen.clientHeight}px)`;
  $("finger").style.transform = `translate(${finger.x * phone.clientWidth}px, ${finger.y * phone.clientHeight}px)`;
}

const within = (value, low, high) => Math.min(high, Math.max(low, value));

function moveTo(x, y) {
  pointer.x = within(pointer.x + (x - finger.x) * 0.9, 0, 0.96);
  pointer.y = within(pointer.y + (y - finger.y) * 1.3, 0, 0.93);
  finger.x = x;
  finger.y = y;
  draw();
}

function click() {
  const ring = document.createElement("span");
  ring.className = "click";
  ring.style.left = `${pointer.x * 100}%`;
  ring.style.top = `${pointer.y * 100}%`;
  ring.addEventListener("animationend", () => ring.remove());
  screen.append(ring);
}

const place = (event) => {
  const box = phone.getBoundingClientRect();
  return { x: (event.clientX - box.left) / box.width, y: (event.clientY - box.top) / box.height };
};

let start = null;

phone.addEventListener("pointerenter", (event) => {
  stopShowing();
  Object.assign(finger, place(event)); // like putting a finger down: nothing moves yet
  draw();
});

phone.addEventListener("pointerdown", (event) => {
  start = { ...place(event), time: event.timeStamp };
});

phone.addEventListener("pointermove", (event) => {
  const { x, y } = place(event);
  const resting = y > 1 - rest;
  $("finger").hidden = resting;
  $("rest-label").textContent = resting ? "Ignored" : "Palm rest";
  if (resting) Object.assign(finger, { x, y });
  else moveTo(x, y);
});

phone.addEventListener("pointerup", (event) => {
  const { x, y } = place(event);
  const still = start && Math.hypot(x - start.x, y - start.y) < 0.05;
  if (still && y < 1 - rest && event.timeStamp - start.time < 300) click();
});

phone.addEventListener("pointerleave", () => {
  $("finger").hidden = false;
  $("rest-label").textContent = "Palm rest";
  finger.y = Math.min(finger.y, 1 - rest - 0.1);
  draw();
});

$("rest-size").addEventListener("input", (event) => {
  stopShowing();
  rest = Number(event.target.value) / 100;
  $("rest").style.height = `${rest * 100}%`;
  $("rest").style.visibility = rest ? "visible" : "hidden";
  finger.y = Math.min(finger.y, 1 - rest - 0.1);
  draw();
});

// Until someone tries it, a finger circles slowly and the pointer follows.
let showing = !matchMedia("(prefers-reduced-motion: reduce)").matches;
const stopShowing = () => (showing = false);

function show(time) {
  if (!showing) return;
  const turn = time / 1500;
  moveTo(0.5 + 0.24 * Math.sin(turn), 0.35 + 0.13 * Math.sin(turn * 2));
  requestAnimationFrame(show);
}

draw();
addEventListener("resize", draw);
if (showing) requestAnimationFrame(show);

// A phone that is already paired can go straight to the app.
try {
  if (localStorage.getItem("palmpad-laptop")) $("open-app").hidden = false;
} catch {
  // Storage is blocked. The button stays hidden.
}

// Open the instructions for the laptop this page is read on. On a phone all systems
// stay as they are, because it says nothing about the laptop.
function currentSystem() {
  const { userAgent, platform, maxTouchPoints } = navigator;
  if (/Android/.test(userAgent)) return null;
  if (/Win/.test(platform)) return "windows";
  if (/Mac/.test(platform) && maxTouchPoints < 2) return "macos"; // iPads say Mac too
  return /Linux/.test(platform) ? "linux" : null;
}

const own = document.querySelector(`details[data-system="${currentSystem()}"]`);
if (own) own.open = true; // the browser closes the others, which share its name

for (const command of document.querySelectorAll(".command")) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = "Copy";
  button.addEventListener("click", async () => {
    await navigator.clipboard.writeText(command.querySelector("code").textContent);
    button.textContent = "Copied";
    setTimeout(() => (button.textContent = "Copy"), 1500);
  });
  command.append(button);
}
