"""The garden page's cells are the source's cells, and its fences are the ones scikit-learn draws."""

import base64
import gzip
import json
import re
import subprocess
import unittest

import numpy as np
from sklearn.cluster import DBSCAN

from blood.build import HERE, page
from blood.cells import GENES, cells
from garden.source import load_source

ASK = """
import { FENCES, fences } from "./garden.js";
let text = ""; for await (const part of process.stdin) text += part;
const { scores, dimensions } = JSON.parse(text);
console.log(JSON.stringify(FENCES.map((r) => [r, [...fences(scores, dimensions, r).patch]])));
"""


class Blood(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = cells()

    def test_copies_match_the_original_file(self):
        counts, genes, _, _ = load_source()
        study = json.loads((HERE.parent / "studies/baseline/study.json").read_text())
        symbols = [gene["symbol"] for gene in genes]
        for name in GENES:
            row = np.zeros(len(self.data["x"]), int)
            steps = np.array(self.data["copies"][name]).reshape(-1, 2)
            row[np.cumsum(steps[:, 0]) - 1] = steps[:, 1]
            original = counts.tocsr()[symbols.index(name)].toarray().ravel()
            self.assertEqual(row.tolist(), original[study["qc"]["accepted"]].tolist())

    def test_fences_match_scikit_learn(self):
        scores = np.frombuffer(base64.b64decode(self.data["scores"]), "<i4") / 100000
        dimensions = self.data["dimensions"]
        asked = json.dumps({"scores": scores.tolist(), "dimensions": dimensions})
        got = json.loads(
            subprocess.run(
                ["node", "--input-type=module", "-e", ASK],
                cwd=HERE,
                input=asked,
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        )
        for reach, patch in got:
            model = DBSCAN(eps=reach, min_samples=15).fit(
                scores.reshape(-1, dimensions)
            )
            mine, theirs = np.array(patch), model.labels_
            self.assertEqual((mine < 0).tolist(), (theirs < 0).tolist(), reach)
            # A cell on the edge of two patches may go to either, so compare the busy ones.
            busy = model.core_sample_indices_
            pairs = set(zip(mine[busy].tolist(), theirs[busy].tolist()))
            self.assertEqual(len(pairs), len({a for a, _ in pairs}))
            self.assertEqual(len(pairs), len({b for _, b in pairs}))

    def test_the_committed_page_is_current(self):
        def opened(text):
            before, packed, after = re.split(r'const PACKED="([^"]+)"', text)
            return before, gzip.decompress(base64.b64decode(packed)), after

        saved = (HERE / "index.html").read_text(encoding="utf-8")
        self.assertEqual(opened(saved), opened(page()))


if __name__ == "__main__":
    unittest.main()
