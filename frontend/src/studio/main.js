// The subtitle editor. React shows it with openStudio(); the addresses are /app/subtitles/<id>/<options or export>.
import { api, isWorking } from "./api.js";
import { h } from "./util.js";
import { dashboard } from "./views/dashboard.js";
import { uploadView } from "./views/upload.js";
import { processingView } from "./views/processing.js";
import { studioView } from "./views/studio.js";
import { exportView } from "./views/export.js";

export const BASE = "/app/subtitles";
export const app = { uploads: new Map() };          // uploads keep running while you look at other screens
let navigate = () => {}, current = null;

/** Open another screen of the editor: go("") is the project list, go("<id>/export") the export. */
export function go(path) {
  if (current && path === current.path) current.render();
  else navigate(path ? `${BASE}/${path}` : BASE);
}
export function refreshProject() { go(current.path.split("/")[0]); }

/** Show the right screen in `view`. Returns a function that cleans up. */
export function openStudio(view, slot, path, onNavigate) {
  navigate = onNavigate;
  let cleanup = null, run = 0;
  const self = { path, render: () => render() };
  current = self;

  async function render() {
    const mine = ++run;
    cleanup?.();
    cleanup = null;
    const [id, page] = path.split("/");
    const root = h("div", { class: "screen" }), topbar = h("div", { class: "topbar-items" });
    let done = null;
    try {
      if (!id) {
        document.title = `Subtitles · ${document.body.dataset.brand}`;
        done = await dashboard(root);
      } else {
        const upload = app.uploads.get(id);
        const job = await api.job(id).catch((err) => {
          if (upload && err.code === "not_found") return upload.job;      // refused by the server: the upload screen explains why
          throw err;
        });
        document.title = `${job.filename} · ${document.body.dataset.brand}`;
        if (job.state === "uploading" || job.state === "uploaded" || (page === "options" && !isWorking(job))) done = await uploadView(root, job);
        else if (job.state !== "ready") done = processingView(root, job);
        else if (page === "export") done = await exportView(root, job, topbar);
        else { if (upload?.state === "done") app.uploads.delete(id); done = await studioView(root, job, topbar); }
      }
    } catch (err) {
      console.error(err);
      root.replaceChildren(h("div", { class: "page narrow" }, h("h1", {}, err.code === "not_found" ? "Project not found" : "This page could not be opened"),
        h("p", { class: "muted" }, err.code ? err.message : "Reload the page. If it happens again, restart the app."),
        h("div", { class: "actions" }, h("button", { type: "button", class: "btn primary", onclick: () => render() }, "Try again"), h("a", { class: "btn", href: BASE }, "All projects"))));
    }
    if (mine !== run) return done?.();                 // another screen was opened in the meantime
    cleanup = done || null;
    view.replaceChildren(root);
    slot.replaceChildren(topbar);
  }

  render();
  return () => { run++; cleanup?.(); if (current === self) current = null; };
}

const uploading = () => [...app.uploads.values()].some((u) => u.state === "uploading");
window.addEventListener("beforeunload", (e) => { if (uploading()) e.preventDefault(); });
