// The list of steps with their real progress. Used while processing and while exporting.
import { h, icon, percent, progressBar } from "./util.js";

export const PROCESSING = [["upload", "Uploading video"], ["extract", "Extracting audio"], ["analyze", "Analyzing speech"], ["transcribe", "Generating subtitles"], ["preview", "Preparing video preview"]];
export const EXPORTING = [["render", "Rendering final video"], ["download", "Download ready"]];

export class Stages {
  constructor(names) {
    this.rows = names.map(([id, title]) => {
      const bar = progressBar(title), number = h("span", { class: "number" }), message = h("span", { class: "stage-message" });
      return { id, bar, number, message, node: h("li", { class: "stage-row" }, h("span", { class: "stage-mark" }, icon("check")), h("div", { class: "stage-body" }, h("div", { class: "progress-line" }, h("span", {}, title), number), bar.node, message)) };
    });
    this.node = h("ol", { class: "stages" }, this.rows.map((r) => r.node));
  }

  /** current = id of the running step. Everything before it is finished. `kind` is running, waiting or stopped. */
  show(current, progress, message, kind = "running") {
    const at = this.rows.findIndex((r) => r.id === current);
    this.rows.forEach((row, i) => {
      const state = current === "all" || i < at ? "done" : i === at ? kind : "todo";
      row.node.className = `stage-row ${state}`;
      if (state === "running") row.node.setAttribute("aria-current", "step"); else row.node.removeAttribute("aria-current");
      row.bar.set(state === "running" ? progress : 0);
      row.number.textContent = state === "running" ? percent(progress) : "";
      row.message.textContent = i === at ? message || "" : "";
    });
  }
}
