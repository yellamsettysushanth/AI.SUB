// The timeline: waveform, subtitle blocks that can be dragged, and the playhead.
import { clamp, formatTime, h, iconButton } from "./util.js";

const RULER = 20, EDGE = 8;

export class Timeline {
  constructor(state, player, waveform) {
    Object.assign(this, { state, player, waveform, zoom: 60, selected: null });
    this.canvas = h("canvas", { "aria-hidden": "true" });
    this.spacer = h("div", { class: "timeline-spacer" }, this.canvas);
    this.scroller = h("div", { class: "timeline-scroll", tabindex: "-1" }, this.spacer);
    this.node = h("section", { class: "timeline", "aria-label": "Timeline" }, this.scroller,
      h("div", { class: "timeline-zoom" }, iconButton("minus", "Zoom out", () => this.setZoom(this.zoom / 1.5)), iconButton("plus", "Zoom in", () => this.setZoom(this.zoom * 1.5))));
    this.scroller.addEventListener("scroll", () => this.draw());
    this.scroller.addEventListener("wheel", (e) => {
      e.preventDefault();
      if (e.ctrlKey || e.metaKey) this.setZoom(this.zoom * Math.exp(-e.deltaY / 300), e.offsetX);
      else this.scroller.scrollLeft += Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
    }, { passive: false });
    this.canvas.addEventListener("pointerdown", (e) => this.down(e));
    this.canvas.addEventListener("pointermove", (e) => this.move(e));
    for (const event of ["pointerup", "pointercancel"]) this.canvas.addEventListener(event, () => { this.drag = null; this.draw(); });
    this.resizer = new ResizeObserver(() => this.resize());
    this.resizer.observe(this.scroller);
  }

  resize() {
    this.width = this.scroller.clientWidth;
    this.height = this.scroller.clientHeight;
    const density = window.devicePixelRatio || 1;
    this.canvas.width = this.width * density;
    this.canvas.height = this.height * density;
    this.canvas.style.width = `${this.width}px`;
    this.canvas.style.height = `${this.height}px`;
    this.setZoom(this.zoom);
  }

  setZoom(value, anchor = null) {
    const smallest = Math.min(60, this.width / this.state.duration);
    const x = anchor ?? clamp(this.x(this.player.video.currentTime), 0, this.width);
    const time = this.time(x);
    this.zoom = clamp(value, smallest, 400);
    this.spacer.style.width = `${Math.max(this.width, this.state.duration * this.zoom)}px`;
    this.scroller.scrollLeft = time * this.zoom - x;
    this.draw();
  }

  x(time) { return time * this.zoom - this.scroller.scrollLeft; }
  time(x) { return clamp((x + this.scroller.scrollLeft) / this.zoom, 0, this.state.duration); }

  /** Which subtitle is at this point, and is it the start, the end or the middle? */
  hit(x, y) {
    if (y < RULER) return null;
    let best = null;
    for (const seg of this.state.segments) {
      const a = this.x(seg.start), b = this.x(seg.end);
      if (b < -EDGE) continue;
      if (a > this.width + EDGE) break;
      const edge = Math.min(EDGE, (b - a) / 3);
      if (x >= a - 3 && x < a + edge) best = { seg, part: "start" };
      else if (x > b - edge && x <= b + 3 && !(best && best.part === "start")) best = { seg, part: "end" };
      else if (x >= a && x <= b) return { seg, part: "body" };
    }
    return best;
  }

  down(e) {
    this.canvas.setPointerCapture(e.pointerId);
    const hit = this.hit(e.offsetX, e.offsetY);
    this.selected = hit?.seg.id ?? null;
    if (!hit) { this.drag = { part: "seek" }; this.player.goTo(this.time(e.offsetX)); return; }
    this.drag = { id: hit.seg.id, part: hit.part, x: e.offsetX, start: hit.seg.start, end: hit.seg.end, key: `drag:${hit.seg.id}:${Date.now()}` };
    if (this.player.video.currentTime < hit.seg.start || this.player.video.currentTime >= hit.seg.end) this.player.goTo(hit.seg.start);
    this.onselect?.(hit.seg.id);
    this.draw();
  }

