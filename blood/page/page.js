const $ = (id) => document.getElementById(id),
  still = matchMedia("(prefers-reduced-motion:reduce)").matches,
  say = (n) => n.toLocaleString("en-US"),
  PATCHES = ["#4f8dff", "#ffb52e", "#ff6fb5", "#ff4b3a", "#c9a2ff", "#3fd0b4"];
let garden,
  cells,
  scores,
  blooms = {},
  bests = {},
  packet = 0,
  gene = PACKETS[0].gene,
  signs = [],
  mode = "plant",
  drawn = null,
  picked = null,
  open = 0,
  cache = {};

const low = (p) => (/^[TB] /.test(p.name) ? p.name : p.name.toLowerCase());
const bloomOf = (name) => (blooms[name] ??= bloom(spread(garden.copies[name], cells), garden.total));
const bestOf = (name) => (bests[name] ??= brightest(garden, bloomOf(name)));

function flower(pen, x, y, r, color, heart = "#fff3b0") {
  pen.fillStyle = color;
  for (let k = 0; k < 5; k++) {
    const a = (k * Math.PI * 2) / 5 - Math.PI / 2;
    pen.beginPath();
    pen.arc(x + Math.cos(a) * r * 0.62, y + Math.sin(a) * r * 0.62, r * 0.52, 0, 7);
    pen.fill();
  }
  pen.fillStyle = heart;
  pen.beginPath();
  pen.arc(x, y, r * 0.38, 0, 7);
  pen.fill();
}
let place;
function layout(w, h) {
  const mx = Math.max(...garden.x),
    my = Math.max(...garden.y),
    k = Math.min((w - 44) / mx, (h - 44) / my);
  place = { k, left: (w - mx * k) / 2, top: (h - my * k) / 2 };
}
const px = (i) => place.left + garden.x[i] * place.k,
  py = (i) => place.top + garden.y[i] * place.k;

function draw() {
  const canvas = $("bed"),
    dpr = Math.min(2, devicePixelRatio || 1),
    w = canvas.clientWidth,
    h = canvas.clientHeight,
    pen = canvas.getContext("2d");
  if (!w) return;
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) (canvas.width = Math.round(w * dpr)), (canvas.height = Math.round(h * dpr));
  pen.setTransform(dpr, 0, 0, dpr, 0, 0);
  pen.clearRect(0, 0, w, h);
  layout(w, h);
  const small = w < 520 ? 0.62 : w < 760 ? 0.8 : 1;
  if (mode === "fence" && drawn) {
    for (let i = 0; i < cells; i++)
      if (drawn.patch[i] < 0) {
        pen.fillStyle = "#8d8378";
        pen.beginPath();
        pen.arc(px(i), py(i), 2.4 * small, 0, 7);
        pen.fill();
      }
    for (let i = 0; i < cells; i++) if (drawn.patch[i] >= 0) flower(pen, px(i), py(i), 5.6 * small, PATCHES[drawn.patch[i] % PATCHES.length]);
  } else {
    const list = bloomOf(gene),
      best = Math.max(...list),
      color = PACKETS.find((p) => p.gene === gene)?.color ?? "#ffffff";
    for (let i = 0; i < cells; i++)
      if (!list[i]) {
        pen.fillStyle = "#5c9a48";
        pen.beginPath();
        pen.arc(px(i), py(i), 2.3 * small, 0, 7);
        pen.fill();
      }
    for (let i = 0; i < cells; i++) if (list[i]) flower(pen, px(i), py(i), (3 + 5.4 * (list[i] / best) ** 1.3) * small * open, color);
  }
  for (const [k, s] of signs.entries()) if (s) sign(pen, place.left + s.x * place.k, place.top + s.y * place.k, PACKETS[k], small);
  if (picked !== null) {
    pen.strokeStyle = "#fff";
    pen.lineWidth = 3;
    pen.beginPath();
    pen.arc(px(picked), py(picked), 12, 0, 7);
    pen.stroke();
  }
}
function sign(pen, x, y, p, small) {
  pen.font = `750 ${small < 0.7 ? 14 : 17}px Text`;
  const wide = pen.measureText(p.name).width + 22,
    high = small < 0.7 ? 25 : 31;
  pen.fillStyle = "#8a5a33";
  pen.fillRect(x - 3, y - 26, 6, 28);
  pen.fillStyle = p.color;
  pen.fillRect(x - wide / 2 - 3, y - 26 - high - 3, wide + 6, high + 6);
  pen.fillStyle = "#fffef7";
  pen.fillRect(x - wide / 2, y - 26 - high, wide, high);
  pen.fillStyle = "#14330f";
  pen.textAlign = "center";
  pen.textBaseline = "middle";
  pen.fillText(p.name, x, y - 26 - high / 2 + 1);
}
function grow() {
  if (still) return (open = 1), draw();
  const began = performance.now();
  (function step(now) {
    const t = Math.min(1, (now - began) / 420);
    open = 0.25 + 0.75 * (1 - (1 - t) ** 3);
    draw();
    if (t < 1) requestAnimationFrame(step);
  })(began);
}

