// Export: settings, real rendering progress, a preview of the finished file, and the download.
import { api, isExporting, watchJob } from "../api.js";
import { formatSize, formatTime, h, icon, toast } from "../util.js";
import { loadMetrics } from "../layout.js";
import { Player } from "../player.js";
import { EXPORTING, Stages } from "../stages.js";
import { BASE, go } from "../main.js";

const QUALITY = { high: ["High", "Looks the same as your original"], balanced: ["Balanced", "Smaller file, still sharp"], small: ["Small", "For sending and slow connections"] };

export async function exportView(root, job, topbar) {
  const [data] = await Promise.all([api.subtitles(job.id), loadMetrics()]);
  let quality = job.export.quality || "high", player = null, stop = null, shown = null;
  topbar.append(h("span", { class: "topbar-title" }, job.filename), h("a", { class: "btn", href: `${BASE}/${job.id}` }, icon("back"), "Back to editing"));

  const screen = h("section", { class: "export-video", "aria-label": "Video" });
  const heading = h("h1", {}), text = h("p", { class: "muted" });
  const choices = h("div", { class: "quality", role: "radiogroup", "aria-label": "Export quality" }, Object.entries(QUALITY).map(([value, [name, info]]) =>
    h("label", {}, h("input", { type: "radio", name: "export-quality", value, checked: quality === value, onchange: () => { quality = value; show(job); } }), h("span", {}, h("strong", {}, name), h("small", {}, info)))));
  const stages = new Stages(EXPORTING);
  const error = h("div", { class: "notice error", role: "alert" });
  const start = h("button", { type: "button", class: "btn primary large", onclick: async () => {
    start.disabled = true;
    try { show(await api.export(job.id, quality)); follow(); } catch (err) { toast(err.message, "error"); }
    start.disabled = false;
  } });
  const cancel = h("button", { type: "button", class: "btn large", onclick: async () => { cancel.disabled = true; try { await api.cancel(job.id); } catch { /* it just finished */ } } }, "Cancel export");
  const download = h("a", { class: "btn primary large", href: api.download(job.id) }, icon("download"), "Download MP4");
  const facts = h("p", { class: "muted" });
  root.append(h("div", { class: "export-page" }, screen, h("section", { class: "card export-side" }, heading, text, error, choices, stages.node, facts, h("div", { class: "actions" }, download, start, cancel))));

  function setVideo(kind) {
    if (shown === kind) return;
    shown = kind;
    player?.destroy();
    const final = kind.startsWith("result");
    player = new Player({
      src: final ? api.media(job.id, "result", kind.slice(7)) : api.media(job.id, "preview"),
      width: job.media.width, height: job.media.height, duration: final ? job.export.duration : job.media.duration,
      getState: final ? null : () => data,                   // the finished file already contains its subtitles
    });
    screen.replaceChildren(player.node);
  }

  function show(next) {
    job = next;
    const e = job.export, busy = isExporting(job), done = e.state === "done";
    const same = done && !e.stale && e.quality === quality;
    setVideo(done && !e.stale ? `result:${Math.round(e.size)}-${job.export.quality}` : "preview");
    heading.textContent = busy ? "Exporting your video" : done && !e.stale ? "Your video is ready" : "Export your video";
    text.textContent = busy ? "You can close this page. The export continues as long as the app is running."
      : done && e.stale ? "You changed the subtitles after the last export. Export again to include the changes."
      : done ? "This is the finished file, with the subtitles in the picture." : "The subtitles become part of the picture, so they show up everywhere.";
    choices.hidden = busy;
    stages.node.hidden = !(busy || (done && !e.stale));
    stages.show(done ? "all" : "render", e.progress, e.message, e.state === "queued" ? "waiting" : "running");
    error.hidden = e.state !== "failed";
    if (e.error) error.replaceChildren(icon("alert"), h("span", {}, e.error.message));
    download.hidden = !(done && !e.stale);
    start.hidden = busy || same;
    start.className = download.hidden ? "btn primary large" : "btn large";
    start.textContent = done ? "Export again" : e.state === "failed" ? "Try again" : "Export MP4";
    cancel.hidden = !busy;
    cancel.disabled = e.message === "Cancelling";
    facts.hidden = download.hidden;
    if (!facts.hidden) facts.textContent = `${e.width} × ${e.height}, ${formatTime(e.duration, { ms: false })}, ${formatSize(e.size)}. ${{ original: "The original sound was kept as it was.", aac: "The sound was converted to AAC.", none: "" }[e.audio]}`;
  }
  function follow() { stop?.(); stop = watchJob(job.id, show, () => go("")); }

  show(job);
  if (isExporting(job)) follow();
  return () => { stop?.(); player?.destroy(); };
}
