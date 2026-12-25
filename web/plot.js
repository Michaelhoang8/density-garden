export const PALETTE = [
  "#4f8dff",
  "#ffb52e",
  "#ff6fb5",
  "#ff4b3a",
  "#c9a2ff",
  "#3fd0b4",
  "#e2d780",
  "#c6a499",
];
export function bounds(points) {
  const xs = points.map((p) => p.x),
    ys = points.map((p) => p.y);
  if (!points.length || !xs.concat(ys).every(Number.isFinite))
    throw new Error("Finite plot points required");
  const x0 = Math.min(...xs),
    x1 = Math.max(...xs),
    y0 = Math.min(...ys),
    y1 = Math.max(...ys);
  return { x0, x1: x1 === x0 ? x1 + 1 : x1, y0, y1: y1 === y0 ? y1 + 1 : y1 };
}
export function colorScale(value, max) {
  const t = Math.max(0, Math.min(1, max > 0 ? value / max : 0));
  const lo = [77, 127, 60],
    mid = [255, 159, 90],
    hi = [255, 227, 77];
  const a = t < 0.5 ? lo : mid,
    b = t < 0.5 ? mid : hi,
    f = t < 0.5 ? t * 2 : (t - 0.5) * 2;
  return `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * f)).join(",")})`;
}
export class Scatter {
  constructor(canvas, onSelect, onHover) {
    this.canvas = canvas;
    this.onSelect = onSelect;
    this.onHover = onHover;
    this.points = [];
    this.selected = new Set();
    this.area = false;
    this.drag = null;
    this.observer = new ResizeObserver(() => this.draw());
    this.observer.observe(canvas);
    canvas.addEventListener("pointerdown", (event) => {
      if (!this.points.length) return;
      const p = this.position(event);
      if (this.area || event.shiftKey) {
        this.drag = { a: p, b: p };
        canvas.setPointerCapture(event.pointerId);
        event.preventDefault();
      } else {
        const hit = this.nearest(p);
        if (hit) this.onSelect([hit.id], true);
      }
    });
    canvas.addEventListener("pointermove", (event) => {
      const p = this.position(event);
      if (this.drag) {
        this.drag.b = p;
        this.draw();
      } else this.onHover(this.nearest(p), p);
    });
    canvas.addEventListener("pointerup", (event) => {
      if (!this.drag) return;
      const { a, b } = this.drag;
      this.drag = null;
      const selected = this.screenPoints.filter(
        (p) =>
          p.px >= Math.min(a.x, b.x) &&
          p.px <= Math.max(a.x, b.x) &&
          p.py >= Math.min(a.y, b.y) &&
          p.py <= Math.max(a.y, b.y),
      );
      this.onSelect(
        selected.map((p) => p.id),
        false,
      );
      this.draw();
      if (canvas.hasPointerCapture(event.pointerId))
        canvas.releasePointerCapture(event.pointerId);
    });
    canvas.addEventListener("pointercancel", () => {
      this.drag = null;
      this.draw();
    });
    canvas.addEventListener("pointerleave", () => this.onHover(null));
  }
  position(event) {
    const r = this.canvas.getBoundingClientRect();
    return { x: event.clientX - r.left, y: event.clientY - r.top };
  }
  nearest(p) {
    let best = null,
      d = 100;
    for (const point of this.screenPoints || []) {
      const n = (p.x - point.px) ** 2 + (p.y - point.py) ** 2;
      if (n < d) {
        d = n;
        best = point;
      }
    }
    return best;
  }
  set(points, selected) {
    this.points = points.map((p) => ({ ...p }));
    this.selected = new Set(selected);
    this.draw();
  }
  draw() {
    const box = this.canvas.getBoundingClientRect(),
      w = box.width,
      h = box.height,
      dpr = Math.min(devicePixelRatio || 1, 2);
    this.canvas.width = Math.round(w * dpr);
    this.canvas.height = Math.round(h * dpr);
    const c = this.canvas.getContext("2d");
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.clearRect(0, 0, w, h);
    if (!this.points.length) return;
    const b = bounds(this.points),
      left = 49,
      right = w - 18,
      top = 18,
      bottom = h - 63;
    const rangeX = b.x1 - b.x0,
      rangeY = b.y1 - b.y0;
    const x = (value) =>
        left + 8 + ((value - b.x0) / rangeX) * (right - left - 16),
      y = (value) =>
        bottom - 8 - ((value - b.y0) / rangeY) * (bottom - top - 16);
    c.strokeStyle = "#7a6250";
    c.lineWidth = 1;
    c.beginPath();
    c.moveTo(left, top);
    c.lineTo(left, bottom);
    c.lineTo(right, bottom);
    c.stroke();
    c.font = "600 14px Hanken";
    c.fillStyle = "#fffef7";
    for (let i = 0; i < 5; i++) {
      const vx = b.x0 + (rangeX * i) / 4,
        vy = b.y0 + (rangeY * i) / 4;
      c.textAlign = "center";
      c.fillText(vx.toFixed(Math.abs(vx) < 100 ? 1 : 0), x(vx), bottom + 19);
      c.textAlign = "right";
      c.fillText(vy.toFixed(Math.abs(vy) < 100 ? 1 : 0), left - 7, y(vy) + 4);
      c.strokeStyle = "#4a3628";
      c.beginPath();
      c.moveTo(left, y(vy));
      c.lineTo(right, y(vy));
      c.stroke();
    }
    this.screenPoints = this.points.map((p) => ({
      ...p,
      px: x(p.x),
      py: y(p.y),
    }));
    const hasSelection = this.selected.size > 0;
    for (const p of this.screenPoints) {
      const selected = this.selected.has(p.id);
      c.globalAlpha = hasSelection && !selected ? 0.17 : 1;
      c.fillStyle = p.color;
      c.beginPath();
      c.arc(p.px, p.py, selected ? 4.6 : 3.1, 0, Math.PI * 2);
      c.fill();
      if (selected) {
        c.strokeStyle = "#ffffff";
        c.lineWidth = 0.7;
        c.stroke();
      }
    }
    c.globalAlpha = 1;
    if (this.drag) {
      const { a, b } = this.drag;
      c.fillStyle = "#ffffff30";
      c.strokeStyle = "#ffffff";
      c.setLineDash([4, 3]);
      c.fillRect(a.x, a.y, b.x - a.x, b.y - a.y);
      c.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y);
      c.setLineDash([]);
    }
  }
}
