"""Fetch the explicitly licensed, fixed 10x PBMC3k count archive."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
URL = "https://cf.10xgenomics.com/samples/cell-exp/1.1.0/pbmc3k/pbmc3k_filtered_gene_bc_matrices.tar.gz"
SHA = "847d6ebd9a1ec9a768f2be7e40ca42cbfe75ebeb6d76a4c24167041699dc28b5"


def fetch(url: str, limit: int) -> bytes:
    with urlopen(
        Request(url, headers={"User-Agent": "DensityGarden/2.0"}), timeout=60
    ) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Download exceeds declared limit")
    return data


def main() -> None:
    destination = ROOT / "sources/pbmc3k"
    destination.mkdir(parents=True, exist_ok=True)
    data = fetch(URL, 10_000_000)
    if hashlib.sha256(data).hexdigest() != SHA:
        raise ValueError("Publisher archive differs from the accepted source")
    license_bytes = fetch(
        "https://creativecommons.org/licenses/by/4.0/legalcode.txt", 100_000
    )
    (destination / "filtered-counts.tar.gz").write_bytes(data)
    (destination / "CC-BY-4.0.txt").write_bytes(license_bytes)
    manifest = {
        "schema": 1,
        "dataset": "3k PBMCs from a Healthy Donor",
        "publisher": "10x Genomics",
        "page": "https://www.10xgenomics.com/datasets/3-k-pbm-cs-from-a-healthy-donor-1-standard-1-1-0",
        "published": "2016-05-26",
        "cell_ranger": "1.1.0",
        "reference_folder": "hg19",
        "donors": 1,
        "publisher_cell_count": 2700,
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "license_sha256": hashlib.sha256(license_bytes).hexdigest(),
        "attribution": "3k PBMCs from a Healthy Donor, 10x Genomics, Cell Ranger 1.1.0, published 26 May 2016, CC BY 4.0. Project transformations and analysis settings are documented separately.",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "archive": {
            "file": "filtered-counts.tar.gz",
            "url": URL,
            "bytes": len(data),
            "sha256": SHA,
        },
        "expected_shape": [32738, 2700],
        "expected_nonzero_entries": 2286884,
        "units": "UMI counts, gene rows by cell-associated barcode columns; not read counts or transcript concentrations",
        "limits": "One healthy donor and a historical filtered count matrix, not raw droplets or FASTQ. No donor-level replication, disease inference, cell-type ground truth, or cell-calling evaluation is available.",
    }
    (destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps({"archive_bytes": len(data), "sha256": SHA}))


if __name__ == "__main__":
    main()
