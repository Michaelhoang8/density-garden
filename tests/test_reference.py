"""Mutation checks for the independent verifier, not mirrored app assertions."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from scripts.verify_reference import ROOT, verify


class IndependentReferenceTests(unittest.TestCase):
    def test_download_sorted_key_roundtrip_preserves_receipt_links(self):
        baseline = json.loads(
            (ROOT / "studies/baseline/study.json").read_text(encoding="utf-8")
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "download.json"
            path.write_text(
                json.dumps(baseline, sort_keys=True, separators=(",", ":")),
                encoding="utf-8",
            )
            result = verify(path)
            self.assertEqual(result["run_id"], baseline["run_id"])

    def test_corrupted_numerical_and_provenance_claims_are_rejected(self):
        baseline = json.loads(
            (ROOT / "studies/baseline/study.json").read_text(encoding="utf-8")
        )
        mutations = [
            lambda x: x["qc"]["total_umis"].__setitem__(
                0, x["qc"]["total_umis"][0] + 1
            ),
            lambda x: x["features"]["selected_gene_indices"].__setitem__(0, 0),
            lambda x: x["pca_scores"][0].__setitem__(0, x["pca_scores"][0][0] + 1),
            lambda x: x["clustering"]["labels"].__setitem__(0, -1),
            lambda x: x["display"]["points"][0].__setitem__(0, 1000000),
            lambda x: x["stage_chain"]["qc"]["parents"].__setitem__("source", "0" * 64),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mutated.json"
            for number, mutation in enumerate(mutations):
                value = copy.deepcopy(baseline)
                mutation(value)
                path.write_text(json.dumps(value), encoding="utf-8")
                with self.subTest(mutation=number), self.assertRaises(AssertionError):
                    verify(path)


if __name__ == "__main__":
    unittest.main()
