// Presets and all style settings.
import { h, icon } from "./util.js";
import { drawSubtitle, loadFont } from "./overlay.js";

export class StylePanel {
  constructor(state, config, vertical) {
    this.state = state;
    this.vertical = vertical;
    this.syncers = [];
    this.presets = config.presets.map((p) => this.preset(p));
    this.node = h("div", { class: "style-panel" },
      h("section", {}, h("h3", {}, "Presets"), h("div", { class: "presets" }, this.presets)),
      h("section", {}, h("h3", {}, "Text"),
        this.row("Font", this.select("font", config.fonts)),
        this.slider("Size", "size", 16, 160, 1),
        this.row("Color", this.color("color")),
        this.row("Format", h("div", { class: "segmented" }, this.flag("bold", h("b", {}, "B"), "Bold"), this.flag("italic", h("i", {}, "I"), "Italic"), this.flag("uppercase", "AA", "Capital letters"))),
        this.row("Align", h("div", { class: "segmented" }, ["left", "center", "right"].map((v) => this.choice("align", v, icon(v), `Align ${v}`))))),
      h("section", {}, h("h3", {}, "Position"),
        this.row("Place", h("div", { class: "segmented" }, [[4, "Top"], [50, "Center"], [96, "Bottom"]].map(([v, label]) => this.choice("y", v, label, label)))),
        this.slider("Height", "y", 0, 100, 1, (v) => (v <= 0 ? "Top" : v >= 100 ? "Bottom" : `${v}%`))),
      h("section", {}, h("h3", {}, "Background"),
        this.row("Color", this.color("bgColor")),
        this.slider("Opacity", "bgOpacity", 0, 100, 5, (v) => `${v}%`)),
      h("section", {}, h("h3", {}, "Outline and shadow"),
        this.slider("Outline", "outlineWidth", 0, 20, 1, (v) => (v ? v : "Off")),
        this.row("Outline color", this.color("outlineColor")),
        this.slider("Shadow", "shadow", 0, 20, 1, (v) => (v ? v : "Off"))));
    this.sync();
  }

  set(key, value, group) { this.state.setStyle({ [key]: value }, group ? key : null); }
  onSync(fn) { this.syncers.push(fn); }
  sync() { for (const fn of this.syncers) fn(this.state.style); }

  row(label, control) { return h("div", { class: "field" }, h("span", { class: "field-label" }, label), control); }

  preset(preset) {
    const canvas = h("canvas", { width: "320", height: "120", "aria-hidden": "true" });
    // Drawn with the real subtitle code, on a wide and flat stand-in for a video.
    const look = { ...preset.style, y: 50, size: preset.style.size * 4, align: "center", outlineWidth: preset.style.outlineWidth * 4, shadow: preset.style.shadow * 4 };
    const draw = () => drawSubtitle(canvas, "Hello there", look, 2880, 1080);
    draw();
    loadFont(look).then(draw);
    const button = h("button", { type: "button", class: "preset", onclick: () => {
      // On vertical videos, stay above the buttons that apps show at the bottom.
      this.state.setStyle({ ...preset.style, y: this.vertical ? Math.min(80, preset.style.y) : preset.style.y });
    } }, canvas, h("span", {}, preset.name));
    this.onSync((s) => {
      button.setAttribute("aria-pressed", s.preset === preset.id);
      const changed = s.preset === preset.id && Object.keys(preset.style).some((k) => k !== "y" && s[k] !== preset.style[k]);
      button.lastChild.textContent = preset.name + (changed ? " (edited)" : "");
    });
    return button;
  }

  select(key, options) {
    const node = h("select", { class: "select", "aria-label": "Font" }, options.map((o) => h("option", { value: o }, o)));
    node.addEventListener("change", () => this.set(key, node.value));
    this.onSync((s) => { node.value = s[key]; });
    return node;
  }

  slider(label, key, min, max, step, format = (v) => v) {
    const output = h("output", {});
    const input = h("input", { type: "range", min: String(min), max: String(max), step: String(step), "aria-label": label });
    input.addEventListener("input", () => this.set(key, Number(input.value), true));
    this.onSync((s) => {
      input.value = String(s[key]);
      input.style.setProperty("--fill", `${((s[key] - min) / (max - min)) * 100}%`);
      output.textContent = format(Math.round(s[key]));
    });
    return h("label", { class: "field" }, h("span", { class: "field-label" }, label), input, output);
  }

  color(key) {
    const names = { color: "Text color", bgColor: "Background color", outlineColor: "Outline color" };
    const picker = h("input", { type: "color", "aria-label": names[key] });
    const code = h("input", { type: "text", class: "hex", maxlength: "7", spellcheck: "false", "aria-label": `${names[key]} code` });
    picker.addEventListener("input", () => this.pickColor(key, picker.value));
    code.addEventListener("change", () => {
      const value = code.value.trim().replace(/^#?/, "#");
      if (/^#[0-9a-f]{6}$/i.test(value)) this.pickColor(key, value); else code.value = this.state.style[key];
    });
    this.onSync((s) => { picker.value = s[key].toLowerCase(); code.value = s[key].toUpperCase(); });
    return h("div", { class: "color" }, picker, code);
  }

  /** Choosing a background color while the background is off would do nothing visible, so turn it on. */
  pickColor(key, value) {
    const extra = key === "bgColor" && this.state.style.bgOpacity === 0 ? { bgOpacity: 80 } : key === "outlineColor" && this.state.style.outlineWidth === 0 ? { outlineWidth: 3 } : {};
    this.state.setStyle({ [key]: value.toUpperCase(), ...extra }, key);
  }

  flag(key, content, label) {
    const node = h("button", { type: "button", "aria-label": label, title: label, onclick: () => this.set(key, !this.state.style[key]) }, content);
    this.onSync((s) => node.setAttribute("aria-pressed", s[key]));
    return node;
  }

  choice(key, value, content, label) {
    const node = h("button", { type: "button", "aria-label": label, title: label, onclick: () => this.set(key, value) }, content);
    this.onSync((s) => node.setAttribute("aria-pressed", s[key] === value));
    return node;
  }
}
