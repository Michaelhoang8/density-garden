"""Declared QC, normalization, feature selection and full-SVD PCA."""

from __future__ import annotations

import numpy as np
from scipy.sparse import csc_matrix
from sklearn.manifold import TSNE, trustworthiness
from threadpoolctl import threadpool_limits


def quality(counts: csc_matrix, genes: list[dict], config: dict) -> dict:
    totals = np.asarray(counts.sum(axis=0, dtype=np.int64)).ravel()
    detected = np.diff(counts.indptr)
    mitochondrial = np.array([g["symbol"].startswith("MT-") for g in genes])
    mito_counts = np.asarray(counts[mitochondrial].sum(axis=0, dtype=np.int64)).ravel()
    mito = np.divide(
        mito_counts * 100.0, totals, out=np.zeros(len(totals)), where=totals != 0
    )
    reasons = []
    for total, number, percent in zip(totals, detected, mito, strict=True):
        flags = []
        if total == 0:
            flags.append("zero_umis")
        if number < config["min_genes"]:
            flags.append("few_genes")
        if number > config["max_genes"]:
            flags.append("many_genes")
        if percent > config["max_mito_percent"]:
            flags.append("mitochondrial_fraction")
        reasons.append(flags)
    accepted = np.array(
        [i for i, flags in enumerate(reasons) if not flags], dtype=np.int32
    )
    if len(accepted) < 100:
        raise ValueError(
            "Fewer than 100 barcodes pass these QC settings; analysis was not published"
        )
    return {
        "total_umis": totals.tolist(),
        "detected_genes": detected.tolist(),
        "mitochondrial_umis": mito_counts.tolist(),
        "mitochondrial_percent": mito.tolist(),
        "mitochondrial_gene_indices": np.flatnonzero(mitochondrial).tolist(),
        "accepted": accepted.tolist(),
        "exclusion_reasons": reasons,
        "excluded": len(totals) - len(accepted),
        "exclusion_counts": {
            flag: sum(flag in r for r in reasons)
            for flag in [
                "zero_umis",
                "few_genes",
                "many_genes",
                "mitochondrial_fraction",
            ]
        },
    }


def features(
    counts: csc_matrix, genes: list[dict], qc: dict, number: int
) -> tuple[np.ndarray, dict]:
    indices = np.asarray(qc["accepted"], dtype=np.int32)
    values = counts[:, indices].T.tocsr().astype(np.float64)
    totals = np.asarray(qc["total_umis"], dtype=np.float64)[indices]
    values.data *= np.repeat(10000.0 / totals, np.diff(values.indptr))
    np.log1p(values.data, out=values.data)
    n = len(indices)
    mean = np.asarray(values.mean(axis=0)).ravel()
    squared = values.copy()
    squared.data **= 2
    variance = np.maximum(
        0.0, (np.asarray(squared.sum(axis=0)).ravel() - n * mean**2) / (n - 1)
    )
    detected = np.asarray((values > 0).sum(axis=0)).ravel()
    eligible = [
        i
        for i, gene in enumerate(genes)
        if detected[i] >= 3 and variance[i] > 0 and not gene["symbol"].startswith("MT-")
    ]
    selected = sorted(eligible, key=lambda i: (-variance[i], i))[:number]
    if len(selected) != number:
        raise ValueError("Too few eligible non-mitochondrial variable genes")
    matrix = values[:, selected].toarray()
    gene_mean = mean[selected]
    gene_sd = np.sqrt(variance[selected])
    matrix = (matrix - gene_mean) / gene_sd
    clipped = int(np.count_nonzero((matrix < -10.0) | (matrix > 10.0)))
    np.clip(matrix, -10, 10, out=matrix)
    clip_mean = matrix.mean(axis=0)
    matrix -= clip_mean
    return matrix, {
        "selected_gene_indices": selected,
        "eligible_genes": len(eligible),
        "log_mean": gene_mean.tolist(),
        "log_sample_variance": variance[selected].tolist(),
        "clipped_values": clipped,
        "post_clip_mean": clip_mean.tolist(),
        "selection": "Top sample variance of log1p(10000 * UMI / all-gene library total); at least 3 accepted cells detected; MT- symbols excluded; ties use original gene row. This is an authored variance ranking, not Scanpy's HVG method.",
        "scaling": "Selected columns are centered and divided by sample SD (ddof=1), clipped to [-10,10], then centered again before PCA.",
    }


def pca(matrix: np.ndarray, components: int) -> tuple[np.ndarray, np.ndarray, dict]:
    if components >= min(matrix.shape):
        raise ValueError("PCA components must be below both matrix dimensions")
    with threadpool_limits(limits=2):
        _, singular, loadings = np.linalg.svd(matrix, full_matrices=False)
    vectors = loadings[:components].copy()
    for row in vectors:
        if row[np.argmax(np.abs(row))] < 0:
            row *= -1
    scores = matrix @ vectors.T
    eigenvalues = singular**2 / (len(matrix) - 1)
    return (
        scores,
        vectors,
        {
            "solver": "NumPy full SVD; deterministic largest-loading-positive sign convention",
            "components": components,
            "whitened": False,
            "singular_values": singular[:components].tolist(),
            "explained_variance": eigenvalues[:components].tolist(),
            "explained_variance_ratio": (
                eigenvalues[:components] / eigenvalues.sum()
            ).tolist(),
            "total_variance": float(eigenvalues.sum()),
            "orthogonality_max_error": float(
                np.max(np.abs(vectors @ vectors.T - np.eye(components)))
            ),
            "center_max_error": float(np.max(np.abs(scores.mean(axis=0)))),
        },
    )


def embedding(scores: np.ndarray) -> tuple[np.ndarray, dict]:
    with threadpool_limits(limits=2):
        model = TSNE(
            n_components=2,
            perplexity=30.0,
            early_exaggeration=12.0,
            learning_rate="auto",
            max_iter=750,
            init="pca",
            method="barnes_hut",
            angle=0.5,
            random_state=743,
            n_jobs=1,
        )
        points = model.fit_transform(scores)
        trust = trustworthiness(scores, points, n_neighbors=15)
    return points.astype(np.float64), {
        "method": "scikit-learn t-SNE; visualization only",
        "seed": 743,
        "perplexity": 30,
        "iterations": 750,
        "initialization": "PCA",
        "learning_rate": float(model.learning_rate_),
        "kl_divergence": float(model.kl_divergence_),
        "trustworthiness_k15": float(trust),
        "scope": "Neighborhood preservation diagnostic on the same cells, not biological validation. Distances, areas and gaps in this display are not used for clustering or gene-expression calculations.",
    }


def expression(
    counts: csc_matrix, gene_index: int, totals: list[int], accepted: list[int]
) -> dict:
    raw = counts.getrow(gene_index).toarray().ravel().astype(np.int64)
    normalized = np.divide(
        10000.0 * raw, totals, out=np.zeros(len(totals)), where=np.asarray(totals) != 0
    )
    logged = np.log1p(normalized)
    kept = raw[np.asarray(accepted)]
    return {
        "raw_umis": raw.tolist(),
        "log_normalized": logged.tolist(),
        "detected_accepted": int(np.count_nonzero(kept)),
        "accepted": len(accepted),
    }