  move(e) {
    const d = this.drag;
    if (!d) {
      const part = this.hit(e.offsetX, e.offsetY)?.part;
      this.canvas.style.cursor = part === "body" ? "grab" : part ? "ew-resize" : "default";
      return;
    }
    if (d.part === "seek") return this.player.goTo(this.time(e.offsetX));
    if (!d.moved && Math.abs(e.offsetX - d.x) < 3) return;
    d.moved = true;
    const delta = (e.offsetX - d.x) / this.zoom, { low, high } = this.state.room(d.id);
    this.state.lastTime = Date.now();                    // one drag is one undo step, however long it takes
    if (d.part === "body") {
      const shift = clamp(delta, low - d.start, high - d.end);
      this.state.setTimes(d.id, d.start + shift, d.end + shift, d.key);
    } else if (d.part === "start") this.state.setTimes(d.id, clamp(d.start + delta, low, d.end - 0.1), d.end, d.key);
    else this.state.setTimes(d.id, d.start, clamp(d.end + delta, d.start + 0.1, high), d.key);
  }

  /** Keep the playhead visible when it moves. Scrolling by hand is left alone while the video is paused. */
  follow(time) {
    const x = this.x(time), moved = time !== this.followed;
    this.followed = time;
    if (moved && !this.drag && (x < 0 || x > this.width - 40)) this.scroller.scrollLeft = time * this.zoom - (this.player.video.paused ? this.width / 3 : 60);
    this.draw();
  }

  draw() {
    if (!this.width) return;
    const ctx = this.canvas.getContext("2d"), density = window.devicePixelRatio || 1, H = this.height;
    ctx.setTransform(density, 0, 0, density, 0, 0);
    ctx.clearRect(0, 0, this.width, H);
    const from = this.time(0), to = this.time(this.width);

    ctx.font = "11px 'Hanken Grotesk', sans-serif";
    ctx.textBaseline = "middle";
    const step = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800].find((s) => s * this.zoom >= 70) || 3600;
    for (let t = Math.floor(from / step) * step; t <= to; t += step) {
      const x = Math.round(this.x(t)) + 0.5;
      ctx.fillStyle = "#3a3e48";
      ctx.fillRect(x, 0, 1, RULER - 4);
      ctx.fillStyle = "#A1A1AA";
      ctx.fillText(step < 1 && t % 1 ? formatTime(t, { ms: false }) + ".5" : formatTime(t, { ms: false }), x + 5, 8);
    }

    const { rate, peaks } = this.waveform, top = RULER, middle = top + (H - top) / 2, tall = (H - top) / 2 - 2;
    ctx.fillStyle = "#4a4e5a";
    for (let x = 0; x < this.width; x += 2) {
      const a = Math.floor(this.time(x) * rate), b = Math.max(a + 1, Math.floor(this.time(x + 2) * rate));
      if (x > 0 && this.time(x) >= this.state.duration) break;
      let peak = 0;
      for (let i = a; i < b && i < peaks.length; i++) peak = Math.max(peak, peaks[i]);
      const size = Math.max(0.5, (peak / 100) * tall);
      ctx.fillRect(x, middle - size, 1.4, size * 2);
    }

    const now = this.player.video.currentTime, blockTop = top + 8, blockHeight = H - top - 16;
    ctx.font = "13px 'Hanken Grotesk', sans-serif";
    for (const seg of this.state.segments) {
      if (seg.end < from) continue;
      if (seg.start > to) break;
      const x = this.x(seg.start), w = Math.max(2, this.x(seg.end) - x), active = now >= seg.start && now < seg.end;
      ctx.beginPath();
      ctx.roundRect(x + 0.5, blockTop, w - 1, blockHeight, Math.min(6, w / 2));
      ctx.fillStyle = active ? "rgba(124,92,252,.62)" : "rgba(124,92,252,.30)";
      ctx.fill();
      ctx.strokeStyle = this.selected === seg.id ? "#fff" : seg.review.length ? "#F2B84B" : "rgba(160,138,255,.75)";
      ctx.lineWidth = this.selected === seg.id ? 1.5 : 1;
      ctx.stroke();
      if (w > 30) {
        ctx.save();
        ctx.clip();
        ctx.fillStyle = "#fff";
        ctx.fillText(seg.text.replace(/\s+/g, " "), Math.max(x, 0) + 9, blockTop + blockHeight / 2 + 1);
        ctx.restore();
      }
    }
    const px = this.x(now);
    ctx.fillStyle = "#fff";
    ctx.fillRect(px - 0.75, 0, 1.5, H);
    ctx.beginPath();
    ctx.moveTo(px - 5, 0); ctx.lineTo(px + 5, 0); ctx.lineTo(px, 7);
    ctx.fill();
  }

  destroy() { this.resizer.disconnect(); }
}
