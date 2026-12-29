// Draws the record's face on a canvas: grooves with a visible gap between the tracks, and
// a printed paper label. No image files.

import * as THREE from "three";

import { DISC_RADIUS, grooveRadius } from "./geometry";

const SIZE = 2048;
export const LABEL_RADIUS = DISC_RADIUS * 0.335;
const px = (r: number) => (r / DISC_RADIUS) * (SIZE / 2);

const PAPER = "#f2ede3";
const SERIF = '"Hiragino Mincho ProN", "Yu Mincho", YuMincho, "Noto Serif JP", "Noto Serif CJK JP", serif';
const SANS = '"Helvetica Neue", Arial, sans-serif';

function canvas(size: number): CanvasRenderingContext2D {
  const element = document.createElement("canvas");
  element.width = element.height = size;
  const ctx = element.getContext("2d");
  if (!ctx) throw new Error("2D canvas is not available");
  return ctx;
}

function circle(ctx: CanvasRenderingContext2D, r: number) {
  ctx.beginPath();
  ctx.arc(0, 0, r, 0, Math.PI * 2);
}

function textOnArc(ctx: CanvasRenderingContext2D, text: string, radius: number, spacing: number) {
  const widths = [...text].map((c) => ctx.measureText(c).width + spacing);
  let angle = -widths.reduce((a, b) => a + b, 0) / radius / 2;
  [...text].forEach((c, i) => {
    const half = widths[i] / radius / 2;
    ctx.save();
    ctx.rotate(angle + half);
    ctx.fillText(c, 0, -radius);
    ctx.restore();
    angle += half * 2;
  });
}

// With `big` the label shows one large number above the caption, readable from a distance.
export function faceTexture(tracks: number, color: string, caption: string, size = SIZE, big?: { text: string; ink: string }): THREE.CanvasTexture {
  const ctx = canvas(size);
  ctx.scale(size / SIZE, size / SIZE);
  ctx.translate(SIZE / 2, SIZE / 2);
  circle(ctx, SIZE / 2);
  ctx.fillStyle = "#100f0f";
  ctx.fill();

  // Grooves: fine rings of slightly different greys, louder and quieter passages.
  const outer = px(grooveRadius(0));
  const inner = px(grooveRadius(1));
  let seed = 7;
  const noise = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let r = inner; r < outer; r += 2.6) {
    const passage = 0.5 + 0.5 * Math.sin(r * 0.045 + Math.sin(r * 0.013) * 3);
    circle(ctx, r);
    ctx.lineWidth = 1.3;
    ctx.strokeStyle = `rgba(255, 246, 232, ${0.02 + passage * 0.035 + noise() * 0.035})`;
    ctx.stroke();
  }
  // Smooth gaps between the tracks, as on a real LP.
  for (let i = 0; i <= tracks && tracks > 0; i++) {
    const r = px(grooveRadius(i / tracks));
    circle(ctx, r);
    ctx.lineWidth = 11;
    ctx.strokeStyle = "#0c0b0b";
    ctx.stroke();
    circle(ctx, r - 5);
    ctx.lineWidth = 1.6;
    ctx.strokeStyle = "rgba(255, 246, 232, 0.34)";
    ctx.stroke();
  }

  // Label
  const label = px(LABEL_RADIUS);
  circle(ctx, label);
  ctx.fillStyle = color;
  ctx.fill();
  ctx.strokeStyle = big ? big.ink : "rgba(255, 255, 255, 0.35)";
  ctx.globalAlpha = big ? 0.45 : 1;
  ctx.lineWidth = big ? 4 : 2;
  for (const r of big ? [0.92] : [0.95, 0.42]) {
    circle(ctx, label * r);
    ctx.stroke();
  }
  ctx.globalAlpha = 1;
  ctx.fillStyle = big ? big.ink : PAPER;
  ctx.textAlign = "center";
  if (big) {
    ctx.textBaseline = "alphabetic";
    ctx.font = `700 ${Math.round(label * 0.78)}px ${SERIF}`;
    ctx.fillText(big.text, 0, -label * 0.14);
    ctx.font = `700 ${Math.round(label * 0.17)}px ${SANS}`;
    ctx.fillText(caption, 0, label * 0.52);
  } else {
    ctx.textBaseline = "alphabetic";
    ctx.font = `700 24px ${SANS}`;
    textOnArc(ctx, "MUSIC TASTE ARCHAEOLOGY", label * 0.83, 7);
    ctx.textBaseline = "middle";
    ctx.font = `700 34px ${SANS}`;
    ctx.fillText("33⅓", -label * 0.66, 0);
    ctx.font = `400 22px ${SANS}`;
    ctx.fillText("STEREO", label * 0.66, 0);
    ctx.font = `700 40px ${SERIF}`;
    ctx.fillText(caption, 0, label * 0.62);
  }
  circle(ctx, px(0.07));
  ctx.fillStyle = "#1d1b19";
  ctx.fill();

  const texture = new THREE.CanvasTexture(ctx.canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 8;
  return texture;
}

// The bow-tie of light that grooves reflect.
export function sheenTexture(): THREE.CanvasTexture {
  const size = 1024;
  const ctx = canvas(size);
  const gradient = ctx.createConicGradient(0.5, size / 2, size / 2);
  const stops: [number, number][] = [
    [0, 0], [0.06, 0.03], [0.1, 0.13], [0.125, 0.2], [0.15, 0.12], [0.2, 0.03], [0.27, 0],
    [0.36, 0], [0.4, 0.05], [0.43, 0],
    [0.5, 0], [0.56, 0.03], [0.6, 0.13], [0.625, 0.2], [0.65, 0.12], [0.7, 0.03], [0.77, 0],
    [0.86, 0], [0.9, 0.05], [0.93, 0], [1, 0],
  ];
  for (const [at, alpha] of stops) gradient.addColorStop(at, `rgba(255, 238, 214, ${alpha})`);
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, size, size);
  const texture = new THREE.CanvasTexture(ctx.canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}
