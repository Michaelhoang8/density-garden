import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { gunzipSync } from "node:zlib";
import {
  FENCES,
  PACKETS,
  RIGHT,
  bloom,
  brightest,
  fences,
  nearest,
  spot,
  spread,
} from "../blood/garden.js";

const page = readFileSync(
  new URL("../blood/index.html", import.meta.url),
  "utf8",
);
const garden = JSON.parse(
  gunzipSync(
    Buffer.from(page.match(/const PACKED="([^"]+)"/)[1], "base64"),
  ).toString(),
);
const cells = garden.x.length;
const raw = Buffer.from(garden.scores, "base64");
const scores = Float64Array.from(
  { length: raw.length / 4 },
  (_, i) => raw.readInt32LE(i * 4) / 100000,
);
const study = JSON.parse(
  readFileSync(
    new URL("../studies/baseline/study.json", import.meta.url),
    "utf8",
  ),
);
const at = Object.fromEntries(
  FENCES.map((reach) => [reach, fences(scores, garden.dimensions, reach)]),
);

test("the fences at 7 are the ones in the full study, cell for cell", () => {
  assert.deepEqual([...at[7].patch], study.clustering.labels);
  assert.equal(at[7].alone, study.clustering.noise);
});

test("too short leaves strangers, too long makes one patch", () => {
  assert.ok(at[4.5].alone > cells * 0.95);
  assert.deepEqual(
    [7, 7.5, 8, 9, 10].map((r) => at[r].count),
    [4, 4, 2, 2, 1],
  );
  for (let i = 1; i < FENCES.length; i++)
    assert.ok(at[FENCES[i]].alone < at[FENCES[i - 1]].alone);
});

test("every sign has a right place, and it isn't somebody else's", () => {
  const blooms = PACKETS.map((p) =>
      bloom(spread(garden.copies[p.gene], cells), garden.total),
    ),
    best = blooms.map((b) => brightest(garden, b));
  PACKETS.forEach((packet, k) => {
    const good = [];
    for (let i = 0; i < cells; i += 3)
      if (
        spot(garden, blooms[k], best[k], garden.x[i], garden.y[i]) >= RIGHT &&
        blooms[k][i]
      )
        good.push(i);
    assert.ok(good.length > 0, packet.name);
    for (const [j, other] of PACKETS.entries())
      if (j !== k)
        assert.equal(
          good.filter(
            (i) =>
              spot(garden, blooms[j], best[j], garden.x[i], garden.y[i]) >=
              RIGHT,
          ).length,
          0,
          `${packet.name} and ${other.name}`,
        );
  });
});

test("nearest starts with the cell itself", () => {
  for (const i of [0, 700, 2637])
    assert.ok(nearest(garden, garden.x[i], garden.y[i], 3).includes(i));
});
