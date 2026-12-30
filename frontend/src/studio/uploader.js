// Sends a video in small pieces. Only one piece is in memory at a time, and a lost connection continues where it stopped.
import { api } from "./api.js";

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export class Upload {
  constructor(file) {
    this.file = file;
    this.sent = 0;
    this.state = "waiting";          // waiting, uploading, paused, done, failed, cancelled
    this.job = null;
    this.error = null;
    this.onchange = () => {};
    this.abort = new AbortController();
  }

  /** Register the file. Returns {duplicate} so the screen can ask what to do. */
  async register(force = false) {
    const reply = await api.startUpload({
      filename: this.file.name, size: this.file.size, type: this.file.type, force,
      fingerprint: `${this.file.name}|${this.file.size}|${this.file.lastModified}`,
    });
    this.job = reply.job;
    this.sent = reply.offset;
    return reply;
  }

  async run() {
    if (this.state === "uploading") return;
    this.set("uploading");
    const { chunk_bytes: size } = await api.config();
    let failures = 0;
    while (this.state === "uploading") {
      try {
        const reply = await api.sendChunk(this.job.id, this.sent, this.file.slice(this.sent, this.sent + size),
          (bytes) => { this.live = Math.min(bytes, this.file.size); this.onchange(this); }, this.abort.signal);
        failures = 0;
        this.sent = this.live = reply.offset;
        this.job = reply.job;
        if (this.sent >= this.file.size) return this.set("done");
      } catch (err) {
        if (err.code === "aborted" || this.state === "cancelled") return;
        if (err.code === "wrong_offset") { this.sent = err.details.offset; continue; }
        if (err.code !== "offline") { this.error = err; return this.set("failed"); }
        if (++failures > 5) { this.error = err; return this.set("paused"); }
        this.live = this.sent;
        await wait(500 * 2 ** failures);
      }
    }
  }

  get progress() { return Math.max(this.live || 0, this.sent) / this.file.size; }

  async cancel() {
    this.set("cancelled");
    this.abort.abort();
    if (this.job) await api.remove(this.job.id).catch(() => {});
  }

  set(state) { this.state = state; this.onchange(this); }
}
