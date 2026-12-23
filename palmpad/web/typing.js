// Mirrors a text field on the phone to the laptop. Phone keyboards rewrite what
// was already typed (autocorrect, swipe typing, voice), so single key presses are
// no use. Comparing the field before and after each change covers all of them.

export function difference(before, after) {
  const a = [...before];
  const b = [...after];
  let same = 0;
  while (same < a.length && same < b.length && a[same] === b[same]) same += 1;
  return { backspaces: a.length - same, text: b.slice(same).join("") };
}

// `type(text, backspaces)` sends to the laptop.
export function mirrorTyping(field, type) {
  let sent = "";

  const reset = () => {
    sent = "";
    field.value = "";
  };

  field.addEventListener("input", () => {
    const { backspaces, text } = difference(sent, field.value);
    if (backspaces || text) type(text, backspaces);
    sent = field.value;
    // A finished line will not be corrected any more.
    if (text.endsWith("\n")) reset();
  });

  // Nothing changes in an empty field, so there is no input event to compare.
  field.addEventListener("keydown", (event) => {
    if (event.key === "Backspace" && field.value === "") type("", 1);
  });

  return { reset };
}
