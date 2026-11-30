# Explain the project conversationally

“I built a single-cell analysis workbench around a real 10x Genomics count matrix. It has 2,700 barcodes and about 2.3 million nonzero gene counts. I wanted the visible plot to be traceable to a reproducible workflow, so I separated source validation, quality control, normalization, PCA, the display embedding and density clustering into actual Nextflow stages. The interesting engineering part was keeping those stages and exports bound to the same inputs and method version, including cache reuse, corruption, cancellation and process loss. The interface lets you inspect an original barcode and raw gene count instead of just looking at colored islands.”

## What the data means

Each nonzero matrix entry is a UMI count for one gene and one detected cell-associated barcode. The source is a published 2016, one-donor PBMC benchmark, licensed CC BY 4.0. It is not a Canadian patient dataset or a new experiment I performed. I did not generate the cells, sequence them or run Cell Ranger.

The baseline retains 2,638 cells after explicit gene-count and mitochondrial-fraction rules. All 2,700 source rows and exclusion reasons remain available. A zero expression count means “not detected in this matrix,” not proof that the gene is biologically absent.

## Why PCA and t-SNE are separate

“I cluster in the declared 20-dimensional PCA space. t-SNE is only the display. If I clustered the plotted coordinates without saying so, the nonlinear display could change the result and make visual islands look more authoritative than they are.”

The default has four density components and 564 noise cells. Radius 8 merges them into two components with 204 noise cells. That is useful sensitivity evidence. It does not prove there are four or two biological cell types. No biological names are assigned.

## What I checked independently

The separate verifier reads the original MatrixMarket data through SciPy, recomputes count totals and QC, uses per-gene `math.fsum` moments, checks PCA through covariance eigendecomposition, and constructs the density graph from all-pairs distances. It also directly recomputes rank-based trustworthiness. It does not call the application's numerical helpers or independently reimplement the t-SNE optimizer.

## A concrete bug and its resolution

The original stage links hashed pretty-printed receipt bytes. The API then sorted JSON object keys for downloads, which changed how embedded receipt bytes would be reconstructed. The counts were unchanged, but the downloaded proof could not verify itself. Dependency links now use a defined canonical JSON representation; exact file-byte hashes are kept separately for in-process mutation checks. A sorted-key download roundtrip and changed-parent mutation are regression tests.

Another review found that killing the HTTP owner could leave its Python analysis child running. The service now holds a private stdin pipe; the child exits on EOF, and an actual controlled supervisor-kill test exercises that guard. Normal CLI/Nextflow work does not use the private lease.

## Role fit and boundaries

The GSC role reference emphasizes Python pipeline software, testing, code review, resource limits and procedure documentation, with Nextflow named as an example workflow manager. This project demonstrates those local responsibilities. It does not establish production clinical experience, distributed scale, biological discoveries or professional employment at GSC.

If asked what to improve next: use appropriate donor-replicated data and a defensible biological analysis plan with domain review before interpreting groups; add a workflow executor for a genuine multi-sample study; assess doublets and ambient RNA. Those are future extensions, not capabilities claimed here.
