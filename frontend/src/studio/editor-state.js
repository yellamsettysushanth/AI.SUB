// The subtitles being edited: every change, undo and redo, and automatic saving.
import { api } from "./api.js";
import { clamp, round3 } from "./util.js";

export const MIN_LENGTH = 0.1;
const WRITER = `tab-${Math.random().toString(36).slice(2)}${Date.now().toString(36)}`;     // tells the server which tab is saving
let counter = 0;
const newId = () => `n${Date.now().toString(36)}${(counter++).toString(36)}`;
const plain = (text) => text.replace(/\s+/g, " ").trim();

export class EditorState {
  constructor(jobId, { segments, style, revision }, duration) {
    this.jobId = jobId;
    this.duration = duration;
    this.revision = revision ?? null;
    this.now = { segments, style };        // never changed in place, so old versions stay valid for undo
    this.past = [];
    this.future = [];
    this.lastKey = null;
    this.listeners = new Set();
    this.saveState = "saved";              // saved, pending, saving, error
  }

  get segments() { return this.now.segments; }
  get style() { return this.now.style; }
  index(id) { return this.segments.findIndex((s) => s.id === id); }
  get(id) { return this.segments.find((s) => s.id === id); }

  subscribe(fn) { this.listeners.add(fn); return () => this.listeners.delete(fn); }
  emit(reason) { for (const fn of this.listeners) fn(reason); }

  /** `key` groups quick changes to the same thing, like typing a word, into one undo step. */
  commit(next, key = null) {
    const time = Date.now();
    const joined = key && key === this.lastKey && time - this.lastTime < 1200;
    if (!joined) { this.past.push(this.now); if (this.past.length > 300) this.past.shift(); }
    this.future = [];
    this.lastKey = key;
    this.lastTime = time;
    this.now = { ...this.now, ...next };
    this.changed(key?.startsWith("text:") ? "text" : "edit");
  }

  undo() { this.move(this.past, this.future); }
  redo() { this.move(this.future, this.past); }
  move(from, to) {
    if (!from.length) return;
    to.push(this.now);
    this.now = from.pop();
    this.lastKey = null;
    this.changed("history");
  }
  changed(reason) { this.queueSave(); this.emit(reason); }

  // ---------- edits ----------
  replace(index, count, ...items) {
    const list = this.segments.slice();
    list.splice(index, count, ...items);
    return list;
  }

  setText(id, text) {
    const i = this.index(id);
    if (i < 0 || this.segments[i].text === text) return;
    this.commit({ segments: this.replace(i, 1, { ...this.segments[i], text, review: [] }) }, `text:${id}`);
  }

  markChecked(id) {
    const i = this.index(id);
    this.commit({ segments: this.replace(i, 1, { ...this.segments[i], review: [] }) });
  }

  /** The free room around a subtitle, so it can never overlap its neighbours. */
  room(id) {
    const i = this.index(id);
    return { low: i > 0 ? this.segments[i - 1].end : 0, high: i + 1 < this.segments.length ? this.segments[i + 1].start : this.duration };
  }

  /** Returns a message when the time had to be corrected, otherwise null. */
  setTimes(id, start, end, key = null) {
    const i = this.index(id), old = this.segments[i], { low, high } = this.room(id);
    let s = clamp(start, low, high - MIN_LENGTH), e = clamp(end, low + MIN_LENGTH, high), note = null;
    if (s !== start || e !== end) note = "Adjusted so it doesn't overlap the next or previous subtitle.";
    if (e - s < MIN_LENGTH) {
      if (start !== old.start) s = e - MIN_LENGTH; else e = s + MIN_LENGTH;
      note = "The end has to be after the start.";
    }
    s = round3(s); e = round3(e);
    if (s !== old.start || e !== old.end) this.commit({ segments: this.replace(i, 1, { ...old, start: s, end: e }) }, key);
    return note;
  }

  remove(id) { this.commit({ segments: this.replace(this.index(id), 1) }); }

  /** Add an empty subtitle at a time, or in the next free gap. Returns its id, or null when nothing fits. */
  add(time) {
    const list = this.segments;
    let i = list.findIndex((s) => s.end > time);
    if (i < 0) i = list.length;
    for (; i <= list.length; i++) {
      const low = Math.max(i > 0 ? list[i - 1].end : 0, time);
      const high = i < list.length ? list[i].start : this.duration;
      if (high - low >= 0.3) {
        const item = { id: newId(), start: round3(low), end: round3(Math.min(low + 2, high)), text: "", words: [], confidence: null, review: [] };
        this.commit({ segments: this.replace(i, 0, item) });
        return item.id;
      }
    }
    return null;
  }

