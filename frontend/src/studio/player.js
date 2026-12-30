// The video player: controls, and the live subtitle on top of the picture.
import { clamp, formatTime, h, iconButton, setIcon } from "./util.js";
import { drawSubtitle, loadFont } from "./overlay.js";

export class Player {
  /** getState() returns the current {segments, style}; without it the player shows a plain video. */
  constructor({ src, width, height, duration, getState = null, onTime = () => {} }) {
    Object.assign(this, { width, height, duration, getState, onTime });
    this.video = h("video", { src, playsinline: true, preload: "auto", tabindex: "-1" });
    this.canvas = h("canvas", { class: "overlay", "aria-hidden": "true" });
    this.frame = h("div", { class: "frame" }, this.video, this.canvas);
    this.stage = h("div", { class: "stage", onclick: () => this.toggle() }, this.frame);
    this.message = h("p", { class: "player-message", hidden: true });

    this.playButton = iconButton("play", "Play", () => this.toggle());
    this.time = h("span", { class: "time" });
    this.seek = h("input", { type: "range", class: "seek", min: "0", max: String(duration), step: "0.01", value: "0", "aria-label": "Position in the video" });
    this.seek.addEventListener("input", () => this.goTo(Number(this.seek.value)));
    this.muteButton = iconButton("volume", "Mute", () => { this.video.muted = !this.video.muted; });
    this.volume = h("input", { type: "range", class: "volume", min: "0", max: "1", step: "0.05", value: "1", "aria-label": "Volume" });
    this.volume.addEventListener("input", () => { this.video.volume = Number(this.volume.value); this.video.muted = this.video.volume === 0; });
    this.speed = h("select", { class: "select small", "aria-label": "Playback speed", title: "Playback speed" },
      [0.5, 0.75, 1, 1.25, 1.5, 2].map((v) => h("option", { value: String(v), selected: v === 1 }, `${v}×`)));
    this.speed.addEventListener("change", () => { this.video.playbackRate = Number(this.speed.value); });
    this.fullButton = iconButton("fullscreen", "Full screen", () => this.toggleFullscreen());

    this.node = h("div", { class: "player" }, this.stage, this.message,
      h("div", { class: "controls" }, this.playButton, this.time, this.seek,
        h("div", { class: "volume-group" }, this.muteButton, this.volume), this.speed, this.fullButton));

    const v = this.video;
    v.addEventListener("play", () => { setIcon(this.playButton, "pause"); this.playButton.setAttribute("aria-label", "Pause"); this.playButton.title = "Pause"; this.loop(); });
    v.addEventListener("pause", () => { setIcon(this.playButton, "play"); this.playButton.setAttribute("aria-label", "Play"); this.playButton.title = "Play"; this.refresh(); });
    v.addEventListener("seeked", () => this.refresh());
    v.addEventListener("timeupdate", () => this.refresh());
    v.addEventListener("loadedmetadata", () => this.refresh());
    v.addEventListener("volumechange", () => {
      const silent = v.muted || v.volume === 0;
      setIcon(this.muteButton, silent ? "mute" : "volume");
      this.muteButton.setAttribute("aria-label", silent ? "Unmute" : "Mute");
      this.volume.value = String(silent ? 0 : v.volume);
    });
    v.addEventListener("error", () => this.say("This browser can't play the video."));
    this.resizer = new ResizeObserver(() => this.fit());
    this.resizer.observe(this.stage);
    this.refresh();
  }

  say(text) { this.message.textContent = text; this.message.hidden = false; }


  toggle() {
    if (this.video.paused) this.video.play().catch(() => {});
    else this.video.pause();
  }

  goTo(seconds) {
    this.video.currentTime = clamp(seconds, 0, this.duration);
    this.refresh();
  }

  toggleFullscreen() {
    if (document.fullscreenElement) document.exitFullscreen();
    else if (this.node.requestFullscreen) this.node.requestFullscreen().catch(() => this.node.classList.toggle("fill"));
    else this.node.classList.toggle("fill");            // iPhones can't make a page element full screen
  }

  /** Make the picture as large as possible without changing its shape. */
  fit() {
    const box = this.stage.getBoundingClientRect();
    if (!box.width || !box.height) return;
    const scale = Math.min(box.width / this.width, box.height / this.height);
    const w = Math.floor(this.width * scale), hgt = Math.floor(this.height * scale);
    this.frame.style.width = `${w}px`;
    this.frame.style.height = `${hgt}px`;
    const density = window.devicePixelRatio || 1;
    this.canvas.width = Math.max(1, Math.round(w * density));
    this.canvas.height = Math.max(1, Math.round(hgt * density));
    this.drawn = null;
    this.refresh();
  }

  loop() {
    if (this.video.paused || this.gone) return;
    this.refresh();
    requestAnimationFrame(() => this.loop());
  }

  refresh() {
    const now = this.video.currentTime;
    this.time.textContent = `${formatTime(now, { ms: false })} / ${formatTime(this.duration, { ms: false })}`;
    this.seek.value = String(now);
    this.seek.style.setProperty("--fill", `${(now / this.duration) * 100}%`);
    if (this.getState) {
      const { segments, style } = this.getState();
      const active = findActive(segments, now);
      if (this.drawn?.text !== active?.text || this.drawn?.style !== style || !this.drawn) {
        this.drawn = { text: active?.text, style };
        drawSubtitle(this.canvas, active?.text || "", style, this.width, this.height);
        const font = `${style.font}${style.bold}${style.italic}`;
        if (this.font !== font) {
          this.font = font;
          loadFont(style).then(() => { this.drawn = null; this.refresh(); });
        }
      }
    }
    this.onTime(now);
  }

  destroy() {
    this.gone = true;
    this.resizer.disconnect();
    this.video.pause();
    this.video.removeAttribute("src");
    this.video.load();
  }
}

/** Binary search, so thousands of subtitles stay fast. */
export function findActive(segments, time) {
  let low = 0, high = segments.length - 1;
  while (low <= high) {
    const middle = (low + high) >> 1;
    if (segments[middle].end <= time) low = middle + 1;
    else if (segments[middle].start > time) high = middle - 1;
    else return segments[middle];
  }
  return null;
}
