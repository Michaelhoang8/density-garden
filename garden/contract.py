"""Small explicit analysis contract and strict JSON boundaries."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = {
    "min_genes": 200,
    "max_genes": 2500,
    "max_mito_percent": 5.0,
    "variable_genes": 1000,
    "components": 20,
    "epsilon": 7.0,
    "min_points": 15,
}


def canonical(value: object) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def pairs(items: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def decode(data: bytes) -> object:
    def invalid(value: str) -> None:
        raise ValueError(f"Nonfinite JSON number: {value}")

    return json.loads(data, object_pairs_hook=pairs, parse_constant=invalid)


def settings(value: object) -> dict:
    if not isinstance(value, dict) or set(value) != set(DEFAULT):
        raise ValueError("Provide exactly the seven documented analysis settings")
    bounds = {
        "min_genes": (0, 1500),
        "max_genes": (500, 10000),
        "variable_genes": (100, 1500),
        "components": (2, 30),
        "min_points": (2, 100),
    }
    for key, (low, high) in bounds.items():
        item = value[key]
        if type(item) is not int or not low <= item <= high:
            raise ValueError(f"{key} must be an integer in [{low}, {high}]")
    for key, (low, high) in {
        "max_mito_percent": (0.0, 100.0),
        "epsilon": (0.1, 100.0),
    }.items():
        item = value[key]
        if (
            type(item) not in (int, float)
            or not low <= item <= high
            or not math.isfinite(item)
        ):
            raise ValueError(f"{key} must be finite in [{low}, {high}]")
    if value["min_genes"] >= value["max_genes"]:
        raise ValueError("min_genes must be smaller than max_genes")
    return {
        **value,
        "max_mito_percent": float(value["max_mito_percent"]),
        "epsilon": float(value["epsilon"]),
    }


def implementation() -> dict[str, str]:
    paths = sorted((ROOT / "garden").glob("*.py")) + [ROOT / "requirements.txt"]
    return {
        p.relative_to(ROOT).as_posix(): digest(p.read_bytes().replace(b"\r\n", b"\n"))
        for p in paths
        if p.name not in {"server.py", "service.py"}
    }


def write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
