"""Read the bounded original count matrix without extracting archive paths."""

from __future__ import annotations

import io
import re
import tarfile
from decimal import Decimal, InvalidOperation
from pathlib import Path

import numpy as np
from scipy.sparse import csc_matrix

from garden.contract import ROOT, decode, digest

PREFIX = "filtered_gene_bc_matrices/hg19/"
MEMBERS = {PREFIX + name for name in ("matrix.mtx", "genes.tsv", "barcodes.tsv")}
MAX_ARCHIVE = 10_000_000


def parse_matrix(raw: bytes, genes: int, cells: int) -> csc_matrix:
    if len(raw) > 50_000_000:
        raise ValueError("Matrix text exceeds 50 MB")
    lines = io.BytesIO(raw)
    if lines.readline().strip() != b"%%MatrixMarket matrix coordinate real general":
        raise ValueError("Expected the declared real-coordinate MatrixMarket profile")
    for line in lines:
        if not line.startswith(b"%"):
            break
    else:
        raise ValueError("Missing matrix dimensions")
    try:
        rows, columns, nnz = map(int, line.split())
    except (ValueError, UnboundLocalError) as error:
        raise ValueError("Malformed matrix dimensions") from error
    if (
        (rows, columns) != (genes, cells)
        or not 1 <= rows <= 40000
        or not 1 <= columns <= 4000
        or not 1 <= nnz <= 4_000_000
    ):
        raise ValueError(
            "Matrix shape/count is outside the bounded gene/barcode contract"
        )
    row = np.empty(nnz, dtype=np.int32)
    column = np.empty(nnz, dtype=np.int32)
    counts = np.empty(nnz, dtype=np.int32)
    count = 0
    for line in lines:
        if not line.strip():
            continue
        if count >= nnz or len(line) > 120:
            raise ValueError("Extra or oversized matrix entry")
        parts = line.split()
        if (
            len(parts) != 3
            or not re.fullmatch(rb"[0-9]+", parts[0])
            or not re.fullmatch(rb"[0-9]+", parts[1])
        ):
            raise ValueError("Malformed matrix coordinate")
        i, j = int(parts[0]), int(parts[1])
        try:
            number = Decimal(parts[2].decode("ascii"))
        except (InvalidOperation, UnicodeError) as error:
            raise ValueError("Malformed UMI count") from error
        if (
            not number.is_finite()
            or number != number.to_integral_value()
            or not 1 <= number <= 2147483647
        ):
            raise ValueError("UMI entries must be positive exact integers")
        if not 1 <= i <= rows or not 1 <= j <= columns:
            raise ValueError("Matrix index is out of range")
        row[count], column[count], counts[count] = i - 1, j - 1, int(number)
        count += 1
    if count != nnz:
        raise ValueError("Matrix entry count differs from its header")
    keys = column.astype(np.int64) * rows + row
    if len(np.unique(keys)) != nnz:
        raise ValueError("Duplicate matrix coordinate; implicit summation is forbidden")
    result = csc_matrix((counts, (row, column)), shape=(rows, columns))
    result.sort_indices()
    return result


def parse_archive(data: bytes) -> tuple[csc_matrix, list[dict], list[str], dict]:
    if len(data) > MAX_ARCHIVE:
        raise ValueError("Archive exceeds 10 MB")
    content = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            for member in archive:
                if member.isdir() and member.name.rstrip("/") in {
                    "filtered_gene_bc_matrices",
                    "filtered_gene_bc_matrices/hg19",
                }:
                    continue
                if (
                    not member.isfile()
                    or member.name not in MEMBERS
                    or member.name in content
                    or member.size > 50_000_000
                ):
                    raise ValueError(
                        "Unexpected, repeated, linked or oversized archive member"
                    )
                stream = archive.extractfile(member)
                if stream is None:
                    raise ValueError("Unreadable archive member")
                content[member.name] = stream.read(member.size + 1)
                if len(content[member.name]) != member.size:
                    raise ValueError("Truncated archive member")
    except (tarfile.TarError, EOFError) as error:
        raise ValueError("Invalid compressed source archive") from error
    if set(content) != MEMBERS:
        raise ValueError(
            "Source must contain exactly the three declared matrix members"
        )
    genes = []
    for line in content[PREFIX + "genes.tsv"].decode("utf-8").splitlines():
        fields = line.split("\t")
        if (
            len(fields) != 2
            or not re.fullmatch(r"ENSG[0-9]+", fields[0])
            or not re.fullmatch(r"[!-~]{1,100}", fields[1])
        ):
            raise ValueError("Malformed gene identifier or symbol")
        genes.append({"id": fields[0], "symbol": fields[1]})
    barcodes = content[PREFIX + "barcodes.tsv"].decode("ascii").splitlines()
    if (
        len({g["id"] for g in genes}) != len(genes)
        or len(set(barcodes)) != len(barcodes)
        or any(not re.fullmatch(r"[ACGTN]{8,32}-[0-9]{1,4}", x) for x in barcodes)
    ):
        raise ValueError(
            "Gene IDs/barcodes must be unique and well formed; symbols need not be unique"
        )
    counts = parse_matrix(content[PREFIX + "matrix.mtx"], len(genes), len(barcodes))
    provenance = {
        "archive_sha256": digest(data),
        "member_sha256": {name: digest(value) for name, value in content.items()},
        "genes": len(genes),
        "barcodes": len(barcodes),
        "nonzeros": counts.nnz,
        "total_umis": int(counts.sum(dtype=np.int64)),
        "duplicate_gene_symbols": len(genes) - len({g["symbol"] for g in genes}),
    }
    return counts, genes, barcodes, provenance


def load_source(
    path: Path | None = None,
) -> tuple[csc_matrix, list[dict], list[str], dict]:
    directory = ROOT / "sources/pbmc3k"
    manifest = decode((directory / "manifest.json").read_bytes())
    data = (path or directory / manifest["archive"]["file"]).read_bytes()
    if (
        digest(data) != manifest["archive"]["sha256"]
        or len(data) != manifest["archive"]["bytes"]
    ):
        raise ValueError("Source archive integrity failure")
    result = parse_archive(data)
    if (
        list(result[0].shape) != manifest["expected_shape"]
        or result[0].nnz != manifest["expected_nonzero_entries"]
    ):
        raise ValueError("Source grain differs from the accepted manifest")
    return result
