# Analysis contract

This is an exploratory software workflow for one historical donor. No cluster is assigned a biological cell type. No disease prediction, differential-expression significance test, donor-level inference, or clinical-quality certification is produced.

## Source grain and QC

The frozen 10x Cell Ranger 1.1.0 archive contains 32,738 gene rows, 2,700 cell-associated barcode columns and 2,286,884 nonzero entries. Values are **UMI counts**, not read counts, concentrations or an unfiltered droplet census. The publisher performed cell calling before releasing this filtered matrix. Exact gene IDs are unique; gene symbols need not be. The interface searches symbols but resolves each result to its original Ensembl row.

The importer rejects duplicate coordinates rather than silently summing them. It checks the source SHA-256, exact member inventory, MatrixMarket dimensions, coordinate bounds and positive integral count lexemes. The header says `real`; an exact decimal parser still requires integral counts. Deliberate invalid archives and numeric tails exist only in tests.

For each original barcode, compute all-gene UMI total, number of detected genes and mitochondrial UMI fraction. The mitochondrial rule is explicitly the 13 source symbols beginning `MT-`, using the archive's hg19-era annotations. The baseline keeps cells with at least 200 and at most 2,500 detected genes, mitochondrial fraction at most 5%, and nonzero total. It retains 2,638 cells and excludes 62: five exceed the gene limit and 57 exceed the mitochondrial fraction. Reasons may overlap under other settings; exclusion-reason counts must not be summed as though always disjoint.

These thresholds are exploratory defaults, informed by the [Scanpy PBMC3k legacy tutorial](https://scanpy.readthedocs.io/en/stable/tutorials/basics/clustering-2017.html). This implementation deliberately states its own inclusive boundaries and feature method; it is not a reproduction of every Scanpy tutorial step. There is no doublet detector, ambient-RNA correction, batch integration or automatic biological annotation.

## Normalization and feature space

For each retained cell, divide each gene's count by that cell's **all-source-gene** UMI total, multiply by 10,000, and apply natural `log1p`. Mitochondrial and unselected genes remain in the denominator. The displayed gene trace uses exactly the same denominator, including for cells excluded from PCA.

Among non-mitochondrial genes detected in at least three retained cells, select the 1,000 highest sample variances of log-normalized expression. Ties follow original gene row order. This is an authored variance ranking; it is not Scanpy's dispersion-normalized highly-variable-gene method, and it can favor abundant transcripts. No held-out labels or biological ground truth are available to select features.

Center each selected column, divide by its sample standard deviation (`ddof=1`), clip to [-10, 10], then center again. Full NumPy SVD supplies 20 unwhitened principal-component scores. The largest-magnitude loading is made positive for each component to remove the simple sign ambiguity. Near-degenerate eigenspaces may still rotate across numerical libraries. The baseline's retained PCs explain about 16.82% of the selected, scaled and clipped matrix variance—not 16.82% of all original biological variation.

## Density and display

DBSCAN uses Euclidean distances in all 20 retained, unwhitened PCA dimensions. Radius comparisons are inclusive and neighborhoods include the cell itself. Core-only connected components define clusters. Components are numbered by their first retained original source row. Border cells never join components; a border reaching multiple components is assigned to the lowest component ID, with all candidate IDs retained. An insufficient-population k-distance diagnostic is null, not a falsely labelled farthest-neighbor distance.

The baseline radius 7 and minimum 15 points were chosen as an **exploratory display default after inspecting the radius range**, not through a predeclared statistical selection rule or cell-type validation. They produce components of 1,198 / 526 / 301 / 49 cells and 564 noise cells. Radius 8 instead produces 1,828 / 606 cells and 204 noise cells. This sensitivity is a result to inspect, not evidence that either setting discovers the true biological groups.

t-SNE uses the same PCA scores with seed 743, perplexity 30, PCA initialization, automatic learning rate, 750 iterations, Barnes–Hut angle 0.5 and one estimator job. It is **display-only**. Positions, gaps and island sizes in the 2D view are not inputs to DBSCAN. The PCA view displays only its first two coordinates, while clustering still uses all declared components. The baseline k=15 trustworthiness is about 0.969981; this is a neighborhood-preservation diagnostic on these same cells, not external biological validation. [scikit-learn documents t-SNE's interpretation and parameters](https://scikit-learn.org/1.7/modules/generated/sklearn.manifold.TSNE.html).

## Reproducibility and limitations

The request ID hashes source archive, complete settings and exact analysis implementation/requirements hashes. It identifies the request; the separate artifact SHA-256 identifies the actual result bytes. Platform, Python and numeric-library versions are recorded. Cross-platform bit-identical PCA/t-SNE output is not promised. Independent verification uses numerical tolerances and exact discrete-membership checks on each retained result.

The workflow does not rerun FASTQ alignment or Cell Ranger. It cannot assess the publisher's cell-calling choices, identify donor variation, or support patient-level decisions. A zero count means no UMI was detected for that gene/barcode in this matrix; it does not establish biological absence.
