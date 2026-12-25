// Reads the laptop's QR code with this device's camera. Everybody gets the button, because
// what a device can do is only certain once somebody taps it.

import { readCode } from "./link.js";

const HINT = "Point it at the code on your laptop";
const HINT_MS = 2500;
const LOOK_EVERY_MS = 80;
const GIVE_UP_AFTER = 25; // failures in a row, which means there is no working reader

const TITLE = "Scan the code";
const MESSAGES = {
  laptop: [
    "Use your phone or tablet",
    "This looks like a laptop. Start PalmPad on it, then scan the code it shows with your phone or tablet.",
  ],
  reader: [
    "Use the camera app",
    "This browser can't read codes. Open your phone's own camera app and point it at the code on your laptop.",
  ],
  denied: [
    "PalmPad can't use the camera",
    "Allow the camera for this site in your browser's settings and try again. Your phone's own camera app works too.",
    true,
  ],
  missing: ["No camera found", "Scan the code on your laptop with another phone or tablet."],
  busy: ["The camera doesn't start", "Another app may be using it. Close that app and try again.", true],
};
const CAMERA_ERRORS = {
  NotAllowedError: "denied",
  SecurityError: "denied",
  NotFoundError: "missing",
};
const WRONG_CODES = {
  other: "That isn't a PalmPad code",
  elsewhere: "Scan that code with your phone's own camera app",
};

// `parts` are the elements of the dialog. `onCode` gets what `readCode` made of the code.
export function createScanner({ dialog, title, view, video, text, again }, onCode) {
  let run = null; // aborted when the camera is no longer needed
  let hintTimer = 0;

  async function open() {
    run?.abort();
    const current = (run = new AbortController());
    clearTimeout(hintTimer);
    title.textContent = TITLE;
    text.textContent = "Opening the camera…";
    view.hidden = false;
    again.hidden = true;
    const working = scan(current.signal);
    if (!dialog.open) dialog.showModal();
    const problem = await working;
    if (!problem || current.signal.aborted) return;
    current.abort();
    let canRetry;
    [title.textContent, text.textContent, canRetry = false] = MESSAGES[problem];
    view.hidden = true;
    again.hidden = !canRetry;
  }

  // Returns what went wrong, if anything.
  async function scan(signal) {
    // Not the browser's name: Chrome on large tablets says it runs on a desktop computer.
    if (!matchMedia("(pointer: coarse)").matches) return "laptop";
    const reader = await createReader();
    if (!reader || !navigator.mediaDevices) return "reader";
    if (signal.aborted) return null;

    let camera;
    try {
      camera = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: "environment", width: { ideal: 1280 }, height: { ideal: 720 } },
      });
    } catch (error) {
      return CAMERA_ERRORS[error.name] ?? "busy";
    }
    const release = () => {
      for (const track of camera.getTracks()) track.stop();
      if (video.srcObject === camera) video.srcObject = null;
    };
    // Closed or left while the phone was asking for permission.
    if (signal.aborted || document.hidden) {
      release();
      dialog.close();
      return null;
    }
    signal.addEventListener("abort", release);
    let lost = false;
    for (const track of camera.getTracks()) track.addEventListener("ended", () => (lost = true));

    video.srcObject = camera;
    try {
      await video.play();
    } catch {
      return "busy";
    }
    text.textContent = HINT;
    return look(reader, signal, () => lost);
  }

  async function look(reader, signal, isLost) {
    let failures = 0;
    for (let turn = 0; !signal.aborted; turn += 1) {
      if (isLost()) return "busy";
      try {
        // A terminal with a light background shows the code as a negative, which many
        // readers don't recognise.
        const codes = await reader.detect(turn % 2 ? negative(video) : video);
        failures = 0;
        for (const code of signal.aborted ? [] : codes) if (accept(code.rawValue)) return null;
      } catch {
        failures += 1;
        if (failures >= GIVE_UP_AFTER) return "reader";
      }
      await new Promise((resolve) => setTimeout(resolve, LOOK_EVERY_MS));
    }
    return null;
  }

  function accept(content) {
    const code = readCode(content, location);
    if (code.problem) {
      text.textContent = WRONG_CODES[code.problem];
      clearTimeout(hintTimer);
      hintTimer = setTimeout(() => (text.textContent = HINT), HINT_MS);
      return false;
    }
    dialog.close();
    onCode(code);
    return true;
  }

  function stop() {
    clearTimeout(hintTimer);
    run?.abort();
    run = null;
  }

  dialog.addEventListener("close", stop);
  again.addEventListener("click", open);
  document.addEventListener("visibilitychange", () => {
    // Android's question about the camera must not close it, so only once it runs.
    if (document.hidden && video.srcObject) dialog.close();
  });

  return { open };
}

async function createReader() {
  try {
    const formats = await BarcodeDetector.getSupportedFormats();
    return formats.includes("qr_code") ? new BarcodeDetector({ formats: ["qr_code"] }) : null;
  } catch {
    return null; // not in this browser
  }
}

let canvas = null;

function negative(video) {
  canvas ??= document.createElement("canvas");
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  const context = canvas.getContext("2d");
  context.drawImage(video, 0, 0);
  context.globalCompositeOperation = "difference";
  context.fillStyle = "#fff";
  context.fillRect(0, 0, canvas.width, canvas.height);
  return canvas;
}
