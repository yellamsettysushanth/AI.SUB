// Makes thousands of random edits with the real editor code. Prints every resulting list of subtitles.
import fs from "node:fs";

const folder = new URL("../frontend/src/studio/", import.meta.url);
const asUrl = (code) => "data:text/javascript," + encodeURIComponent(code);
globalThis.document = { getElementById: () => null };
const code = fs.readFileSync(new URL("editor-state.js", folder), "utf8")
  .replace("./api.js", asUrl("export const api = { saveSubtitles: async () => {} }"))
  .replace("./util.js", asUrl(fs.readFileSync(new URL("util.js", folder), "utf8")));
const { EditorState } = await import(asUrl(code));

const { segments, duration, seed } = JSON.parse(fs.readFileSync(0, "utf8"));
let state = seed;
const random = () => (state = (state * 48271) % 2147483647) / 2147483647;
const pick = (list) => list[Math.floor(random() * list.length)];
const results = [];
for (let run = 0; run < 40; run++) {
  const editor = new EditorState("x", { segments: segments.slice(0, 3 + Math.floor(random() * 20)), style: {} }, duration);
  editor.queueSave = () => {};
  const first = JSON.stringify(editor.segments);
  for (let i = 0; i < 100; i++) {
    const s = pick(editor.segments);
    const action = s ? pick(["text", "time", "time", "remove", "add", "split", "split", "merge", "undo", "redo"]) : "add";
    if (action === "text") editor.setText(s.id, pick(["", "a", "  spaced  out ", "one two three four", s.text + " more", "日本 😀", "line\nbreak"]));
    if (action === "time") editor.setTimes(s.id, pick([s.start + random() * 4 - 2, -5, random() * duration]), pick([s.end + random() * 4 - 2, 9999, random() * duration]));
    if (action === "remove") editor.remove(s.id);
    if (action === "add") editor.add(random() * (duration + 6) - 3);
    if (action === "split") editor.split(s.id, pick([{}, { position: Math.floor(random() * (s.text.length + 3)) - 1 }, { time: s.start + random() * (s.end - s.start) }]));
    if (action === "merge") editor.mergeNext(s.id);
    if (action === "undo") editor.undo();
    if (action === "redo") editor.redo();
    results.push(editor.segments);
  }
  while (editor.past.length) editor.undo();
  if (JSON.stringify(editor.segments) !== first) throw new Error("Undoing everything did not bring back the start");
}
console.log(JSON.stringify(results));