function packets() {
  $("packets").innerHTML = PACKETS.map((p, i) => {
    const petals = Array.from({ length: 5 }, (_, k) => `<circle cx="${60 + 17 * Math.cos((k * 2 * Math.PI) / 5 - Math.PI / 2)}" cy="${42 + 17 * Math.sin((k * 2 * Math.PI) / 5 - Math.PI / 2)}" r="13.500" fill="#fffef7"/>`).join("");
    return `<button data-i="${i}" aria-pressed="${gene === p.gene}"><svg class="art" viewBox="0 0 120 84" aria-hidden="true"><rect width="120" height="84" fill="${p.color}"/>${petals}<circle cx="60" cy="42" r="10" fill="#14330f"/>${signs[i] ? `<circle cx="103" cy="17" r="12" fill="#14330f"/><path d="M97 17l4 4 8-9" fill="none" stroke="#fff" stroke-width="3"/>` : ""}</svg><b>${p.name}</b><span>${p.gene}</span></button>`;
  }).join("");
  for (const b of $("packets").children) b.onclick = () => choose(+b.dataset.i);
}
function choose(i) {
  packet = i;
  gene = PACKETS[i].gene;
  $("gene").value = gene;
  packets();
  $("packets").children[i].focus({ preventScroll: true });
  tell(signs[i] ? `${PACKETS[i].name}: found.` : `Where do the ${low(PACKETS[i])} live?`, signs[i] ? PACKETS[i].job : `Every cell using the gene ${gene} just bloomed. Bigger means more. Click the thickest patch to plant the sign.`, !!signs[i]);
  grow();
}
function tell(big, small, good = false) {
  $("say").textContent = big;
  $("job").textContent = small;
  $("note").className = `card${good ? " good" : ""}`;
}
function plant(x, y) {
  const p = PACKETS[packet],
    score = spot(garden, bloomOf(p.gene), bestOf(p.gene), x, y),
    close = Math.hypot(garden.x[nearest(garden, x, y, 1)[0]] - x, garden.y[nearest(garden, x, y, 1)[0]] - y);
  if (close > 110) return tell("That’s bare soil.", "Plant it where the flowers are.");
  if (score < RIGHT) return tell("Not there.", score < 0.25 ? `Hardly anything there is using ${p.gene}.` : `Some cells there use ${p.gene}, but there’s a thicker patch somewhere else.`);
  signs[packet] = { x, y };
  packets();
  const left = PACKETS.length - signs.filter(Boolean).length;
  tell(`Yes, that’s where the ${low(p)} live.`, left ? p.job : `${p.job} That’s all five. Now see if the computer finds the same patches.`, true);
  draw();
}

