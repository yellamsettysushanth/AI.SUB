// First screen: choose a video, short instructions, recent projects.
import { api, isExporting, isWorking } from "../api.js";
import { ask, formatSize, formatTime, h, icon, iconButton, toast } from "../util.js";
import { Upload } from "../uploader.js";
import { app, go } from "../main.js";

export async function dashboard(root) {
  const config = await api.config();
  const input = h("input", { type: "file", id: "file", accept: config.extensions.join(",") + ",video/*", class: "visually-hidden" });
  input.addEventListener("change", () => { if (input.files[0]) choose(input.files[0], config); input.value = ""; });

  const caption = h("span", { class: "drop-caption" }, "Drop your video here");
  const drop = h("label", { class: "drop", for: "file" }, input,
    h("span", { class: "drop-corner tl" }), h("span", { class: "drop-corner tr" }), h("span", { class: "drop-corner bl" }), h("span", { class: "drop-corner br" }),
    h("span", { class: "btn primary large", "aria-hidden": "true" }, "Choose a video"),
    h("span", { class: "drop-note" }, `MP4, MOV, MKV, AVI or WEBM, up to ${config.max_upload_mb >= 1024 ? `${+(config.max_upload_mb / 1024).toFixed(1)} GB` : `${config.max_upload_mb} MB`}`),
    caption);

  let depth = 0;
  const over = (on) => { drop.classList.toggle("over", on); caption.textContent = on ? "Let go to add it" : "Drop your video here"; };
  root.addEventListener("dragenter", (e) => { e.preventDefault(); depth++; over(true); });
  root.addEventListener("dragover", (e) => e.preventDefault());
  root.addEventListener("dragleave", () => { if (--depth <= 0) { depth = 0; over(false); } });
  root.addEventListener("drop", (e) => {
    e.preventDefault(); depth = 0; over(false);
    if (e.dataTransfer.files.length > 1) toast("Add one video at a time. The first one was used.");
    if (e.dataTransfer.files[0]) choose(e.dataTransfer.files[0], config);
  });

  const projects = h("section", { class: "projects", "aria-label": "Recent projects" });
  root.append(h("div", { class: "page dashboard" },
    config.missing.length ? h("div", { class: "notice error" }, icon("alert"), h("div", {}, h("strong", {}, "FFmpeg is missing or incomplete"),
      h("p", {}, "The app needs FFmpeg to read and export videos. Follow the FFmpeg steps in README.md, then restart the app."))) : null,
    h("div", { class: "hero" },
      h("div", { class: "hero-text" },
        h("h1", {}, "Subtitle your English videos"),
        h("ol", { class: "how" },
          h("li", {}, h("strong", {}, "Add a video"), h("span", {}, "It is processed on this computer.")),
          h("li", {}, h("strong", {}, "Check the subtitles"), h("span", {}, "Fix words and timing, and pick a look.")),
          h("li", {}, h("strong", {}, "Download the MP4"), h("span", {}, "The subtitles are part of the picture.")))),
      drop),
    projects));

  await renderProjects(projects, config);
}

async function choose(file, config) {
  const extension = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
  if (!config.extensions.includes(extension)) return toast("Choose an MP4, MOV, MKV, AVI or WEBM video.", "error");
  if (!file.size) return toast("This file is empty.", "error");
  if (file.size > config.max_upload_mb * 1024 * 1024) return toast(`This video is larger than the limit of ${config.max_upload_mb} MB.`, "error");
  const upload = new Upload(file);
  try {
    const { duplicate, job } = await upload.register();
    if (duplicate) {
      const answer = await ask("You already added this video", "Open the project you have, or start again with a new copy?", [
        { label: "Start again", value: "new" }, { label: "Open project", value: "open", kind: "primary" }]);
      if (answer === "open") return go(`#/p/${job.id}`);
      if (answer !== "new") return;
      await upload.register(true);
    }
  } catch (err) { return toast(err.message, "error"); }
  app.uploads.set(upload.job.id, upload);
  upload.run();
  go(`#/p/${upload.job.id}`);
}

function status(job) {
  if (job.state === "uploading") return ["Upload not finished. Choose the same file again to continue.", ""];
  if (job.state === "uploaded") return ["Ready to generate subtitles", ""];
  if (isWorking(job)) return ["Generating subtitles", "busy"];
  if (job.state === "failed") return ["Stopped with a problem", "bad"];
  if (job.state === "cancelled") return ["Cancelled", ""];
  if (isExporting(job)) return ["Exporting", "busy"];
  if (job.export.state === "done") return job.export.stale ? ["Changed since the last export", ""] : ["Exported", "good"];
  return [`${job.result.segments} subtitles`, ""];
}

async function renderProjects(section, config) {
  const jobs = await api.jobs();
  if (!jobs.length) return section.replaceChildren();
  const keep = config.retention_hours >= 48 ? `${Math.round(config.retention_hours / 24)} days` : `${config.retention_hours} hours`;
  section.replaceChildren(
    h("div", { class: "section-head" }, h("h2", {}, "Recent projects"), h("p", { class: "muted" }, `Deleted automatically after ${keep} without changes`)),
    h("ul", { class: "project-list" }, jobs.map((job) => {
      const [text, kind] = status(job);
      const image = job.result ? h("img", { src: api.media(job.id, "thumb"), alt: "", loading: "lazy" }) : icon("film");
      image.addEventListener("error", () => image.replaceWith(icon("film")), { once: true });
      return h("li", { class: "project" },
        h("a", { href: job.state === "uploading" ? "#/" : `#/p/${job.id}`, onclick: (e) => { if (job.state === "uploading" && !app.uploads.has(job.id)) { e.preventDefault(); document.getElementById("file").click(); } else if (job.state === "uploading") { e.preventDefault(); go(`#/p/${job.id}`); } } },
          h("span", { class: "thumb" }, image),
          h("span", { class: "project-text" }, h("strong", {}, job.filename),
            h("span", { class: "muted" }, job.media ? `${formatTime(job.media.duration, { ms: false })}, ${formatSize(job.size)}` : formatSize(job.size)),
            h("span", { class: `status ${kind}` }, text))),
        iconButton("trash", `Delete ${job.filename}`, async () => {
          const sure = await ask("Delete this project?", `“${job.filename}”, its subtitles and its exported video will be removed. Your original file stays where it is.`,
            [{ label: "Keep", value: false }, { label: "Delete", value: true, kind: "danger" }]);
          if (!sure) return;
          const upload = app.uploads.get(job.id);
          try { await (upload ? upload.cancel() : api.remove(job.id)); app.uploads.delete(job.id); await renderProjects(section, config); }
          catch (err) { toast(err.message, "error"); }
        }));
    })));
}
