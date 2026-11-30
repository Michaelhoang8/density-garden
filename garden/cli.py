"""Executable stages shared by local CLI and the real Nextflow pipeline."""

from __future__ import annotations

import argparse
import json
import os
import platform
import time
import threading
from pathlib import Path

import numpy as np
import scipy
import sklearn
from scipy.sparse import load_npz, save_npz
from threadpoolctl import threadpool_limits

from garden import analysis
from garden.clustering import cluster
from garden.contract import (
    DEFAULT,
    canonical,
    decode,
    digest,
    settings,
    write_json,
)
from garden.source import load_source
from garden.stages import Stage


def watch_parent() -> None:
    """Internal service mode: EOF on its private stdin pipe terminates this child."""

    def watch():
        try:
            while os.read(0, 1):
                pass
        finally:
            os._exit(74)

    threading.Thread(target=watch, name="service-parent-lease", daemon=True).start()


def source_stage(output: Path, archive: Path | None = None) -> None:
    stage = Stage("source", {}, {})
    counts, genes, barcodes, provenance = load_source(archive)
    output.mkdir(parents=True, exist_ok=True)
    save_npz(output / "counts.npz", counts)
    write_json(
        output / "source.json",
        {"genes": genes, "barcodes": barcodes, "provenance": provenance},
    )
    stage.complete(output, ["counts.npz", "source.json"])


def qc_stage(source: Path, output: Path, config: dict) -> None:
    stage = Stage(
        "qc",
        {"source": source},
        {key: config[key] for key in ["min_genes", "max_genes", "max_mito_percent"]},
    )
    payload = decode((source / "source.json").read_bytes())
    counts = load_npz(source / "counts.npz")
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "qc.json", analysis.quality(counts, payload["genes"], config))
    stage.complete(output, ["qc.json"])


def feature_stage(source: Path, qc: Path, output: Path, config: dict) -> None:
    stage = Stage(
        "features",
        {"source": source, "qc": qc},
        {"variable_genes": config["variable_genes"]},
    )
    stage.require_parent("qc", "source")
    payload = decode((source / "source.json").read_bytes())
    quality = decode((qc / "qc.json").read_bytes())
    matrix, summary = analysis.features(
        load_npz(source / "counts.npz"),
        payload["genes"],
        quality,
        config["variable_genes"],
    )
    output.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(output / "features.npz", matrix=matrix)
    write_json(output / "features.json", summary)
    stage.complete(output, ["features.npz", "features.json"])


def pca_stage(features: Path, output: Path, config: dict) -> None:
    stage = Stage("pca", {"features": features}, {"components": config["components"]})
    with np.load(features / "features.npz", allow_pickle=False) as arrays:
        matrix = arrays["matrix"]
    with threadpool_limits(limits=2):
        scores, loadings, summary = analysis.pca(matrix, config["components"])
    output.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(output / "pca.npz", scores=scores, loadings=loadings)
    write_json(output / "pca.json", summary)
    stage.complete(output, ["pca.npz", "pca.json"])


def display_stage(pca: Path, output: Path) -> None:
    stage = Stage(
        "display", {"pca": pca}, {"seed": 743, "perplexity": 30, "iterations": 750}
    )
    with np.load(pca / "pca.npz", allow_pickle=False) as arrays:
        points, summary = analysis.embedding(arrays["scores"])
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "display.json", {"points": points.tolist(), "summary": summary})
    stage.complete(output, ["display.json"])