function pick(i) {
  picked = i;
  const list = PACKETS.map((p, k) => [p, spread(garden.copies[p.gene], cells)[i], bloomOf(p.gene)[i] / Math.max(...bloomOf(p.gene))]);
  $("cell").innerHTML = `<h2>One cell, up close</h2><p>The machine caught ${say(garden.total[i])} molecules in it, from ${say(garden.genes[i])} different genes.</p><dl>${list.map(([p, n]) => `<dt>${p.gene}, used by ${low(p)}</dt><dd>${n} cop${n === 1 ? "y" : "ies"}</dd>`).join("")}</dl>`;
}
$("bed").onclick = (e) => {
  const box = $("bed").getBoundingClientRect(),
    x = (e.clientX - box.left - place.left) / place.k,
    y = (e.clientY - box.top - place.top) / place.k,
    i = nearest(garden, x, y, 1)[0];
  if (Math.hypot(garden.x[i] - x, garden.y[i] - y) < 60) pick(i);
  if (mode === "plant" && PACKETS[packet].gene === gene && !signs[packet]) plant(x, y);
  draw();
};

function fence() {
  const reach = FENCES[+$("reach").value];
  drawn = cache[reach] ??= fences(scores, garden.dimensions, reach);
  $("far").textContent = reach.toFixed(1);
  const sizes = Array(drawn.count).fill(0);
  for (const p of drawn.patch) if (p >= 0) sizes[p]++;
  $("fsay").textContent =
    drawn.count === 1 && reach < 5 ? "Too short. Almost everyone’s a stranger." : drawn.count === 1 ? "Too long. The whole garden is one patch." : drawn.count === 2 && reach > 7 ? "Two patches. It has lumped several kinds of cell together." : `${drawn.count} patches, and ${say(drawn.alone)} cells that don’t belong to any.`;
  $("patches").innerHTML =
    sizes.map((n, p) => {
      const group = [...drawn.patch.keys()].filter((i) => drawn.patch[i] === p),
        kind = likeliest(PACKETS.map((q) => bloomOf(q.gene)), PACKETS.map((q) => bestOf(q.gene)), group);
      return `<li><i style="background:${PATCHES[p % PATCHES.length]}"></i>${say(n)} cells, mostly like ${low(PACKETS[kind])}</li>`;
    }).join("") + `<li><i style="background:#8d8378"></i>${say(drawn.alone)} on their own</li>`;
  draw();
}
$("reach").oninput = fence;
function tab(to) {
  mode = to;
  $("plant").hidden = to !== "plant";
  $("fence").hidden = to !== "fence";
  $("tplant").setAttribute("aria-pressed", to === "plant");
  $("tfence").setAttribute("aria-pressed", to === "fence");
  to === "fence" ? fence() : grow();
  $("bed").setAttribute("aria-label", to === "fence" ? "The garden, coloured by the patches the computer found" : "The garden. Cells using the chosen gene are in bloom.");
}
$("tplant").onclick = () => tab("plant");
$("tfence").onclick = () => tab("fence");
$("gene").onchange = () => {
  gene = $("gene").value;
  const p = PACKETS.findIndex((q) => q.gene === gene);
  if (p >= 0) return choose(p);
  packets();
  const n = garden.copies[gene].length / 2;
  tell(`${gene} is on in ${say(n)} cells.`, n > cells * 0.9 ? "Nearly every cell uses it, so it can’t tell them apart." : "Look at which patch it lights up. Is it one kind of cell, or part of one?");
  grow();
};
addEventListener("resize", () => garden && draw());
(async () => {
  const bytes = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
  garden = await new Response(new Blob([bytes(PACKED)]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
  cells = garden.x.length;
  scores = Float64Array.from(new Int32Array(bytes(garden.scores).buffer), (v) => v / 100000);
  $("gene").innerHTML = Object.keys(garden.copies).map((g) => `<option>${g}</option>`).join("");
  await document.fonts.ready;
  pick(garden.total.indexOf(Math.max(...garden.total)));
  choose(0);
  document.body.dataset.ready = "yes";
})();
