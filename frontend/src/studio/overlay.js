// Draws a subtitle on a canvas the same way FFmpeg draws it into the exported video.
import { layout } from "./layout.js";

const SHADOW_OPACITY = 0.6;
const scratch = document.createElement("canvas");

export function fontOf(style, size) {
  const family = style.font === "Arial" ? 'Arial, "Liberation Sans", Arimo, Helvetica, sans-serif' : `"AISUB ${style.font}"`;
  return `${style.italic ? "italic " : ""}${style.bold ? "700" : "400"} ${size}px ${family}`;
}

/** Fonts load on first use. Resolves when text can be drawn in the right font. */
export const loadFont = (style) => document.fonts.load(fontOf(style, 40), "Abc").catch(() => {});

function drawText(ctx, place, style, dx, dy, fill, stroke) {
  ctx.font = fontOf(style, place.em);
  ctx.textAlign = style.align;
  ctx.textBaseline = "alphabetic";
  ctx.lineJoin = "round";
  const outline = style.outlineWidth * place.scale;
  if (outline > 0) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = outline * 2;
    for (const line of place.lines) ctx.strokeText(line.text, place.x + dx, line.baseline + dy);
  }
  ctx.fillStyle = fill;
  for (const line of place.lines) ctx.fillText(line.text, place.x + dx, line.baseline + dy);
}

/** `width` and `height` are the video's real size. The canvas may be any size with the same shape. */
export function drawSubtitle(canvas, text, style, width, height) {
  const ctx = canvas.getContext("2d");
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const place = text && layout(text, style, width, height);
  if (!place) return;
  const zoom = canvas.width / width;
  ctx.scale(zoom, zoom);
  if (style.bgOpacity > 0) {
    ctx.globalAlpha = style.bgOpacity / 100;
    ctx.fillStyle = style.bgColor;
    ctx.beginPath();
    ctx.roundRect(place.box.x, place.box.y, place.box.w, place.box.h, place.box.r);
    ctx.fill();
    ctx.globalAlpha = 1;
  }
  if (style.shadow > 0) {
    scratch.width = canvas.width;
    scratch.height = canvas.height;
    const shade = scratch.getContext("2d");
    shade.scale(zoom, zoom);
    const offset = style.shadow * place.scale;
    drawText(shade, place, style, offset, offset, "#000", "#000");
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalAlpha = SHADOW_OPACITY;
    ctx.drawImage(scratch, 0, 0);
    ctx.restore();
  }
  drawText(ctx, place, style, 0, 0, style.color, style.outlineColor);
}
