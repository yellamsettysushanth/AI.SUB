// The editing studio: video, subtitle list, style settings and timeline.
import { api, isExporting } from "../api.js";
import { ask, h, iconButton, toast } from "../util.js";
import { loadMetrics } from "../layout.js";
import { findActive, Player } from "../player.js";
import { EditorState } from "../editor-state.js";
import { SubtitleList } from "../editor-list.js";
import { StylePanel } from "../style-panel.js";
import { Timeline } from "../timeline.js";
import { go, refreshProject } from "../main.js";

export async function studioView(root, job, topbar) {
  const [config, data] = await Promise.all([api.config(), api.subtitles(job.id), loadMetrics()]);
  const { width, height, duration } = job.media;
  const state = new EditorState(job.id, data, duration);
  let list, timeline;
  const player = new Player({
    src: api.media(job.id, "preview"), width, height, duration, getState: () => state,
    onTime(now) {
      list?.highlight(findActive(state.segments, now)?.id, !player.video.paused);
      timeline?.follow(now);
    },
  });
  list = new SubtitleList(state, player);
  timeline = new Timeline(state, player, data.waveform);
  timeline.onselect = (id) => list.rows.get(id)?.node.scrollIntoView({ block: "nearest" });
  const style = new StylePanel(state, config, height > width * 1.2);

  // ---------- top bar ----------
  const undo = iconButton("undo", "Undo (Ctrl+Z)", () => state.undo()), redo = iconButton("redo", "Redo (Ctrl+Y)", () => state.redo());
  const saved = h("span", { class: "save-state", role: "status" });
  const exportButton = h("button", { type: "button", class: "btn primary", onclick: async () => {
    exportButton.disabled = true;
    const ok = await state.save();
    exportButton.disabled = false;
    if (ok) go(`${job.id}/export`); else toast(state.saveError?.message || "The latest changes could not be saved.", "error");
  } }, isExporting(job) ? "View export" : "Export");
  topbar.append(h("span", { class: "topbar-title" }, job.filename), saved, undo, redo, exportButton);

  // ---------- tabs ----------
  const panels = { subtitles: list.node, style: style.node };
  const tabs = Object.keys(panels).map((name) => h("button", { type: "button", role: "tab", id: `tab-${name}`, "aria-controls": `panel-${name}`, onclick: () => open(name) }, name === "style" ? "Style" : "Subtitles"));
  const open = (name) => tabs.forEach((tab) => {
    const key = tab.id.slice(4), on = key === name;
    tab.setAttribute("aria-selected", on);
    tab.tabIndex = on ? 0 : -1;
    panels[key].hidden = !on;
  });
  for (const [name, panel] of Object.entries(panels)) { panel.id = `panel-${name}`; panel.setAttribute("role", "tabpanel"); panel.setAttribute("aria-labelledby", `tab-${name}`); }
  const tabBar = h("div", { class: "tabs", role: "tablist", "aria-label": "Editor", onkeydown: (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    const other = tabs.find((t) => t.getAttribute("aria-selected") !== "true");
    other.click(); other.focus();
  } }, tabs,
    h("button", { type: "button", class: "link regenerate", onclick: async () => {
      const sure = await ask("Generate the subtitles again?", "You can choose other options. Your edits to the text and timing will be replaced. The style stays.",
        [{ label: "Keep my edits", value: false }, { label: "Generate again", value: true, kind: "primary" }]);
      if (sure) { await state.save(); go(`${job.id}/options`); }
    } }, "Generate again"));
  open("subtitles");

  root.append(h("div", { class: "studio" },
    h("section", { class: "studio-video", "aria-label": "Video preview" }, player.node),
    h("section", { class: "studio-side" }, tabBar, list.node, style.node), timeline.node));

  // ---------- keep everything up to date ----------
  let warned = null;
  const conflict = async () => {
    const keep = await ask("Changed in another tab", "These subtitles were also edited in another tab or window. Which version do you want?",
      [{ label: "Load the other version", value: false }, { label: "Keep this version", value: true, kind: "primary" }]);
    if (keep === false) { state.discard(); refreshProject(); } else state.save(false, true);
  };
  const update = (reason) => {
    undo.disabled = !state.past.length;
    redo.disabled = !state.future.length;
    const labels = { saved: "Saved", pending: "Saving", saving: "Saving", error: "Not saved" };
    saved.textContent = labels[state.saveState];
    saved.title = state.saveError?.message || "";
    saved.classList.toggle("bad", state.saveState === "error");
    if (reason === "save") {
      if (state.saveState !== "error") { warned = null; return; }
      const { code, message } = state.saveError;
      if (code === warned || code === "offline") return;           // say it once, not at every attempt
      warned = code;
      if (code === "changed_elsewhere") conflict();
      else toast(code === "login_required" ? "You were logged out. Log in again in a new tab. Your changes are kept here and saved after that." : message, "error");
      return;
    }
    list.render();
    if (reason !== "text") style.sync();
    player.drawn = null;
    player.refresh();
  };
  state.subscribe(update);
  update();
  if (!state.segments.length) toast(job.message || "No speech was found. You can add subtitles yourself.");

  const keys = (e) => {
    const typing = e.target.closest?.("textarea, input:not([type=range]):not([type=color]), select");
    if ((e.ctrlKey || e.metaKey) && !e.altKey && ["z", "y"].includes(e.key.toLowerCase())) {
      e.preventDefault();
      if (e.key.toLowerCase() === "y" || e.shiftKey) state.redo(); else state.undo();
    } else if (!typing && !document.querySelector("dialog[open]")) {
      if (e.key === " " && !e.target.closest?.("button, a")) { e.preventDefault(); player.toggle(); }
      if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !e.target.closest?.("[role=tab], input")) player.goTo(player.video.currentTime + (e.key === "ArrowLeft" ? -2 : 2));
    }
  };
  const leaving = () => state.save(true);
  document.addEventListener("keydown", keys);
  window.addEventListener("pagehide", leaving);
  return () => {
    state.save();
    document.removeEventListener("keydown", keys);
    window.removeEventListener("pagehide", leaving);
    player.destroy();
    timeline.destroy();
  };
}
