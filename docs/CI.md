# Hosted workflow evidence

[Run 46332235318](https://github.com/Michaelhoang8/density-garden/actions/runs/46332235318) passed Linux and Windows numerical checks, the actual Nextflow workflow and the Chromium browser workflow at `ccd776d4eed075d1611d3a213b50bbe68f05249b`.

## Actual recording

[Play the 32.04-second browser workflow](../evidence/ci/recording-46332235318/actual-browser-workflow/workflow.mp4). The [original video and probe details](../evidence/ci/recording-46332235318/actual-browser-workflow/recording.json) bind the MP4 to the unchanged 1440 × 1000 WebM. This is automated interaction with the running app, not manual development or an account of laboratory work.

The workflow traces a source barcode, selects the exact MS4A1 Ensembl record, downloads a one-cell cohort and complete study, runs radius-8 clustering, retries the same request, reloads accepted output and submits a deliberately failing QC configuration. It also checks the preserved legacy example and narrow-screen layout. [Executed checks](../evidence/ci/recording-46332235318/actual-browser-workflow/checks.json).

![Actual accepted PBMC3k baseline](../evidence/ci/recording-46332235318/actual-browser-workflow/overview.png)

![Actual radius-8 result after a completed analysis](../evidence/ci/recording-46332235318/actual-browser-workflow/radius-result.png)

[Gene and barcode inspection](../evidence/ci/recording-46332235318/actual-browser-workflow/gene-expression.png) and [mobile controls](../evidence/ci/recording-46332235318/actual-browser-workflow/mobile.png) are also retained.

## Independent download and workflow checks

The preceding [successful run 46331532275](https://github.com/Michaelhoang8/density-garden/actions/runs/46331532275) supplies the complete retained numerical and Nextflow artifacts. Its downloaded baseline study and one-cell CSV were [independently recomputed locally](../evidence/ci/qualification-46331532275/browser-download-rechecked.json) from the original MatrixMarket counts. The [accepted radius-8 study](../evidence/ci/qualification-46331532275/accepted-radius-rechecked.json) was checked separately: components of 1,828 and 606 cells, plus 204 noise cells. The source archive, full QC membership, feature moments, PCA and density memberships agree; the t-SNE optimizer itself is not independently reimplemented.

The recording run's [download](../evidence/ci/recording-46332235318/browser-download-rechecked.json) and [accepted radius result](../evidence/ci/recording-46332235318/accepted-radius-rechecked.json) were also independently checked locally. Their respective study bytes are identical to those from the preceding successful run.

[Nextflow execution](../evidence/ci/qualification-46331532275/actual-nextflow-runs/nextflow-execution.json) and the four original TSV traces record six cold tasks, six cached replay tasks, five cached stages after a radius change, and a rejected source-byte mutation that preserves the accepted output. These are actual containerized Nextflow runs.

The first browser attempt failed because a prefix selector matched seven different gene symbols. Selecting the complete symbol and Ensembl identifier corrected the test; no analysis output was changed to make it pass. Video capture was added after that successful run.

## Retention

[Qualification run metadata](../evidence/ci/qualification-46331532275/run.json), [its retained file hashes](../evidence/ci/qualification-46331532275/retention.json), [recording run metadata](../evidence/ci/recording-46332235318/run.json) and [its retained file hashes](../evidence/ci/recording-46332235318/retention.json) identify the commits, jobs and original artifact ZIP digests. Downloaded ZIP digests were verified before extraction. Original screenshots, video, trace archives, logs, accepted outputs and reports remain byte-for-byte; independent rechecks and MP4 transcodes are identified separately.
