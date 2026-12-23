// What differs between the systems a laptop can run: key names and the gestures with
// three or more fingers. The laptop says which one it runs when the phone connects.

const SYSTEMS = {
  linux: {
    keys: {},
    manyFingers: "Whatever your laptop's touchpad does",
  },
  windows: {
    keys: { MetaLeft: { label: "Win" } },
    manyFingers: "Whatever your laptop's touchpad does",
  },
  macos: {
    // Cmd is to a Mac what Ctrl is elsewhere, so it also stays down after a tap.
    keys: { AltLeft: { label: "Opt" }, MetaLeft: { label: "Cmd", sticky: true } },
    manyFingers: "Up shows all windows, down this app's, sideways changes the space",
  },
};

// Laptops with an older PalmPad don't say. They all run Linux.
export const system = (name) => SYSTEMS[name] ?? SYSTEMS.linux;
