# Density Garden

A single-cell count workflow and inspection tool built around the original **10x Genomics PBMC3k** matrix. Trace a plotted cell to its barcode, original UMI counts and QC decisions; inspect the selected feature space; rerun density clustering; export verifiable studies and cohorts.

![PBMC3k exploration](docs/screenshots/overview.jpg)

[Watch the actual browser workflow](evidence/ci/recording-46332235318/actual-browser-workflow/workflow.mp4) · [Hosted results, screenshots and recording provenance](docs/CI.md)

The main view is an open plotting canvas with a collapsible analysis pane. t-SNE and PCA views are linked to gene expression, source rows and excluded cells. **DBSCAN runs in the declared PCA feature space, never on t-SNE coordinates.** Clusters are unannotated density components, not predicted cell types.

## Data and result

The [official Cell Ranger 1.1.0 dataset](https://www.10xgenomics.com/datasets/3-k-pbm-cs-from-a-healthy-donor-1-standard-1-1-0) was published by 10x Genomics on 26 May 2016 under **CC BY 4.0**. The unchanged filtered matrix is committed with its licence, attribution and exact archive/member hashes. It contains one historical healthy donor; it is not synthetic data or a Canadian patient cohort.

| Quantity | Retained evidence |
| --- | ---: |
| Original genes / cell-associated barcodes | 32,738 / 2,700 |
| Nonzero entries / total UMIs | 2,286,884 / 6,390,631 |
| Baseline cells retained / excluded | 2,638 / 62 |
| Selected genes / PCA dimensions | 1,000 / 20 |
| Radius 7 components / noise | 1,198 · 526 · 301 · 49 / 564 |
| Radius 8 components / noise | 1,828 · 606 / 204 |

The baseline keeps cells with 200–2,500 detected genes and at most 5% mitochondrial UMIs. All-gene library normalization precedes an explicitly defined variance ranking, clipping, full SVD and seeded t-SNE. Radius 7 is an exploratory default chosen after inspecting sensitivity, not a validated biological optimum. [The complete numerical contract](docs/METHOD.md) explains boundary rules, denominators, feature-selection limitations and display interpretation.

## Run

Python 3.13 is the tested host version. Install the pinned dependencies once; normal review and analysis then run offline.

```sh
python -m venv .runtime/venv
# Windows
.runtime/venv/Scripts/python.exe -m pip install -r requirements.txt
.runtime/venv/Scripts/python.exe serve.py --port 8917
# Linux/macOS
.runtime/venv/bin/python -m pip install -r requirements.txt
.runtime/venv/bin/python serve.py --port 8917
```

Open `http://127.0.0.1:8917`. Click a cell or use **Analysis & cell details → Cell trace** to search an original barcode. Gene search resolves duplicate symbols to their Ensembl IDs. Select a cluster, a rectangular region or a QC exclusion to export its original source rows.

Changing settings creates a draft. **Run analysis** starts one bounded local child; cancellation or a failed QC gate preserves the previous accepted study. Exact repeated requests reuse accepted output. Accepted studies persist in `.runtime/review`; use one process per state directory. The original 2D teaching workbench remains at **`/legacy/`**, including its original DBSCAN worker, editable point clouds, tests and [documentation](docs/LEGACY.md).

## Workflow and verification

The actual Nextflow pipeline has six processes: source validation, QC, normalization/features, PCA, t-SNE and density/report construction. Each stage binds exact artifacts, complete relevant settings, implementation hashes and its parent receipts. Canonical JSON receipt links survive download serialization; separate raw-byte checks reject files changed during execution.

```sh
python scripts/bootstrap_nextflow.py
docker build --tag density-garden-pipeline:26.10.0 --file workflow/Dockerfile .
python scripts/nextflow_checks.py
```

[Actual execution evidence](evidence/nextflow-execution.json) records six completed cold tasks, six cached replay tasks, a radius change that reuses five stages, and an authored corrupt-source failure that leaves the previous output intact. Runs use two CPUs, 1,400 MiB and no network. Docker is optional for using the app.

The [independent verifier](scripts/verify_reference.py) imports no application code. It reparses the original MatrixMarket data, recomputes moments with `math.fsum`, uses covariance eigendecomposition for PCA, constructs an all-pairs density graph, and checks every QC/cluster row. It also recomputes display trustworthiness, but does not independently reimplement the t-SNE optimizer. [Numerical reconciliation](evidence/independent-reconciliation.json) and [validation scope](docs/VALIDATION.md) retain the measured differences and limits.

```sh
npm ci
npm test
npm run check
npm run format:check
python -m unittest discover -s tests -v
python scripts/verify_reference.py
python scripts/check_owner_loss.py
```

Tests cover parser precision, inclusive boundaries, ambiguous borders, stage-chain mutation, malformed artifacts, JSON/HTTP limits, cancellation/reaping, owner loss and failed-result retention. The original seven JavaScript tests still compare 300 generated clouds with an all-pairs oracle. Hosted CI adds a real Chromium workflow and actual Nextflow execution; local browser screenshots are separately recorded from the running app.

## Role connection

The recent [GSC/PHSA Computational Biologist – Software Development posting](https://www.bcgsc.ca/careers/computational-biologist-software-development-3) asks for Python scientific pipelines, testing, resource awareness, documentation and Nextflow. This project demonstrates those responsibilities through a reproducible public-data workflow. The primary indexed description was reviewed; a direct fetch returned 403, so current-open status is **unverified**. Its embedded `2026_10_06` reference is not represented as a confirmed publication date. [Exact role facts and mapping](docs/job-source.json).

This is exploratory software, not a clinical analysis. It does not rerun alignment/cell calling, model donor variation, assign cell types, correct ambient RNA/doublets or infer disease. A zero UMI does not prove biological absence. Method versions and artifact hashes distinguish reproducibility from a promise of bit-identical floating-point output on every platform.

## Running workflows

Every image below is a capture of the running local application. Dataset corruption, cancellation and legacy synthetic examples are explicitly separated from the genuine donor matrix.

<!-- WORKFLOW_GALLERY -->

<details>
<summary>Inspect ten more running workflows</summary>

**Gene expression.** Original gene expression linked to the accepted study and source barcode.

![Gene expression](docs/screenshots/gene-expression.jpg)

**Cell trace.** Barcode, UMI counts, detected genes, mitochondrial fraction and PCA density membership.

![Cell trace](docs/screenshots/cell-trace.jpg)

**Quality control.** Declared QC boundaries and the actual mitochondrial exclusion cohort.

![Quality control](docs/screenshots/quality-control.jpg)

**Analysis.** Complete declared QC, feature and PCA-density settings.

![Analysis](docs/screenshots/analysis.jpg)

**Source.** Publisher attribution, source hash and explicit analytical scope.

![Source](docs/screenshots/source.jpg)

**Features.** Selected source genes, authored variance ranking and PCA loadings.

![Features](docs/screenshots/features.jpg)

**Radius result.** Actual radius-8 run: 1,828/606-cell components and 204 noise cells.

![Radius result](docs/screenshots/radius-result.jpg)

**Cancellation.** Actual radius-9 cancellation with prior accepted baseline retained and draft settings separate.

![Cancellation](docs/screenshots/cancellation.jpg)

**Mobile.** Pane-closed PCA view at a 390 by 844 viewport; no document horizontal overflow.

![Mobile](docs/screenshots/mobile.jpg)

**Legacy.** Preserved nine-point ambiguous-border example: two components, eight core points and one border.

![Legacy](docs/screenshots/legacy.jpg)

</details>

<!-- /WORKFLOW_GALLERY -->

## Further reading

- [Architecture and execution ownership](docs/ARCHITECTURE.md)
- [Source, licences and toolchain provenance](docs/PROVENANCE.md)
- [Runbook and export verification](docs/RUNBOOK.md)
- [Interview explanation](docs/INTERVIEW.md)
- [Validation evidence](docs/VALIDATION.md)

Application code uses the existing MIT licence. The count dataset is attributed to 10x Genomics under CC BY 4.0; Onest and Azeret Mono are locally bundled under the SIL Open Font License. These licences are separate from the application licence.
