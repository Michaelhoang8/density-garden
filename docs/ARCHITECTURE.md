# Architecture and failure boundaries

```mermaid
flowchart LR
  A[Original 10x archive] --> B[COUNTS]
  B --> C[QUALITY]
  B --> D[FEATURES]
  C --> D
  D --> E[PRINCIPAL_COMPONENTS]
  E --> F[DISPLAY]
  B --> G[DENSITY]
  C --> G
  D --> G
  E --> G
  F --> G
  G --> H[Immutable study receipt]
  H --> I[Plot and source-cell review]
```

`garden.cli` exposes the six actual Python stages. `workflow/main.nf` executes them with Nextflow 26.10.0. The local web service executes the same stages in one owned Python child; it does not claim to invoke Nextflow for every UI click. The committed baseline was produced by the real Nextflow workflow. The original JavaScript DBSCAN engine and its tests remain available at `/legacy/` through explicit transformed asset routes.

## Stage receipts

Every stage admits an analysis-code fingerprint and exact parent output inventory before reading its inputs. Parent file bytes are hashed and checked again before completion. Each receipt stores the stage name, used settings, implementation fingerprint, parent receipt links and output hashes. Missing, empty, partial or misnamed inventories are rejected.

Parent dependency links use SHA-256 of sorted, compact UTF-8 JSON (`ensure_ascii=False`, no nonfinite values). Exact admitted receipt bytes are tracked separately to detect an in-process file change. Consequently, a JSON download can reorder object keys without breaking its semantic dependency links. The final assembly checks the complete source→QC→features→PCA→display chain and that each stage's relevant settings match the final request. It cannot relabel earlier-stage results with a later source-code version.

These checks assume locally owned stage files and code, not an adversary able to modify files and restore them between every check. They are integrity/recovery contracts, not a sandbox or signature scheme.

## Local service

The service accepts only bounded numeric settings against the fixed source. It has one analysis child, a 120-second child budget and two numeric threads. The HTTP owner retains the previous accepted study during calculation, cancellation or failure. An identical accepted request reuses its immutable result; a duplicate in-flight request returns the existing job. A different concurrent request is rejected. A workspace admits at most eight studies.

The child has a private stdin lease. EOF after owner exit terminates it, while ordinary CLI and Nextflow use do not install that lease. The actual owner-loss drill kills an owned test supervisor with a controlled sleeping child using this exact guard. It is not a machine power-loss test.

Results are validated, moved from a unique staging directory into `accepted/<request-id>`, and then registered under a lock. Cancellation is checked immediately before that acceptance boundary. Once accepted, later cancellation cannot rewrite the result. Restart reads complete hash-checked artifacts; malformed or incompatible saved results remain on disk but are not activated. It does not synthesize successful history from abandoned staging directories.

The current service is for one trusted local process and local user. It does not offer authentication, multi-user tenancy, distributed scheduling or filesystem power-loss durability. A source edit requires rebuilding the baseline and restarting the process. A source change is an intentional method version change; older artifacts are retained but excluded from the current method's list.

## HTTP and frontend

The API binds exact loopback Host/Origin, rejects duplicate JSON keys/nonfinite values, bounds bodies and enforces an absolute body-read deadline. Twelve connection slots and a single analysis child limit local work. No client-supplied paths, URLs, executable names or raw genomic uploads are accepted. GET/HEAD representation lengths agree, including transformed legacy assets. Downloads use attachment headers.

The buildless browser uses a canvas scatter plot, DOM controls and locally bundled Sansita Swashed and Hanken Grotesk fonts. Plot coordinates are recalculated by `ResizeObserver` when the details pane opens. Gene requests and study loads carry selection epochs; late responses cannot populate another study's trace. Parameters remain drafts until a complete accepted result is loaded. Keyboard users can select source barcodes without pointing at the canvas. Selection CSVs bind exact source rows, request ID, current gene and accepted QC/cluster values.
