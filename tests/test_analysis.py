"""Adversarial contracts and mathematical fixtures, distinct from publisher data."""

import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from scipy.sparse import csc_matrix

from garden.analysis import features, pca, quality
from garden.clustering import cluster
from garden.contract import DEFAULT, decode, settings, write_json
from garden.source import PREFIX, parse_archive, parse_matrix
from garden.stages import Stage


class CountContractTests(unittest.TestCase):
    def matrix(self, body, shape="2 2 2"):
        return (
            "%%MatrixMarket matrix coordinate real general\n%\n" + shape + "\n" + body
        ).encode()

    def test_exact_integer_lexemes_and_unique_coordinates(self):
        valid = parse_matrix(self.matrix("1 1 2.0\n2 2 3e0\n"), 2, 2)
        self.assertEqual(valid.sum(), 5)
        for body in [
            "1 1 1\n1 1 2\n",
            "1 1 1.00000000000000000001\n2 2 2\n",
            "1 1 NaN\n2 2 1\n",
            "1 1 -1\n2 2 1\n",
            "1 1 0\n2 2 1\n",
            "3 1 1\n2 2 1\n",
            "1 1 1\n",
            "1 1 1\n2 2 2\n2 1 3\n",
        ]:
            with self.subTest(body=body), self.assertRaises(ValueError):
                parse_matrix(self.matrix(body), 2, 2)

    def test_archive_links_unknown_paths_and_duplicates(self):
        for name, kind in [
            ("../matrix.mtx", tarfile.REGTYPE),
            (PREFIX + "matrix.mtx", tarfile.SYMTYPE),
        ]:
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode="w:gz") as t:
                item = tarfile.TarInfo(name)
                item.type = kind
                item.linkname = "/etc/passwd"
                t.addfile(item)
            with self.assertRaises(ValueError):
                parse_archive(stream.getvalue())

    def test_strict_json_and_configuration(self):
        for raw in [b'{"a":1,"a":2}', b'{"a":NaN}', b"{} {}"]:
            with self.assertRaises(ValueError):
                decode(raw)
        for key, value in [
            ("epsilon", 10**400),
            ("epsilon", float("inf")),
            ("epsilon", True),
            ("min_genes", 3.1),
            ("components", 31),
            ("max_genes", 199),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                settings({**DEFAULT, key: value})
        with self.assertRaises(ValueError):
            settings({**DEFAULT, "unknown": 1})


class NumericalTests(unittest.TestCase):
    def test_qc_inclusive_boundaries_and_all_gene_denominator(self):
        x = np.tile(np.array([[10], [90], [0]], dtype=np.int32), (1, 100))
        genes = [
            {"id": "a", "symbol": "MT-X"},
            {"id": "b", "symbol": "B"},
            {"id": "c", "symbol": "C"},
        ]
        q = quality(
            csc_matrix(x),
            genes,
            {**DEFAULT, "min_genes": 2, "max_genes": 2, "max_mito_percent": 10},
        )
        self.assertEqual(q["accepted"], list(range(100)))
        self.assertEqual(q["mitochondrial_percent"], [10.0] * 100)
        x[0, 0] = 11
        q = quality(
            csc_matrix(np.column_stack([x, x])),
            genes,
            {**DEFAULT, "min_genes": 2, "max_genes": 2, "max_mito_percent": 10},
        )
        self.assertEqual(q["excluded"], 2)

    def test_zero_count_and_minimum_population_failure(self):
        with self.assertRaisesRegex(ValueError, "Fewer than 100"):
            quality(
                csc_matrix(np.zeros((2, 100), dtype=np.int32)),
                [{"symbol": "A"}, {"symbol": "MT-B"}],
                {**DEFAULT, "min_genes": 0},
            )

    def test_feature_variance_and_pca_translation_independent_identity(self):
        rng = np.random.default_rng(19)
        counts = csc_matrix(rng.poisson(3, size=(130, 120)))
        genes = [{"id": str(i), "symbol": f"G{i}"} for i in range(130)]
        q = quality(counts, genes, {**DEFAULT, "min_genes": 0, "max_genes": 200})
        x, info = features(counts, genes, q, 100)
        self.assertEqual(x.shape, (120, 100))
        self.assertLess(np.abs(x.mean(axis=0)).max(), 1e-12)
        scores, loadings, summary = pca(x, 10)
        self.assertTrue(np.allclose(loadings @ loadings.T, np.eye(10), atol=1e-12))
        self.assertTrue(np.allclose(scores, x @ loadings.T))
        expected = np.linalg.eigvalsh(x.T @ x / 119)[-10:][::-1]
        self.assertTrue(
            np.allclose(expected, summary["explained_variance"], atol=1e-12)
        )
        self.assertEqual(len(set(info["selected_gene_indices"])), 100)

    def test_dbscan_inclusive_radius_and_unavailable_k_distance(self):
        result = cluster(np.array([[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]]), 1.0, 3)
        self.assertEqual(result["core"], [False, True, False])
        self.assertEqual(result["labels"], [0, 0, 0])
        result = cluster(np.array([[0.0, 0.0], [1.0, 0.0]]), 1.0, 3)
        self.assertEqual(result["labels"], [-1, -1])
        self.assertEqual(result["k_distances"], [None, None])

    def test_ambiguous_border_does_not_merge_core_components(self):
        x = np.array(
            [
                [-1.0, 0.0],
                [-1.8, 0.0],
                [-1.8, 0.1],
                [-1.8, -0.1],
                [1.0, 0.0],
                [1.8, 0.0],
                [1.8, 0.1],
                [1.8, -0.1],
                [0.0, 0.0],
            ]
        )
        result = cluster(x, 1.0, 4)
        self.assertEqual(result["clusters"], 2)
        self.assertFalse(result["core"][8])
        self.assertEqual(result["candidate_clusters"][8], [0, 1])
        self.assertEqual(result["labels"][8], 0)

    def test_clusters_match_dense_graph_on_seeded_clouds(self):
        rng = np.random.default_rng(998)
        for _ in range(20):
            points = rng.normal(size=(40, 4))
            epsilon = float(rng.uniform(0.4, 2))
            minimum = int(rng.integers(2, 8))
            result = cluster(points, epsilon, minimum)
            distance = np.sqrt(
                ((points[:, None, :] - points[None, :, :]) ** 2).sum(axis=2)
            )
            neighbors = distance <= epsilon
            core = neighbors.sum(axis=1) >= minimum
            self.assertEqual(core.tolist(), result["core"])
            self.assertEqual(neighbors.sum(axis=1).tolist(), result["neighbor_counts"])
            for i in range(40):
                if core[i]:
                    for j in np.flatnonzero(neighbors[i] & core):
                        self.assertEqual(result["labels"][i], result["labels"][j])


class StageReceiptTests(unittest.TestCase):
    def test_empty_subset_and_wrong_stage_inventory_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "counts.npz").write_bytes(b"count fixture")
            (out / "source.json").write_bytes(b"{}")
            parent = Stage("source", {}, {})
            parent.complete(out, ["counts.npz", "source.json"])
            original = json.loads((out / "stage.json").read_text(encoding="utf-8"))
            for change in [
                {"outputs": {}},
                {"outputs": {"counts.npz": original["outputs"]["counts.npz"]}},
                {"stage": "qc"},
            ]:
                write_json(out / "stage.json", {**original, **change})
                with self.assertRaisesRegex(
                    ValueError, "identity or artifact inventory"
                ):
                    Stage("qc", {"source": out}, {})

    def test_method_drift_rejects_completion(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "counts.npz").write_bytes(b"owned")
            (out / "source.json").write_bytes(b"{}")
            with patch(
                "garden.stages.implementation", side_effect=[{"a": "old"}, {"a": "new"}]
            ):
                stage = Stage("source", {}, {})
                with self.assertRaisesRegex(ValueError, "implementation changed"):
                    stage.complete(out, ["counts.npz", "source.json"])
            self.assertFalse((out / "stage.json").exists())

    def test_parent_mutation_mixed_method_and_settings_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "counts.npz").write_bytes(b"original")
            parent = Stage("source", {}, {})
            (out / "source.json").write_bytes(b"{}")
            parent.complete(out, ["counts.npz", "source.json"])
            stage = Stage("qc", {"source": out}, {"threshold": 2})
            (out / "counts.npz").write_bytes(b"mutated")
            with self.assertRaisesRegex(ValueError, "artifact changed"):
                stage.check()
            with self.assertRaisesRegex(ValueError, "integrity failure"):
                Stage("qc", {"source": out}, {})
            (out / "counts.npz").write_bytes(b"original")
            with self.assertRaisesRegex(ValueError, "settings differ"):
                stage.require_settings("source", {"unexpected": 1})
            receipt = json.loads((out / "stage.json").read_text(encoding="utf-8"))
            receipt["implementation"] = {"fake": "hash"}
            write_json(out / "stage.json", receipt)
            with self.assertRaisesRegex(ValueError, "method identity"):
                Stage("qc", {"source": out}, {})


if __name__ == "__main__":
    unittest.main()
