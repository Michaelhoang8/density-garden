"""Integrity checks for locally produced, immutable study receipts."""

from __future__ import annotations

import io
import re
from pathlib import Path

import numpy as np

from garden.contract import canonical, decode, digest, implementation, settings


def load_study(directory: Path, source_sha: str, current: bool = True) -> dict:
    try:
        return _load_study(directory, source_sha, current)
    except (
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        OverflowError,
        RecursionError,
    ) as error:
        raise ValueError("Malformed study artifact structure") from error


def _load_study(directory: Path, source_sha: str, current: bool) -> dict:
    manifest = decode((directory / "manifest.json").read_bytes())
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema") != 1
        or not isinstance(manifest.get("files"), dict)
        or set(manifest.get("files", {})) != {"study.json", "loadings.npz"}
    ):
        raise ValueError("Invalid study manifest")
    contents = {}
    for name, expected in manifest["files"].items():
        if (
            not isinstance(expected, dict)
            or set(expected) != {"sha256", "bytes"}
            or type(expected["bytes"]) is not int
            or not 0 < expected["bytes"] <= 8_000_000
            or not isinstance(expected["sha256"], str)
            or not re.fullmatch(r"[a-f0-9]{64}", expected["sha256"])
        ):
            raise ValueError("Malformed study file manifest")
        with (directory / name).open("rb") as stream:
            data = stream.read(8_000_001)
        if (
            len(data) > 8_000_000
            or len(data) != expected["bytes"]
            or digest(data) != expected["sha256"]
        ):
            raise ValueError("Study artifact integrity failure")
        contents[name] = data
    study = decode(contents["study.json"])
    config = settings(study["settings"])
    identity = {
        "source": source_sha,
        "settings": config,
        "implementation": study["implementation"],
    }
    if (
        study.get("schema") != 2
        or study["source"]["archive_sha256"] != source_sha
        or digest(canonical(identity)) != study["run_id"]
        or manifest["run_id"] != study["run_id"]
    ):
        raise ValueError("Study identity or source binding differs")
    if current and study["implementation"] != implementation():
        raise ValueError(
            "Study was produced by different analysis source; rebuild the baseline"
        )
    accepted = study["qc"]["accepted"]
    count = len(study["barcodes"])
    if (
        count != study["source"]["barcodes"]
        or len(set(study["barcodes"])) != count
        or accepted != sorted(set(accepted))
        or any(type(i) is not int or not 0 <= i < count for i in accepted)
    ):
        raise ValueError("Invalid barcode mapping")
    for field in [
        "total_umis",
        "detected_genes",
        "mitochondrial_umis",
        "mitochondrial_percent",
        "exclusion_reasons",
    ]:
        if len(study["qc"][field]) != count:
            raise ValueError("QC row count differs")
    for field in [
        "labels",
        "core",
        "neighbor_counts",
        "candidate_clusters",
        "k_distances",
    ]:
        if len(study["clustering"][field]) != len(accepted):
            raise ValueError("Cluster row count differs")
    scores = np.asarray(study["pca_scores"], dtype=np.float64)
    points = np.asarray(study["display"]["points"], dtype=np.float64)
    if (
        scores.shape != (len(accepted), config["components"])
        or points.shape != (len(accepted), 2)
        or not np.isfinite(scores).all()
        or not np.isfinite(points).all()
    ):
        raise ValueError("Invalid projection coordinates")
    with np.load(io.BytesIO(contents["loadings.npz"]), allow_pickle=False) as arrays:
        loadings = arrays["loadings"]
        if (
            loadings.shape != (config["components"], config["variable_genes"])
            or not np.isfinite(loadings).all()
        ):
            raise ValueError("Invalid PCA loadings")
        if not np.array_equal(loadings, np.asarray(study["pca_loadings"])):
            raise ValueError("JSON and binary PCA loadings disagree")
    return study
