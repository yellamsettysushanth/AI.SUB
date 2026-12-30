// The list of subtitles, where text and times are edited.
import { formatTime, h, icon, iconButton, parseTime, toast } from "./util.js";

export class SubtitleList {
  constructor(state, player) {
    this.state = state;
    this.player = player;
    this.rows = new Map();
    this.caret = null;                       // where the cursor was, for splitting
    this.count = h("span", { class: "muted" });
    this.reviewButton = h("button", { type: "button", class: "review-jump", hidden: true, onclick: () => this.nextReview() });
    this.body = h("ol", { class: "sub-list" });
    this.empty = h("div", { class: "empty" }, h("p", {}, "There are no subtitles yet."), h("p", { class: "muted" }, "Move the video to the right moment, then add one."));
    this.node = h("div", { class: "list-panel" },
      h("div", { class: "list-head" }, this.count, this.reviewButton,
        h("button", { type: "button", class: "btn small", onclick: () => this.add() }, icon("plus"), "Add subtitle")),
      this.empty, this.body);
    this.render();
  }

  add() {
    this.player.video.pause();
    const id = this.state.add(this.player.video.currentTime);
    if (!id) return toast("There is no free space after this moment. Shorten or delete a subtitle first.", "error");
    this.focus(id);
  }

  focus(id, position = 0) {
    const row = this.rows.get(id);
    if (!row) return;
    row.node.scrollIntoView({ block: "center" });
    row.text.focus({ preventScroll: true });
    row.text.setSelectionRange(position, position);
    this.player.goTo(this.state.get(id).start);
  }

  nextReview() {
    const list = this.state.segments, now = this.player.video.currentTime;
    const next = list.find((s) => s.review.length && s.start > now + 0.01) || list.find((s) => s.review.length);
    if (next) { this.player.video.pause(); this.focus(next.id); }
  }

  split(id) {
    const seg = this.state.get(id), time = this.player.video.currentTime;
    const options = this.caret?.id === id && this.caret.position > 0 && this.caret.position < seg.text.length
      ? { position: this.caret.position }
      : time > seg.start + 0.1 && time < seg.end - 0.1 ? { time } : {};
    const second = this.state.split(id, options);
    if (!second) return toast("This subtitle is too short to split.", "error");
    this.caret = null;
    this.rows.get(second)?.node.scrollIntoView({ block: "nearest" });
  }

