"""Download the exact official standalone Nextflow distribution into ignored tools."""

import hashlib
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
URL = "https://github.com/nextflow-io/nextflow/releases/download/v26.10.0/nextflow-26.10.0-dist"
SHA = "c6e54be98b86b67d9f4fe994c2d87748d2de3c70bbcac2e594dd9ccdc78fb72b"


def main():
    target = ROOT / ".runtime/tools/nextflow"
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == SHA:
        print("Verified existing Nextflow 26.10.0 distribution")
        return
    with urlopen(
        Request(URL, headers={"User-Agent": "DensityGarden/2.0"}), timeout=90
    ) as response:
        raw = response.read(50_000_001)
    if len(raw) != 49084616 or hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("Nextflow distribution integrity failure")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    target.chmod(0o755)
    print("Verified official Nextflow 26.10.0 distribution")


if __name__ == "__main__":
    main()
