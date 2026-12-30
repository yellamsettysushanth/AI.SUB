// While the subtitles are being generated, and when that failed or was cancelled.
import { api, isWorking, watchJob } from "../api.js";
import { h, icon, toast } from "../util.js";
import { EXPORTING, PROCESSING, Stages } from "../stages.js";
import { go, refreshProject } from "../main.js";

export function processingView(root, job) {
  const stages = new Stages([...PROCESSING, ...EXPORTING]);
  const title = h("h1", { class: "file-title" }), text = h("p", { class: "muted" });
  const error = h("div", { class: "notice error", role: "alert", hidden: true });
  const cancel = h("button", { type: "button", class: "btn", onclick: async () => {
    cancel.disabled = true;
    try { await api.cancel(job.id); } catch (err) { toast(err.message, "error"); cancel.disabled = false; }
  } }, "Cancel");
  const again = h("button", { type: "button", class: "btn primary", onclick: async () => {
    again.disabled = true;
    try { await api.transcribe(job.id, job.options); refreshProject(); } catch (err) { toast(err.message, "error"); again.disabled = false; }
  } }, "Try again");
  const change = h("button", { type: "button", class: "btn", onclick: () => go(`#/p/${job.id}/options`) }, "Change options");
  root.append(h("div", { class: "page narrow" }, title, text, error, h("div", { class: "card" }, stages.node), h("div", { class: "actions" }, cancel, again, change)));

  const show = (next) => {
    job = next;
    if (job.state === "ready") return refreshProject();
    const working = isWorking(job);
    title.textContent = job.filename;
    text.textContent = working ? "You can close this page. The work continues as long as the app is running." : job.state === "cancelled" ? "Cancelled. Your video is still here." : "The subtitles could not be made.";
    stages.show(job.stage, job.progress, job.state === "failed" ? "" : job.message, working ? (job.state === "queued" ? "waiting" : "running") : "stopped");
    error.hidden = job.state !== "failed";
    if (job.error) error.replaceChildren(icon("alert"), h("span", {}, job.error.message));
    cancel.hidden = !working;
    cancel.disabled = job.message === "Cancelling";
    again.hidden = change.hidden = working;
  };
  show(job);
  return isWorking(job) ? watchJob(job.id, show, () => go("#/")) : undefined;
}
