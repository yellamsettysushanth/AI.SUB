// Decides line breaks and positions. app/subtitles/layout.py does exactly the same for the export,
// with the same font measurements. Always change both files together.
const LINE_HEIGHT = 1.24, BASELINE = 0.35, PAD_X = 0.36, PAD_Y = 0.10, RADIUS = 0.18;
const SIDE_MARGIN = 0.06, EDGE_MARGIN = 0.04;

let metrics = null;
export async function loadMetrics() {
  metrics ||= await fetch("/static/fonts/metrics.json").then((r) => r.json());
}

export const variant = (style) => (style.bold ? "Bold" : "") + (style.italic ? "Italic" : "") || "Regular";

function measure(text, widths) {
  let sum = 0;
  for (const ch of text) sum += widths[ch] ?? (ch.codePointAt(0) > 0x2e80 ? 1000 : 600);
  return sum;
}

function greedy(words, limit, space) {
  const lines = [];
  let line = [], used = 0;
  for (const [text, width] of words) {
    const extra = line.length ? used + space + width : width;
    if (line.length && extra > limit) {
      lines.push([line.join(" "), used]);
      line = [text]; used = width;
    } else { line.push(text); used = extra; }
  }
  lines.push([line.join(" "), used]);
  return lines;
}

/** Use as few lines as possible, then make those lines about equally long. */
export function wrap(text, widths, limit) {
  const result = [];
  for (const paragraph of text.split("\n")) {
    const words = [];
    for (let word of paragraph.split(/\s+/).filter(Boolean)) {
      let chars = [...word];
      while (measure(chars, widths) > limit && chars.length > 1) {      // a word wider than the video
        let size = chars.length - 1;
        while (size > 1 && measure(chars.slice(0, size), widths) > limit) size--;
        words.push([chars.slice(0, size).join(""), measure(chars.slice(0, size), widths)]);
        chars = chars.slice(size);
      }
      words.push([chars.join(""), measure(chars, widths)]);
    }
    if (!words.length) continue;
    const space = measure(" ", widths);
    let lines = greedy(words, limit, space);
    if (lines.length > 1) {
      let low = Math.max(...words.map((w) => w[1])), high = limit;
      while (low < high) {
        const middle = Math.floor((low + high) / 2);
        if (greedy(words, middle, space).length <= lines.length) high = middle; else low = middle + 1;
      }
      lines = greedy(words, low, space);
    }
    result.push(...lines);
  }
  return result;
}

export function layout(text, style, width, height) {
  if (!metrics) return null;
  const font = metrics[style.font][variant(style)];
  const scale = Math.min(width, height) / 1080, em = style.size * scale;
  if (style.uppercase) text = text.toUpperCase();
  const pad = style.bgOpacity > 0 ? PAD_X * em : 0, side = SIDE_MARGIN * width;
  const limit = Math.floor(((width - 2 * side - 2 * pad) / em) * 1000);
  const lines = wrap(text, font.widths, Math.max(limit, 1));
  if (!lines.length) return null;
  const lineHeight = LINE_HEIGHT * em, padY = PAD_Y * em;
  const blockWidth = (Math.max(...lines.map((l) => l[1])) * em) / 1000;
  const blockHeight = lines.length * lineHeight + 2 * padY;
  const edge = EDGE_MARGIN * height;
  let top = edge + ((height - 2 * edge - blockHeight) * style.y) / 100;
  top = Math.max(0, Math.min(top, height - blockHeight));
  const x = { left: side + pad, center: width / 2, right: width - side - pad }[style.align];
  const left = { left: x, center: x - blockWidth / 2, right: x - blockWidth }[style.align];
  return {
    em, scale, x,
    lines: lines.map(([t], i) => ({ text: t, baseline: top + padY + (i + 0.5) * lineHeight + BASELINE * em })),
    box: { x: left - pad, y: top, w: blockWidth + 2 * pad, h: blockHeight, r: RADIUS * em },
  };
}
