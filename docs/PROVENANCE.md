# Source and dependency provenance

## Public counts

[10x Genomics: 3k PBMCs from a Healthy Donor, Cell Ranger 1.1.0](https://www.10xgenomics.com/datasets/3-k-pbm-cs-from-a-healthy-donor-1-standard-1-1-0) explicitly identifies one healthy donor, 2,700 detected cells, publication on 26 May 2016 and **Creative Commons Attribution 4.0**. It is a historical benchmark, not a new Canadian cohort. It is used to demonstrate responsibilities from a Canadian bioinformatics role.

The original 7,621,991-byte [filtered count archive](https://cf.10xgenomics.com/samples/cell-exp/1.1.0/pbmc3k/pbmc3k_filtered_gene_bc_matrices.tar.gz) is retained unchanged, SHA-256:

```text
847d6ebd9a1ec9a768f2be7e40ca42cbfe75ebeb6d76a4c24167041699dc28b5
```

[The source manifest](../sources/pbmc3k/manifest.json) records retrieval, exact URL, size, licence and attribution. [The CC BY legal text](../sources/pbmc3k/CC-BY-4.0.txt) is retained byte-for-byte. The three archive members are read without extracting filesystem paths. Their exact hashes, gene/barcode counts and total 6,390,631 UMIs are recorded in each study. This is the **1.1.0** release; the distinct 1.0.0 web page reports a different detected-cell count and is not mixed into this source.

The current [10x matrix documentation](https://www.10xgenomics.com/support/software/cell-ranger/latest/analysis/outputs/cr-outputs-mex-matrices) explains UMI row/column semantics. The retained 1.1.0 files use the older `genes.tsv` format, not the newer three-column feature format. No gene annotation API is called; displayed symbols and Ensembl IDs come from the original archive.

## Role reference

[GSC/PHSA Computational Biologist – Software Development](https://www.bcgsc.ca/careers/computational-biologist-software-development-3), Vancouver hybrid, asks for a relevant bachelor's degree and two years of related experience. The employer's reference embeds `2026_10_06`; this is date evidence inside a reference, not an independently established publication date. The complete primary-domain indexed posting was reviewed on 29 November 2026. Direct fetch returned 403, so **current-open status remains unverified**. No raw successful HTTP page archive is claimed. [Job facts and mapped duties](job-source.json) distinguish the role reference from project experience.

## Toolchain

Python requirements are exact versions in [requirements.txt](../requirements.txt). Actual reports record Python, NumPy, SciPy, scikit-learn and platform. The Docker base is pinned by immutable digest; installed Debian JRE packages are recorded by the image ID rather than asserted bit-for-bit rebuildable forever from moving apt repositories. The workflow runner is the exact [official Nextflow 26.10.0 standalone release](https://github.com/nextflow-io/nextflow/releases/tag/v26.10.0), SHA-256 `c6e54be98b86b67d9f4fe994c2d87748d2de3c70bbcac2e594dd9ccdc78fb72b`. Network access is disabled during the four qualification runs; dependency installation/download is a separate preparation step.

Fonts are Onest and Azeret Mono from the official Google Fonts repository, under the SIL Open Font License. [Exact font URLs and hashes](../web/fonts/sources.json) and both licence files are retained. Source archives, fonts, licences and browser downloads use byte-preserving Git attributes.

All corruption, boundary, ambiguous-border and cancellation fixtures are authored tests, separate from the original donor data. No artificial counts are mixed into the published study.
