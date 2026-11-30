# Run and reproduce

Python 3.13 and Node 24 are the tested host versions. Ordinary review is offline after installing the pinned Python requirements. The public count archive and accepted baseline are committed; no 10x account or API key is required.

```sh
python -m venv .runtime/venv
# Windows:
.runtime/venv/Scripts/python.exe -m pip install -r requirements.txt
.runtime/venv/Scripts/python.exe serve.py --port 8917
# Linux/macOS equivalents:
.runtime/venv/bin/python -m pip install -r requirements.txt
.runtime/venv/bin/python serve.py --port 8917
```

Open `http://127.0.0.1:8917`. The default canvas shows t-SNE; choose PCA or QC for different coordinate systems. Use **Analysis & cell details** to open settings, or click a point to open its original barcode trace. Gene search resolves symbols to Ensembl IDs. Select a cluster, drag a rectangular area, select a QC reason, or enter a barcode. The cohort CSV includes both retained and excluded source rows when selected.

CSV rows are sorted by original barcode order. `source_row_1based` is one-based; JSON source indices and CSV cluster IDs are zero-based. Thus the UI's **Cluster 2** exports `cluster=1`. Noise is `-1`; a QC-excluded row has blank cluster/core fields. Each row binds the accepted request ID, original barcode, QC metrics and reasons, selected Ensembl gene, raw integer UMIs and natural-log normalized expression. Missing gene counts are recorded zeros, not inferred biological absence.

Changes are drafts until **Run analysis** completes. **Cancel analysis** keeps the previous accepted result. The browser remembers the selected accepted request ID, not unpublished parameter drafts. Workspaces live under `.runtime/review`; choose `--state <directory>` for an isolated workspace. Keep that directory to preserve accepted analyses. Do not run multiple service instances against the same state directory.

## Local CLI

```sh
python -m garden.cli run --output .runtime/cli-result --scratch .runtime/cli-stages
python scripts/verify_reference.py .runtime/cli-result/study.json --output .runtime/cli-proof.json
```

Run these commands in the installed virtual environment. `--config` accepts a JSON object with documented settings; CLI stage helpers merge omitted settings from the baseline. The HTTP API requires all seven settings. The method contract is in [METHOD.md](METHOD.md).

## Actual Nextflow

Docker is used only for the reproducible workflow demonstration, not for the web UI. The run is limited to two CPUs and 1,400 MiB, with no network. On native Linux, the individual stage CLI is also usable without Docker.

```sh
python scripts/bootstrap_nextflow.py
docker build --tag density-garden-pipeline:26.10.0 --file workflow/Dockerfile .
python scripts/nextflow_checks.py
```

The harness creates a uniquely named owned container and an ignored run directory. It executes a cold six-stage run, exact cached replay, radius-only parameter change, and an explicitly corrupted archive. The last case must fail without replacing the last successful output. The harness stops only its own container if a timeout occurs. It does not touch other Docker services, volumes or networks.

Use `--publish-baseline` only when intentionally regenerating the committed reference with current analysis code. This is a method version update; afterward rerun independent verification, tests and browser evidence. Do not silently reuse an old report under changed implementation hashes.

## Checks

```sh
npm ci
npm test
npm run check
npm run format:check
python -m unittest discover -s tests -v
python scripts/verify_reference.py
python scripts/check_owner_loss.py
```

For an actual browser export:

```sh
python scripts/verify_reference.py evidence/browser-radius-study.json --csv evidence/browser-cluster-2.csv --output evidence/browser-cluster-verification.json
```

With the original local review workspace still available, `python scripts/verify_browser.py --state .runtime/review` also compares the downloaded JSON with the exact accepted directory and requires both complete named cohorts. This check intentionally needs the local accepted artifact; the raw-source numerical verifier above works from the committed downloads alone.

`python scripts/validate.py` retains actual command results and LF source hashes. Install Ruff 0.14.6 separately and pass `--ruff <executable>` to include formatting/lint checks. `python scripts/finalize_evidence.py` inventories existing files, checks local Markdown links and records the original captured JPEG dimensions/hashes; it does not create screenshots. It requires the successful retained local-check record.

`scripts/browser_checks.py` is the hosted Chromium smoke suite, pinned to Playwright 1.58.0 on Ubuntu 24.04. Local screenshots in this repository come from the running app through the root browser session; they are not render mocks. CI browser execution is reported separately from those manual workflows.
