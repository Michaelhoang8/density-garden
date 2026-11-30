"""Bind each pipeline stage to admitted source code, settings and parent bytes."""

from pathlib import Path

from garden.contract import canonical, decode, digest, implementation, write_json

OUTPUTS = {
    "source": {"counts.npz", "source.json"},
    "qc": {"qc.json"},
    "features": {"features.npz", "features.json"},
    "pca": {"pca.npz", "pca.json"},
    "display": {"display.json"},
}
PARENTS = {
    "source": set(),
    "qc": {"source"},
    "features": {"source", "qc"},
    "pca": {"features"},
    "display": {"pca"},
    "finish": set(OUTPUTS),
}


class Stage:
    def __init__(self, name: str, parents: dict[str, Path], config: dict):
        if name not in PARENTS or set(parents) != PARENTS[name]:
            raise ValueError("Unexpected pipeline stage or parent inventory")
        self.name = name
        self.method = implementation()
        self.config = config.copy()
        self.parents = parents.copy()
        self.receipts = {}
        self.inputs = {}
        self.raw_inputs = {}
        for label, folder in parents.items():
            raw = (folder / "stage.json").read_bytes()
            receipt = decode(raw)
            if (
                not isinstance(receipt, dict)
                or receipt.get("schema") != 2
                or receipt.get("stage") != label
                or receipt["implementation"] != self.method
                or not isinstance(receipt["outputs"], dict)
                or set(receipt["outputs"]) != OUTPUTS[label]
            ):
                raise ValueError(
                    "Pipeline method identity or artifact inventory differs between stages"
                )
            for filename, expected in receipt["outputs"].items():
                if (
                    Path(filename).name != filename
                    or digest((folder / filename).read_bytes()) != expected
                ):
                    raise ValueError("Upstream stage artifact integrity failure")
            self.receipts[label] = receipt
            self.inputs[label] = digest(canonical(receipt))
            self.raw_inputs[label] = digest(raw)

    def check(self) -> None:
        if implementation() != self.method:
            raise ValueError("Analysis implementation changed during a stage")
        for label, folder in self.parents.items():
            if digest((folder / "stage.json").read_bytes()) != self.raw_inputs[label]:
                raise ValueError("Upstream receipt changed during a stage")
            for filename, expected in self.receipts[label]["outputs"].items():
                if digest((folder / filename).read_bytes()) != expected:
                    raise ValueError("Upstream artifact changed during a stage")

    def complete(self, output: Path, files: list[str]) -> None:
        if (
            self.name not in OUTPUTS
            or set(files) != OUTPUTS[self.name]
            or len(files) != len(set(files))
        ):
            raise ValueError("Unexpected output inventory for pipeline stage")
        self.check()
        write_json(
            output / "stage.json",
            {
                "schema": 2,
                "stage": self.name,
                "implementation": self.method,
                "settings": self.config,
                "parents": self.inputs,
                "outputs": {
                    name: digest((output / name).read_bytes()) for name in files
                },
            },
        )

    def require_settings(self, label: str, expected: dict) -> None:
        if self.receipts[label]["settings"] != expected:
            raise ValueError(
                "Upstream stage settings differ from the final analysis request"
            )

    def require_parent(self, child: str, parent: str) -> None:
        if self.receipts[child]["parents"].get(parent) != self.inputs[parent]:
            raise ValueError("Pipeline dependency receipt belongs to another run")
