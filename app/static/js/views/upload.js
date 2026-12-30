// After choosing a video: preview, details, upload progress and the options for the speech model.
import { api } from "../api.js";
import { formatSize, formatTime, h, percent, progressBar, toast } from "../util.js";
import { app, go, refreshProject } from "../main.js";

const QUALITY = {
  fast: ["Fast", "For a quick draft"],
  balanced: ["Balanced", "Right for most videos"],
  best: ["Best", "Most accurate, takes longest"],
};

export async function uploadView(root, job) {
  const config = await api.config();
  const upload = app.uploads.get(job.id);
  if (job.state === "uploading" && !upload) return go("#/");        // the page was reloaded during the upload
  const options = { quality: job.options.quality || "balanced", normalize: job.options.normalize ?? true, denoise: job.options.denoise ?? false, hotwords: job.options.hotwords || "" };
  let startWhenDone = false, url = null;

  // ---------- preview ----------
  const preview = h("div", { class: "local-preview" });
  if (upload) {
    url = URL.createObjectURL(upload.file);                       // plays from disk, nothing is loaded into memory
    const video = h("video", { src: url, controls: true, playsinline: true, preload: "metadata" });
    const cannotPlay = () => preview.replaceChildren(h("p", {}, "This browser can't show this format directly. The editor will use a converted version."));
    video.addEventListener("error", cannotPlay, { once: true });
    video.addEventListener("loadedmetadata", () => { if (!video.videoWidth) cannotPlay(); }, { once: true });      // sound only
    preview.append(video);
  } else preview.append(h("p", {}, "The preview appears again in the editor."));

  // ---------- upload progress ----------
  const bar = progressBar("Upload");
  const uploadText = h("span", {}), uploadPercent = h("span", { class: "number" });
  const resume = h("button", { type: "button", class: "btn small", hidden: true, onclick: () => upload.run() }, "Try again");
  const details = h("dl", { class: "details" });
  const showDetails = (j) => details.replaceChildren(...[
    ["Size", formatSize(j.size)],
    ...(j.media ? [["Length", formatTime(j.media.duration, { ms: false })], ["Picture", `${j.media.width} × ${j.media.height}`]] : []),
  ].flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));

  // ---------- options ----------
  const quality = h("div", { class: "quality", role: "radiogroup", "aria-label": "Quality" }, Object.entries(QUALITY).map(([value, [name, text]]) =>
    h("label", {}, h("input", { type: "radio", name: "quality", value, checked: options.quality === value, onchange: () => { options.quality = value; note(); } }),
      h("span", {}, h("strong", {}, name), h("small", {}, text)))));
  const modelNote = h("p", { class: "muted model-note" });
  const note = () => {
    const { model, downloaded } = config.models[options.quality];
    modelNote.textContent = `Uses the ${model} model on ${config.gpu ? config.gpu : "the processor"}.${downloaded ? "" : " It is downloaded the first time, so this run takes longer."}`;
  };
  note();
  const names = h("input", { type: "text", id: "names", class: "input", maxlength: "300", value: options.hotwords, placeholder: "Priya, Kubernetes, Lakmé", oninput: () => { options.hotwords = names.value; } });
  const check = (key, title, text) => h("label", { class: "check" }, h("input", { type: "checkbox", checked: options[key], onchange: (e) => { options[key] = e.target.checked; } }),
    h("span", {}, h("strong", {}, title), h("small", {}, text)));

  const start = h("button", { type: "button", class: "btn primary large", onclick: () => begin() }, "Generate subtitles");
  const cancel = h("button", { type: "button", class: "btn large", onclick: async () => {
    if (upload && upload.state !== "done") await upload.cancel(); else await api.remove(job.id).catch(() => {});
    app.uploads.delete(job.id);
    toast("Video removed");
    go("#/");
  } }, upload && upload.state !== "done" ? "Cancel upload" : "Remove video");

  async function begin() {
    if (upload && upload.state !== "done") {
      startWhenDone = !startWhenDone;
      start.textContent = startWhenDone ? "Starts when the upload is done" : "Generate subtitles";
      return;
    }
    start.disabled = true;
    try { await api.transcribe(job.id, options); refreshProject(); }
    catch (err) { start.disabled = false; toast(err.message, "error"); }
  }

  function show() {
    const state = upload?.state ?? "done", value = upload ? upload.progress : 1;
    bar.set(value);
    uploadPercent.textContent = percent(value);
    uploadText.textContent = { waiting: "Uploading video", uploading: "Uploading video", paused: "Connection lost", done: "Upload complete", failed: "Upload stopped" }[state] || "";
    resume.hidden = state !== "paused";
    if (state === "done") {
      if (upload) showDetails(job = upload.job);
      cancel.textContent = "Remove video";
      if (startWhenDone) { startWhenDone = false; begin(); }
    }
    if (state === "failed") {
      app.uploads.delete(job.id);
      errorBox.textContent = upload.error.message;
      errorBox.hidden = false;
      start.disabled = true;
      cancel.textContent = "Choose another video";
    }
  }
  const errorBox = h("p", { class: "notice error", role: "alert", hidden: true });

  root.append(h("div", { class: "page workspace" },
    h("h1", { class: "file-title" }, job.filename),
    h("div", { class: "workspace-grid" },
      h("div", {}, preview, h("div", { class: "upload-status" }, h("div", { class: "progress-line" }, uploadText, uploadPercent, resume), bar.node), errorBox, details),
      h("div", { class: "card options" }, h("h2", {}, "How should it listen?"), quality, modelNote,
        h("div", { class: "input-group" }, h("label", { for: "names" }, "Names and unusual words"), names, h("small", {}, "Optional. Helps with correct spelling.")),
        check("normalize", "Even out the volume", "Makes quiet speakers easier to hear"),
        check("denoise", "Reduce background noise", "Only for clearly noisy recordings"),
        h("div", { class: "actions" }, start, cancel)))));
  showDetails(job);
  if (upload) upload.onchange = show;
  show();
  return () => { if (upload) upload.onchange = () => {}; if (url) URL.revokeObjectURL(url); };
}
