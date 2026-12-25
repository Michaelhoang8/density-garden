"""Pick out what the garden page needs from the real blood sample. python -m blood.cells"""

import base64
import gzip
import json
from pathlib import Path

import numpy as np

from garden.source import load_source

ROOT = Path(__file__).resolve().parents[1]
# Genes people use to tell blood cells apart. The first five are on the seed packets.
GENES = "CD3D MS4A1 LYZ GNLY PPBP CD3E IL7R CD4 CD8A CD8B CD79A CD79B CD14 S100A8 S100A9 FCGR3A MS4A7 NKG7 GZMB PRF1 PF4 FCER1A CST3 HLA-DRA ACTB MALAT1".split()


def cells() -> dict:
    study = json.loads((ROOT / "studies/baseline/study.json").read_text())
    counts, genes, _, _ = load_source()
    keep = np.array(study["qc"]["accepted"])
    symbols = [gene["symbol"] for gene in genes]
    rows = counts.tocsr()
    copies = {}
    for name in GENES:
        if symbols.count(name) != 1:
            raise ValueError(f"{name} is not one gene in this source")
        row = np.asarray(rows[symbols.index(name)].todense()).ravel()[keep].astype(int)
        # Most cells have none, so store how many to skip, then the count.
        found, last, packed = np.flatnonzero(row), -1, []
        for cell in found:
            packed += [int(cell - last), int(row[cell])]
            last = cell
        copies[name] = packed
    points = np.array(study["display"]["points"])
    points = (points - points.min(0)) / np.ptp(points, axis=0).max()
    points[:, 1] = points[:, 1].max() - points[:, 1]  # up is up, as in the full app
    scores = np.round(np.array(study["pca_scores"]) * 100000).astype("<i4")
    return {
        "x": np.round(points[:, 0] * 2000).astype(int).tolist(),
        "y": np.round(points[:, 1] * 2000).astype(int).tolist(),
        "total": np.array(study["qc"]["total_umis"])[keep].tolist(),
        "genes": np.array(study["qc"]["detected_genes"])[keep].tolist(),
        "copies": copies,
        "scores": base64.b64encode(scores.tobytes()).decode(),
        "dimensions": scores.shape[1],
    }


def pack(data: dict) -> str:
    return base64.b64encode(
        gzip.compress(json.dumps(data, separators=(",", ":")).encode(), 9, mtime=0)
    ).decode()


if __name__ == "__main__":
    data = cells()
    print(len(data["x"]), "cells,", len(pack(data)) // 1024, "KB packed")