  /** Split at a text position, or at a moment in the video. Returns the id of the second half. */
  split(id, { position = null, time = null } = {}) {
    const i = this.index(id), seg = this.segments[i];
    if (seg.end - seg.start < 2 * MIN_LENGTH) return null;
    const text = seg.text;
    const words = plain(seg.words.map((w) => w.t).join("")) === plain(text) ? seg.words : [];
    const gaps = [...text.matchAll(/\s+/g)].map((m) => m.index).filter((p) => p > 0 && p < text.trimEnd().length);
    const nearest = (target) => gaps.reduce((best, p) => (Math.abs(p - target) < Math.abs(best - target) ? p : best), gaps[0] ?? Math.floor(text.length / 2));

    if (position === null || position <= 0 || position >= text.length) {
      if (time !== null && words.length > 1) {
        let k = words.findIndex((w) => (w.s + w.e) / 2 >= time);
        k = clamp(k < 0 ? words.length - 1 : k, 1, words.length - 1);
        position = nearest(words.slice(0, k).map((w) => w.t).join("").length - 1);
      } else {
        const share = time !== null ? (time - seg.start) / (seg.end - seg.start) : 0.5;
        position = nearest(text.length * share);
      }
    }
    const before = text.slice(0, position).trim(), after = text.slice(position).trim();
    let k = 0;
    for (let used = 0; k < words.length && used + plain(words[k].t).length <= plain(before).replace(/ /g, "").length; k++) used += plain(words[k].t).length;
    let cut = time;
    if (words.length && k > 0 && k < words.length) cut = time !== null && time >= words[k - 1].e && time <= words[k].s ? time : words[k].s;
    else if (cut === null) cut = seg.start + (seg.end - seg.start) * (position / Math.max(1, text.length));
    cut = round3(clamp(cut, seg.start + MIN_LENGTH, seg.end - MIN_LENGTH));
    const second = { ...seg, id: newId(), start: cut, text: after, words: words.slice(k) };
    this.commit({ segments: this.replace(i, 1, { ...seg, end: cut, text: before, words: words.slice(0, k) }, second) });
    return second.id;
  }

  mergeNext(id) {
    const i = this.index(id), a = this.segments[i], b = this.segments[i + 1];
    if (!b) return;
    const scores = [a.confidence, b.confidence].filter((c) => c !== null);
    this.commit({ segments: this.replace(i, 2, {
      ...a, end: b.end, text: [a.text.trim(), b.text.trim()].filter(Boolean).join(" "),
      words: a.words.length && b.words.length ? [...a.words, { ...b.words[0], t: " " + b.words[0].t.trim() }, ...b.words.slice(1)] : [],
      confidence: scores.length ? Math.min(...scores) : null, review: [...new Set([...a.review, ...b.review])].slice(0, 5),
    }) });
  }

  setStyle(changes, key = null) { this.commit({ style: { ...this.style, ...changes } }, key && `style:${key}`); }

  // ---------- saving ----------
  /** Forget unsaved changes, because the newer version will be loaded. */
  discard() { clearTimeout(this.timer); this.saveState = "saved"; }

  queueSave() {
    this.saveState = "pending";
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.save(), 700);
  }

  /** Save right away. Resolves to true when the server has the newest version. */
  async save(leaving = false, force = false) {
    clearTimeout(this.timer);
    if (this.saveState === "saved") return true;
    if (this.saving) { await this.saving; if (this.saveState === "saved") return true; }
    const version = this.now;
    this.saveState = "saving";
    this.emit("save");
    this.saving = api.saveSubtitles(this.jobId, { ...version, revision: this.revision, writer: WRITER, force }, leaving ? { keepalive: JSON.stringify(version).length < 60000 } : {})
      .then((reply) => { this.revision = reply?.revision ?? this.revision; this.saveState = this.now === version ? "saved" : "pending"; this.saveError = null; })
      .catch((err) => {
        this.saveState = "error"; this.saveError = err;
        if (err.code === "offline" || err.code === "login_required") this.timer = setTimeout(() => this.save(), 4000);
      });
    await this.saving;
    this.saving = null;
    this.emit("save");
    return this.saveState === "saved";
  }
}
