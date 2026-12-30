// Small helpers shared by every screen.

/** Create an element: h("button", {class: "btn", onclick}, "Save") */
export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (key in node && typeof value !== "string") node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

export function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  return svg;
}

export const setIcon = (button, name) => button.querySelector("use").setAttribute("href", `#i-${name}`);

export function iconButton(name, label, onclick, extra = {}) {
  return h("button", { type: "button", class: "icon-btn", "aria-label": label, title: label, onclick, ...extra }, icon(name));
}

export const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
export const round3 = (value) => Math.round(value * 1000) / 1000;

/** 75.5 -> "1:15.500", or "1:15" without milliseconds */
export function formatTime(seconds, { ms = true, hours = false } = {}) {
  const total = Math.max(0, ms ? Math.round(seconds * 1000) : Math.floor(seconds) * 1000);
  const hh = Math.floor(total / 3600000), mm = Math.floor(total / 60000) % 60, ss = Math.floor(total / 1000) % 60;
  const pad = (n, size = 2) => String(n).padStart(size, "0");
  const head = hh || hours ? `${hh}:${pad(mm)}` : ms ? pad(mm) : String(mm);
  return `${head}:${pad(ss)}${ms ? "." + pad(total % 1000, 3) : ""}`;
}

/** Accepts "1:02.5", "62.5" and "00:01:02,500". Returns null when it isn't a time. */
export function parseTime(text) {
  const parts = text.trim().replace(",", ".").split(":");
  if (parts.length > 3 || !parts.every((p, i) => (i === parts.length - 1 ? /^\d+(\.\d*)?$/ : /^\d+$/).test(p))) return null;
  return round3(parts.reduce((sum, part) => sum * 60 + Number(part), 0));
}

export function formatSize(bytes) {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GB`;
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export function toast(message, kind = "info") {
  const node = h("div", { class: `toast ${kind}` }, message);
  document.getElementById("toasts").append(node);
  setTimeout(() => node.remove(), kind === "error" ? 7000 : 3500);
}

/** Ask a question. Resolves to the value of the chosen button, or null when closed. */
export function ask(title, text, buttons) {
  const dialog = document.getElementById("dialog");
  return new Promise((resolve) => {
    let answer = null;
    dialog.replaceChildren(
      h("h2", {}, title), h("p", {}, text),
      h("div", { class: "dialog-actions" }, buttons.map((b) =>
        h("button", { type: "button", class: `btn ${b.kind || ""}`, onclick: () => { answer = b.value; dialog.close(); } }, b.label))),
    );
    dialog.onclose = () => resolve(answer);
    dialog.showModal();
  });
}

/** A progress bar that shows a real value, or a neutral "working" state when there is none. */
export function progressBar(label) {
  const fill = h("div", { class: "bar-fill" });
  const node = h("div", { class: "bar", role: "progressbar", "aria-label": label, "aria-valuemin": "0", "aria-valuemax": "100" }, fill);
  return {
    node,
    set(value) {
      node.classList.toggle("waiting", value === null || value === undefined);
      if (value === null || value === undefined) { fill.style.width = ""; node.removeAttribute("aria-valuenow"); return; }
      fill.style.width = `${value * 100}%`;
      node.setAttribute("aria-valuenow", Math.floor(value * 100));
    },
  };
}
export const percent = (value) => (value === null || value === undefined ? "" : `${Math.floor(value * 100)}%`);
