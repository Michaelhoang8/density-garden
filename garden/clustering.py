"""Core-component DBSCAN with explicit ambiguous-border ownership."""

from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree


def cluster(points: np.ndarray, epsilon: float, min_points: int) -> dict:
    values = np.array(points, dtype=np.float64, copy=True)
    if (
        values.ndim != 2
        or not 1 <= len(values) <= 4000
        or not 1 <= values.shape[1] <= 30
        or not np.isfinite(values).all()
    ):
        raise ValueError("Expected a finite bounded feature matrix")
    if (
        not np.isfinite(epsilon)
        or epsilon <= 0
        or type(min_points) is not int
        or not 1 <= min_points <= 100
    ):
        raise ValueError("Invalid DBSCAN radius or minimum points")
    tree = cKDTree(values)
    neighborhoods = tree.query_ball_point(
        values, epsilon, p=2, eps=0.0, workers=1, return_sorted=True
    )
    core = np.array([len(row) >= min_points for row in neighborhoods])
    parent = np.arange(len(values))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = int(parent[i])
        return i

    for i, neighbors in enumerate(neighborhoods):
        if core[i]:
            for j in neighbors:
                if core[j]:
                    a, b = root(i), root(j)
                    parent[max(a, b)] = min(a, b)
    components = sorted({root(i) for i in np.flatnonzero(core)})
    labels_by_root = {index: rank for rank, index in enumerate(components)}
    labels = np.full(len(values), -1, dtype=np.int32)
    candidates = []
    for i, neighbors in enumerate(neighborhoods):
        options = sorted({labels_by_root[root(j)] for j in neighbors if core[j]})
        candidates.append(options)
        if options:
            labels[i] = options[0]
    kth = tree.query(values, k=min(min_points, len(values)), workers=1)[0]
    kth = kth[:, -1] if kth.ndim == 2 else kth
    return {
        "labels": labels.tolist(),
        "core": core.tolist(),
        "neighbor_counts": [len(row) for row in neighborhoods],
        "candidate_clusters": candidates,
        "k_distances": kth.tolist()
        if min_points <= len(values)
        else [None] * len(values),
        "clusters": len(components),
        "noise": int(np.count_nonzero(labels < 0)),
        "core_count": int(core.sum()),
        "border_count": int(np.count_nonzero((labels >= 0) & ~core)),
        "ambiguous_border_count": sum(
            not core[i] and len(row) > 1 for i, row in enumerate(candidates)
        ),
        "cluster_sizes": [
            int(np.count_nonzero(labels == i)) for i in range(len(components))
        ],
        "epsilon": epsilon,
        "min_points": min_points,
        "space": f"First {values.shape[1]} unwhitened principal-component scores; Euclidean radius includes self",
        "border_policy": "Core-only connected components ordered by first accepted source barcode row. An ambiguous border joins the lowest component ID; all candidate memberships are retained. Borders never connect core components.",
    }