def finish_stage(
    source: Path,
    qc: Path,
    features: Path,
    pca: Path,
    display: Path,
    output: Path,
    config: dict,
) -> None:
    stage = Stage(
        "finish",
        {
            "source": source,
            "qc": qc,
            "features": features,
            "pca": pca,
            "display": display,
        },
        config,
    )
    stage.require_settings(
        "qc",
        {key: config[key] for key in ["min_genes", "max_genes", "max_mito_percent"]},
    )
    stage.require_settings("features", {"variable_genes": config["variable_genes"]})
    stage.require_settings("pca", {"components": config["components"]})
    stage.require_settings(
        "display", {"seed": 743, "perplexity": 30, "iterations": 750}
    )
    for child, parent in [
        ("qc", "source"),
        ("features", "source"),
        ("features", "qc"),
        ("pca", "features"),
        ("display", "pca"),
    ]:
        stage.require_parent(child, parent)
    payload = decode((source / "source.json").read_bytes())
    quality = decode((qc / "qc.json").read_bytes())
    feature_info = decode((features / "features.json").read_bytes())
    pc_info = decode((pca / "pca.json").read_bytes())
    display_info = decode((display / "display.json").read_bytes())
    with np.load(pca / "pca.npz", allow_pickle=False) as arrays:
        scores = arrays["scores"]
        loadings = arrays["loadings"]
    clustering = cluster(scores, config["epsilon"], config["min_points"])
    sensitivity = []
    for multiplier in [0.7, 0.85, 1.0, 1.15, 1.3]:
        radius = round(config["epsilon"] * multiplier, 6)
        answer = cluster(scores, radius, config["min_points"])
        sensitivity.append(
            {
                key: answer[key]
                for key in [
                    "epsilon",
                    "clusters",
                    "noise",
                    "core_count",
                    "ambiguous_border_count",
                ]
            }
        )
    hashes = stage.method
    identity = {
        "source": payload["provenance"]["archive_sha256"],
        "settings": config,
        "implementation": hashes,
    }
    run_id = digest(canonical(identity))
    study = {
        "schema": 2,
        "run_id": run_id,
        "settings": config,
        "source": payload["provenance"],
        "implementation": hashes,
        "stage_chain": stage.receipts,
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "scikit_learn": sklearn.__version__,
            "platform": platform.platform(),
            "threads": 2,
        },
        "barcodes": payload["barcodes"],
        "qc": quality,
        "features": feature_info,
        "selected_genes": [
            payload["genes"][i] for i in feature_info["selected_gene_indices"]
        ],
        "pca": pc_info,
        "pca_scores": scores.tolist(),
        "pca_loadings": loadings.tolist(),
        "display": display_info,
        "clustering": clustering,
        "sensitivity": sensitivity,
        "limits": [
            "One historical donor, no donor-level replication or cell-type ground truth.",
            "QC thresholds and feature selection are declared exploration settings, not a clinical standard.",
            "Clusters are density components in PCA space, not biological annotations.",
            "t-SNE is display-only; visual gaps and cluster areas are not biological measurements.",
            "No differential-expression significance tests are performed on clusters discovered from the same data.",
        ],
    }
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "study.json", study)
    np.savez_compressed(output / "loadings.npz", loadings=loadings)
    stage.check()
    write_json(
        output / "manifest.json",
        {
            "schema": 1,
            "run_id": run_id,
            "files": {
                name: {
                    "sha256": digest((output / name).read_bytes()),
                    "bytes": (output / name).stat().st_size,
                }
                for name in ["study.json", "loadings.npz"]
            },
        },
    )


def run(output: Path, config: dict, scratch: Path) -> None:
    phases = ["source", "qc", "features", "pca", "display", "finish"]
    directories = {name: scratch / name for name in phases}
    steps = [
        lambda: source_stage(directories["source"]),
        lambda: qc_stage(directories["source"], directories["qc"], config),
        lambda: feature_stage(
            directories["source"], directories["qc"], directories["features"], config
        ),
        lambda: pca_stage(directories["features"], directories["pca"], config),
        lambda: display_stage(directories["pca"], directories["display"]),
        lambda: finish_stage(
            directories["source"],
            directories["qc"],
            directories["features"],
            directories["pca"],
            directories["display"],
            output,
            config,
        ),
    ]
    timings = []
    for name, step in zip(phases, steps, strict=True):
        print(json.dumps({"phase": name, "state": "running"}), flush=True)
        start = time.perf_counter()
        step()
        timings.append({"phase": name, "seconds": time.perf_counter() - start})
    write_json(output / "timings.json", timings)
    print(json.dumps({"phase": "complete", "state": "complete"}), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage", choices=["run", "source", "qc", "features", "pca", "display", "finish"]
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--scratch", type=Path)
    parser.add_argument("--owned-parent", action="store_true", help=argparse.SUPPRESS)
    for name in ["source", "qc", "features", "pca", "display", "archive"]:
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    if args.owned_parent:
        watch_parent()
    supplied = decode(args.config.read_bytes()) if args.config else {}
    if not isinstance(supplied, dict):
        raise ValueError("Configuration must be an object")
    config = settings({**DEFAULT, **supplied})
    if args.stage == "run":
        run(
            args.output,
            config,
            args.scratch or args.output.parent / (args.output.name + "-scratch"),
        )
    elif args.stage == "source":
        source_stage(args.output, args.archive)
    elif args.stage == "qc":
        qc_stage(args.source, args.output, config)
    elif args.stage == "features":
        feature_stage(args.source, args.qc, args.output, config)
    elif args.stage == "pca":
        pca_stage(args.features, args.output, config)
    elif args.stage == "display":
        display_stage(args.pca, args.output)
    else:
        finish_stage(
            args.source,
            args.qc,
            args.features,
            args.pca,
            args.display,
            args.output,
            config,
        )


if __name__ == "__main__":
    main()