  createRow(id) {
    const row = { id };
    const timeInput = (which, label) => {
      const input = h("input", { class: "time-input", type: "text", inputmode: "decimal", "aria-label": label, title: `${label}. Arrow keys move it by 0.1 s.`, spellcheck: "false" });
      const apply = (value) => {
        const seg = this.state.get(id);
        const note = which === "start" ? this.state.setTimes(id, value, seg.end, `time:${id}`) : this.state.setTimes(id, seg.start, value, `time:${id}`);
        const now = this.state.get(id);
        input.value = formatTime(now[which]);
        this.player.goTo(which === "start" ? now.start : Math.max(now.start, now.end - 0.05));
        if (note) toast(note);
      };
      input.addEventListener("change", () => {
        const value = parseTime(input.value);
        if (value === null) { input.value = formatTime(this.state.get(id)[which]); return toast("Type a time like 01:23.500", "error"); }
        apply(value);
      });
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") input.blur();
        if (e.key === "ArrowUp" || e.key === "ArrowDown") { e.preventDefault(); apply(this.state.get(id)[which] + (e.key === "ArrowUp" ? 0.1 : -0.1)); }
      });
      return input;
    };
    row.number = h("button", { type: "button", class: "sub-number", title: "Go to this subtitle", onclick: () => this.player.goTo(this.state.get(id).start) });
    row.start = timeInput("start", "Start time");
    row.end = timeInput("end", "End time");
    row.text = h("textarea", { rows: "1", spellcheck: "true", lang: "en", maxlength: "1000", placeholder: "Type the subtitle" });
    row.text.addEventListener("input", () => { this.state.setText(id, row.text.value); this.grow(row); });
    const remember = () => { this.caret = { id, position: row.text.selectionStart }; };
    for (const event of ["keyup", "click", "blur"]) row.text.addEventListener(event, remember);
    row.review = h("div", { class: "review" });
    row.merge = iconButton("merge", "Merge with next", () => this.state.mergeNext(id));
    row.node = h("li", { class: "sub-row" },
      h("div", { class: "sub-meta" }, row.number, row.start, h("span", { class: "muted", "aria-hidden": "true" }, "–"), row.end,
        h("div", { class: "sub-actions" },
          iconButton("split", "Split at the cursor", () => this.split(id), { onmousedown: (e) => e.preventDefault() }), row.merge,
          iconButton("trash", "Delete", () => { this.state.remove(id); toast("Subtitle deleted. Use undo to bring it back."); }))),
      row.text, row.review);
    // Clicking anywhere on a subtitle moves the video to it.
    row.node.addEventListener("click", (e) => {
      if (e.target.closest("button, .time-input")) return;
      const seg = this.state.get(id), now = this.player.video.currentTime;
      if (seg && (now < seg.start || now >= seg.end)) this.player.goTo(seg.start);
    });
    return row;
  }

  grow(row) {
    if (CSS.supports("field-sizing", "content")) return;
    row.text.style.height = "auto";
    row.text.style.height = `${row.text.scrollHeight}px`;
  }

  render() {
    const list = this.state.segments, seen = new Set();
    let previous = null;
    list.forEach((seg, i) => {
      seen.add(seg.id);
      let row = this.rows.get(seg.id);
      if (!row) this.rows.set(seg.id, row = this.createRow(seg.id));
      const expected = previous ? previous.nextSibling : this.body.firstChild;
      if (expected !== row.node) this.body.insertBefore(row.node, expected);
      previous = row.node;
      if (row.index !== i) { row.index = i; row.number.textContent = i + 1; row.number.setAttribute("aria-label", `Go to subtitle ${i + 1}`); row.text.setAttribute("aria-label", `Text of subtitle ${i + 1}`); }
      row.merge.disabled = i === list.length - 1;
      if (row.seg !== seg) {
        row.seg = seg;
        if (row.text.value !== seg.text) { row.text.value = seg.text; this.grow(row); }
        if (document.activeElement !== row.start) row.start.value = formatTime(seg.start);
        if (document.activeElement !== row.end) row.end.value = formatTime(seg.end);
        row.node.classList.toggle("needs-review", seg.review.length > 0);
        row.review.replaceChildren(...(seg.review.length ? [icon("alert"), h("span", {}, seg.review.join(". ")),
          h("button", { type: "button", class: "link", onclick: () => this.state.markChecked(seg.id) }, "Looks right")] : []));
      }
    });
    for (const [id, row] of this.rows) if (!seen.has(id)) { row.node.remove(); this.rows.delete(id); }
    const reviews = list.filter((s) => s.review.length).length;
    this.count.textContent = `${list.length} subtitle${list.length === 1 ? "" : "s"}`;
    this.reviewButton.hidden = !reviews;
    this.reviewButton.textContent = `${reviews} to check`;
    this.empty.hidden = list.length > 0;
  }

  highlight(id, follow) {
    if (this.active === id) return;
    this.rows.get(this.active)?.node.classList.remove("active");
    this.active = id;
    const row = this.rows.get(id);
    if (!row) return;
    row.node.classList.add("active");
    if (follow && !this.body.contains(document.activeElement)) {
      const box = this.body.getBoundingClientRect(), item = row.node.getBoundingClientRect();
      if (item.top < box.top || item.bottom > box.bottom) this.body.scrollTop += item.top - box.top - box.height / 3;
    }
  }
}
