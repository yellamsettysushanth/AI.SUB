// Chooses which screen to show. Addresses look like #/ , #/p/<id> , #/p/<id>/options and #/p/<id>/export
import { api, isWorking } from "./api.js";
import { h } from "./util.js";
import { dashboard } from "./views/dashboard.js";
import { uploadView } from "./views/upload.js";
import { processingView } from "./views/processing.js";
import { studioView } from "./views/studio.js";
import { exportView } from "./views/export.js";

export const app = { uploads: new Map() };          // uploads keep running while you look at other screens
const view = document.getElementById("view"), slot = document.getElementById("topbar-slot");
let cleanup = null, run = 0;

export function go(hash) { if (location.hash === hash) render(); else location.hash = hash; }
export function refreshProject() { const id = location.hash.split("/")[2]; go(`#/p/${id}`); }

async function render() {
  const mine = ++run;
  cleanup?.();
  cleanup = null;
  const [, section, id, page] = location.hash.split("/");
  const root = h("div", { class: "screen" }), topbar = h("div", { class: "topbar-items" });
  let done = null;
  try {
    if (section !== "p" || !id) {
      document.title = document.body.dataset.brand;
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
      h("div", { class: "actions" }, h("button", { type: "button", class: "btn primary", onclick: () => render() }, "Try again"), h("a", { class: "btn", href: "#/" }, "All projects"))));
  }
  if (mine !== run) return done?.();                 // another screen was opened in the meantime
  cleanup = done || null;
  view.replaceChildren(root);
  slot.replaceChildren(topbar);
  window.scrollTo(0, 0);
}

window.addEventListener("hashchange", render);
window.addEventListener("dragover", (e) => e.preventDefault());        // a missed drop must not open the file
window.addEventListener("drop", (e) => e.preventDefault());
window.addEventListener("beforeunload", (e) => { if ([...app.uploads.values()].some((u) => u.state === "uploading")) e.preventDefault(); });
render();
