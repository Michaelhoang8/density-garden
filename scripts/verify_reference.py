"""Independent raw MatrixMarket / covariance-eigenvector / graph reconciliation.

This verifier does not import garden modules or reuse their numerical helpers.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import tarfile
from pathlib import Path

import numpy as np
import scipy
from scipy import linalg, sparse
from scipy.io import mmread
from scipy.sparse.csgraph import connected_components
from scipy.spatial.distance import cdist
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]


def close(a, b, tolerance=1e-10, name="quantity") -> float:
    x, y = np.asarray(a), np.asarray(b)
    assert x.shape == y.shape and np.isfinite(x).all() and np.isfinite(y).all(), name
    delta = float(np.max(np.abs(x - y), initial=0))
    assert delta <= tolerance, (name, delta, tolerance)
    return delta


def verify(study_path: Path, cohort_path: Path | None = None) -> dict:
    study = json.loads(study_path.read_text(encoding="utf-8"))
    source = ROOT / "sources/pbmc3k"
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    archive = (source / manifest["archive"]["file"]).read_bytes()
    archive_hash = hashlib.sha256(archive).hexdigest()
    assert (
        archive_hash
        == manifest["archive"]["sha256"]
        == study["source"]["archive_sha256"]
    )
    expected_files = sorted(
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / "garden").glob("*.py")
        if p.name not in {"service.py", "server.py"}
    ) + ["requirements.txt"]
    assert set(study["implementation"]) == set(expected_files), (
        "Incomplete implementation inventory"
    )
    for name, expected in study["implementation"].items():
        assert (
            hashlib.sha256(
                (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
            ).hexdigest()
            == expected
        ), name
    identity = {
        "source": archive_hash,
        "settings": study["settings"],
        "implementation": study["implementation"],
    }
    encoded = json.dumps(
        identity,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode()
    assert hashlib.sha256(encoded).hexdigest() == study["run_id"]
    chain = study["stage_chain"]
    assert set(chain) == {"source", "qc", "features", "pca", "display"}
    receipt_hashes = {}
    for name, receipt in chain.items():
        assert receipt["schema"] == 2 and receipt["stage"] == name
        assert receipt["implementation"] == study["implementation"]
        receipt_hashes[name] = hashlib.sha256(
            (
                json.dumps(
                    receipt,
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                    allow_nan=False,
                )
            ).encode()
        ).hexdigest()
    for child, parent in [
        ("qc", "source"),
        ("features", "source"),
        ("features", "qc"),
        ("pca", "features"),
        ("display", "pca"),
    ]:
        assert chain[child]["parents"][parent] == receipt_hashes[parent], (
            "Mixed stage chain"
        )
    for name, keys in [
        ("qc", ["min_genes", "max_genes", "max_mito_percent"]),
        ("features", ["variable_genes"]),
        ("pca", ["components"]),
    ]:
        assert chain[name]["settings"] == {key: study["settings"][key] for key in keys}
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        files = {
            member.name: tar.extractfile(member).read()
            for member in tar
            if member.isfile()
        }
    for name, value in files.items():
        assert (
            hashlib.sha256(value).hexdigest() == study["source"]["member_sha256"][name]
        )
    prefix = "filtered_gene_bc_matrices/hg19/"
    counts = mmread(io.BytesIO(files[prefix + "matrix.mtx"])).tocsc()
    assert counts.shape == (32738, 2700) and counts.nnz == 2286884
    assert (
        np.isfinite(counts.data).all()
        and np.all(counts.data == np.rint(counts.data))
        and counts.data.min() > 0
    )
    counts = counts.astype(np.int64)
    genes = [
        line.split("\t") for line in files[prefix + "genes.tsv"].decode().splitlines()
    ]
    barcodes = files[prefix + "barcodes.tsv"].decode().splitlines()
    assert barcodes == study["barcodes"] and len(set(barcodes)) == 2700
    totals = np.asarray(counts.sum(axis=0)).ravel()
    detected = np.asarray((counts > 0).sum(axis=0)).ravel()
    mitochondrial = [
        i for i, (_, symbol) in enumerate(genes) if symbol.startswith("MT-")
    ]
    mito_counts = np.asarray(counts[mitochondrial].sum(axis=0)).ravel()
    mito = mito_counts / totals * 100.0
    config, qc = study["settings"], study["qc"]
    assert int(totals.sum()) == study["source"]["total_umis"]
    assert mitochondrial == qc["mitochondrial_gene_indices"]
    close(totals, qc["total_umis"], 0, "library totals")
    close(detected, qc["detected_genes"], 0, "detected genes")
    close(mito_counts, qc["mitochondrial_umis"], 0, "mitochondrial counts")
    close(mito, qc["mitochondrial_percent"], 1e-12, "mitochondrial percentages")
    reasons = [
        [
            label
            for condition, label in [
                (totals[i] == 0, "zero_umis"),
                (detected[i] < config["min_genes"], "few_genes"),
                (detected[i] > config["max_genes"], "many_genes"),
                (mito[i] > config["max_mito_percent"], "mitochondrial_fraction"),
            ]
            if condition
        ]
        for i in range(2700)
    ]
    kept = [i for i, flags in enumerate(reasons) if not flags]
    assert kept == qc["accepted"] and reasons == qc["exclusion_reasons"]
    assert qc["excluded"] == 2700 - len(kept)
    assert qc["exclusion_counts"] == {
        key: sum(key in row for row in reasons) for key in qc["exclusion_counts"]
    }
    normalized = counts[:, kept].astype(float)
    normalized.data = np.log1p(
        normalized.data * np.repeat(10000.0 / totals[kept], np.diff(normalized.indptr))
    )
    rows = normalized.tocsr()
    n = len(kept)
    means = np.array(
        [
            math.fsum(rows.data[rows.indptr[i] : rows.indptr[i + 1]]) / n
            for i in range(rows.shape[0])
        ]
    )
    variances = np.array(
        [
            (
                math.fsum(
                    float(v) ** 2
                    for v in rows.data[rows.indptr[i] : rows.indptr[i + 1]]
                )
                - n * means[i] ** 2
            )
            / (n - 1)
            for i in range(rows.shape[0])
        ]
    )
    eligible = [
        i
        for i in range(len(genes))
        if rows.indptr[i + 1] - rows.indptr[i] >= 3
        and variances[i] > 0
        and not genes[i][1].startswith("MT-")
    ]
    chosen = sorted(eligible, key=lambda i: (-variances[i], i))[
        : config["variable_genes"]
    ]
    assert chosen == study["features"]["selected_gene_indices"]
    assert study["selected_genes"] == [
        {"id": genes[i][0], "symbol": genes[i][1]} for i in chosen
    ]
    errors = {
        "selected_log_means": close(
            means[chosen], study["features"]["log_mean"], 1e-11
        ),
        "selected_sample_variances": close(
            variances[chosen], study["features"]["log_sample_variance"], 1e-10
        ),
    }
    x = rows[chosen].toarray().T
    x = (x - means[chosen]) / np.sqrt(variances[chosen])
    assert (
        int(np.count_nonzero((x < -10) | (x > 10)))
        == study["features"]["clipped_values"]
    )
    np.clip(x, -10, 10, out=x)
    close(x.mean(axis=0), study["features"]["post_clip_mean"], 1e-11)
    x -= x.mean(axis=0)
    with threadpool_limits(limits=2):
        covariance = x.T @ x / (n - 1)
        vals, vecs = linalg.eigh(
            covariance,
            subset_by_index=[len(chosen) - config["components"], len(chosen) - 1],
            driver="evr",
        )
    order = np.argsort(vals)[::-1]
    vals, vecs = vals[order], vecs[:, order]
    loadings = np.asarray(study["pca_loadings"])
    scores = np.asarray(study["pca_scores"])
    errors["pca_eigenvalues"] = close(vals, study["pca"]["explained_variance"], 1e-8)
    errors["pca_subspace"] = close(
        np.abs(loadings @ vecs), np.eye(config["components"]), 1e-8
    )
    errors["scores_from_loadings"] = close(x @ loadings.T, scores, 1e-8)
    errors["explained_ratios"] = close(
        vals / np.trace(covariance), study["pca"]["explained_variance_ratio"], 1e-9
    )
    distance = cdist(scores, scores, metric="euclidean")
    adjacency = distance <= config["epsilon"]
    neighbors = adjacency.sum(axis=1)
    core = neighbors >= config["min_points"]
    core_indices = np.flatnonzero(core)
    component_count, raw_labels = connected_components(
        sparse.csr_matrix(adjacency[np.ix_(core, core)]), directed=False
    )
    first = sorted(
        (int(core_indices[raw_labels == label].min()), label)
        for label in range(component_count)
    )
    mapping = {label: new for new, (_, label) in enumerate(first)}
    core_labels = {
        int(i): mapping[int(raw_labels[j])] for j, i in enumerate(core_indices)
    }
    candidates = [
        sorted({core_labels[int(j)] for j in np.flatnonzero(adjacency[i] & core)})
        for i in range(n)
    ]
    labels = [options[0] if options else -1 for options in candidates]
    cluster = study["clustering"]
    assert labels == cluster["labels"] and candidates == cluster["candidate_clusters"]
    assert (
        core.tolist() == cluster["core"]
        and neighbors.tolist() == cluster["neighbor_counts"]
    )
    assert (
        component_count == cluster["clusters"] and labels.count(-1) == cluster["noise"]
    )
    assert cluster["cluster_sizes"] == [labels.count(i) for i in range(component_count)]
    errors["k_distance"] = close(
        np.partition(distance, config["min_points"] - 1, axis=1)[
            :, config["min_points"] - 1
        ],
        cluster["k_distances"],
        1e-10,
    )
    projection = np.asarray(study["display"]["points"])
    assert projection.shape == (n, 2) and np.isfinite(projection).all()
    embedded = cdist(projection, projection)
    np.fill_diagonal(embedded, np.inf)
    nearest = np.argsort(embedded, axis=1, kind="stable")[:, :15]
    np.fill_diagonal(distance, np.inf)
    order = np.argsort(distance, axis=1, kind="stable")
    ranks = np.empty_like(order)
    ranks[np.arange(n)[:, None], order] = np.arange(1, n + 1)
    penalty = np.maximum(0, ranks[np.arange(n)[:, None], nearest] - 15).sum()
    trust = 1 - 2 * int(penalty) / (n * 15 * (2 * n - 3 * 15 - 1))
    errors["trustworthiness"] = close(
        trust, study["display"]["summary"]["trustworthiness_k15"], 1e-12
    )
    cohort = None
    if cohort_path:
        csv_rows = list(
            csv.DictReader(io.StringIO(cohort_path.read_text(encoding="utf-8")))
        )
        source_indices = []
        positions = {source: i for i, source in enumerate(kept)}
        gene_ids = {gene[0]: i for i, gene in enumerate(genes)}
        for row in csv_rows:
            i = int(row["source_row_1based"]) - 1
            assert 0 <= i < 2700 and row["barcode"] == barcodes[i]
            assert row["run_id"] == study["run_id"]
            g = gene_ids[row["gene_id"]]
            assert row["gene_symbol"] == genes[g][1]
            raw_count = int(counts[g, i])
            assert int(row["gene_umis"]) == raw_count
            close(
                float(row["gene_log1p_per_10000"]),
                math.log1p(raw_count * 10000.0 / totals[i]),
                1e-12,
            )
            assert row["qc_pass"] == str(i in positions)
            assert row["exclusion_reasons"] == ";".join(reasons[i])
            assert (
                int(row["total_umis"]) == totals[i]
                and int(row["detected_genes"]) == detected[i]
            )
            close(float(row["mitochondrial_percent"]), mito[i], 1e-12)
            assert row["cluster"] == (
                str(labels[positions[i]]) if i in positions else ""
            )
            assert row["core"] == (
                str(bool(core[positions[i]])) if i in positions else ""
            )
            source_indices.append(i)
        assert source_indices == sorted(set(source_indices))
        cohort = {
            "rows": len(csv_rows),
            "sha256": hashlib.sha256(cohort_path.read_bytes()).hexdigest(),
            "source_indices_zero_based": source_indices,
        }
    return {
        "source_sha256": archive_hash,
        "study_sha256": hashlib.sha256(study_path.read_bytes()).hexdigest(),
        "run_id": study["run_id"],
        "source_genes": 32738,
        "source_barcodes": 2700,
        "nonzeros": 2286884,
        "total_umis": int(totals.sum()),
        "retained_barcodes": n,
        "excluded_barcodes": 2700 - n,
        "selected_genes": len(chosen),
        "pca_components": config["components"],
        "cluster_sizes": cluster["cluster_sizes"],
        "noise": cluster["noise"],
        "trustworthiness_k15": trust,
        "cohort_csv": cohort,
        "max_absolute_errors": errors,
        "independence": "No garden imports: SciPy MatrixMarket reader, per-gene math.fsum moments, covariance eigendecomposition, dense pairwise distances and graph connected components; direct rank trustworthiness. t-SNE optimizer itself is not independently reimplemented.",
        "versions": {"numpy": np.__version__, "scipy": scipy.__version__},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "study", type=Path, nargs="?", default=ROOT / "studies/baseline/study.json"
    )
    parser.add_argument("--csv", type=Path)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "evidence/independent-reconciliation.json"
    )
    args = parser.parse_args()
    result = verify(args.study, args.csv)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
