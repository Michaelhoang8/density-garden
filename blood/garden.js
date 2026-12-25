// 2,638 blood cells as flowers: which gene they're using, who their neighbours are, and where the fences go.

export const PACKETS = [
  { gene: "CD3D", name: "T cells", color: "#4f8dff", job: "They remember germs you’ve had before, and lead the fight when one comes back." },
  { gene: "MS4A1", name: "B cells", color: "#ff6fb5", job: "They make antibodies, the little tags that mark a germ for attack." },
  { gene: "LYZ", name: "Monocytes", color: "#ffb52e", job: "They eat germs and clean up what’s left." },
  { gene: "GNLY", name: "Natural killers", color: "#ff4b3a", job: "They kill sick cells on sight, without waiting for orders." },
  { gene: "PPBP", name: "Platelets", color: "#c9a2ff", job: "Tiny scraps that plug a cut. Hardly cells at all." },
];
export const RIGHT = 0.65;
export const FENCES = [4.5, 5, 5.5, 6, 6.5, 7, 7.5, 8, 8.5, 9, 10];
export const NEIGHBOURS = 15;

/** Undo the skipping: how many copies of a gene each cell has. */
export function spread(packed, cells) {
  const out = new Uint16Array(cells);
  let at = -1;
  for (let i = 0; i < packed.length; i += 2) out[(at += packed[i])] = packed[i + 1];
  return out;
}

/** Copies in every 10,000, on a scale where doubling is one step. Big cells have more of everything, so raw copies aren't fair. */
export const bloom = (copies, total) => Float64Array.from(copies, (c, i) => Math.log1p((c / total[i]) * 10000));

/** The cells nearest a spot in the picture. */
export function nearest(garden, x, y, count = 25) {
  return garden.x
    .map((cx, i) => [(cx - x) ** 2 + (garden.y[i] - y) ** 2, i])
    .sort((a, b) => a[0] - b[0] || a[1] - b[1])
    .slice(0, count)
    .map((pair) => pair[1]);
}
const mean = (list, at) => at.reduce((sum, i) => sum + list[i], 0) / at.length;

/** The best a sign for this gene could do: the brightest group of 25 anywhere. */
export function brightest(garden, blooms) {
  let best = 0;
  for (let i = 0; i < garden.x.length; i++) if (blooms[i]) best = Math.max(best, mean(blooms, nearest(garden, garden.x[i], garden.y[i])));
  return best;
}
/** How good a spot is for a sign, from 0 to 1. */
export const spot = (garden, blooms, best, x, y) => mean(blooms, nearest(garden, x, y)) / best;

/**
 * Let the computer draw the fences (DBSCAN). A cell with 15 or more others within reach is part of a patch, itself included.
 * Patches are cells you can walk between without a step longer than `reach`. Distances use all 20 measurements, not the picture.
 */
export function fences(scores, dimensions, reach) {
  const cells = scores.length / dimensions,
    limit = reach * reach,
    near = Array.from({ length: cells }, () => []);
  for (let i = 0; i < cells; i++) {
    near[i].push(i);
    for (let j = i + 1; j < cells; j++) {
      let d = 0;
      for (let k = 0; k < dimensions && d <= limit; k++) d += (scores[i * dimensions + k] - scores[j * dimensions + k]) ** 2;
      if (d <= limit) near[i].push(j), near[j].push(i);
    }
  }
  const busy = near.map((list) => list.length >= NEIGHBOURS),
    patch = new Int16Array(cells).fill(-1);
  let count = 0;
  for (let start = 0; start < cells; start++) {
    if (!busy[start] || patch[start] >= 0) continue;
    const walk = [start];
    patch[start] = count;
    while (walk.length) for (const other of near[walk.pop()]) if (busy[other] && patch[other] < 0) (patch[other] = count), walk.push(other);
    count++;
  }
  // A quiet cell next to a patch joins it. If it touches two, it goes to the first.
  for (let i = 0; i < cells; i++) if (!busy[i]) for (const other of near[i]) if (busy[other] && (patch[i] < 0 || patch[other] < patch[i])) patch[i] = patch[other];
  return { patch, count, alone: patch.reduce((sum, p) => sum + (p < 0), 0) };
}

/** The packet that blooms brightest in a group of cells, next to how bright it gets anywhere. */
export function likeliest(blooms, bests, group) {
  const scores = PACKETS.map((p, i) => mean(blooms[i], group) / bests[i]);
  return scores.indexOf(Math.max(...scores));
}
