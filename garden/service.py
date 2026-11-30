"""One bounded owned analysis child; accepted results are immutable directories."""

from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from garden.analysis import expression
from garden.artifacts import load_study
from garden.contract import (
    ROOT,
    canonical,
    decode,
    digest,
    implementation,
    settings,
    write_json,
)
from garden.source import load_source


class Service:
    def __init__(self, state: Path, baseline: Path | None = None):
        self.state = state
        self.state.mkdir(parents=True, exist_ok=True)
        self.counts, self.genes, self.barcodes, self.source = load_source()
        self.source_manifest = decode(
            (ROOT / "sources/pbmc3k/manifest.json").read_bytes()
        )
        self.lock = threading.RLock()
        self.job = None
        self.closed = False
        self.studies = {}
        directory = baseline or ROOT / "studies/baseline"
        study = load_study(directory, self.source["archive_sha256"])
        self.baseline_id = study["run_id"]
        self.studies[study["run_id"]] = study
        for folder in (
            sorted((state / "accepted").glob("*"))
            if (state / "accepted").exists()
            else []
        ):
            if folder.is_dir():
                try:
                    result = load_study(folder, self.source["archive_sha256"])
                    self.studies[result["run_id"]] = result
                except (ValueError, OSError, KeyError):
                    continue  # Retain old/damaged artifacts on disk, never activate them.

    def metadata(self) -> dict:
        with self.lock:
            return {
                "source": self.source_manifest,
                "baseline": self.baseline_id,
                "studies": [
                    {
                        "run_id": x["run_id"],
                        "settings": x["settings"],
                        "accepted": len(x["qc"]["accepted"]),
                        "clusters": x["clustering"]["clusters"],
                        "noise": x["clustering"]["noise"],
                    }
                    for x in self.studies.values()
                ],
                "job": self.job_view(),
            }

    def study(self, run_id: str) -> dict:
        with self.lock:
            if run_id not in self.studies:
                raise KeyError("Study not found")
            return self.studies[run_id]

    def genes_search(self, query: str) -> list[dict]:
        if len(query) > 100:
            raise ValueError("Gene query is too long")
        text = query.upper().strip()
        found = [
            (i, gene)
            for i, gene in enumerate(self.genes)
            if text in gene["symbol"].upper() or text in gene["id"]
        ]
        found.sort(
            key=lambda entry: (
                entry[1]["symbol"].upper() != text,
                entry[1]["symbol"],
                entry[0],
            )
        )
        return [{**gene, "index": i} for i, gene in found[:40]]

    def gene(self, run_id: str, index: int) -> dict:
        if type(index) is not int or not 0 <= index < len(self.genes):
            raise ValueError("Gene row is out of range")
        study = self.study(run_id)
        return {
            "gene": {**self.genes[index], "index": index},
            **expression(
                self.counts, index, study["qc"]["total_umis"], study["qc"]["accepted"]
            ),
        }

    def job_view(self) -> dict | None:
        if self.job is None:
            return None
        return {
            key: self.job.get(key)
            for key in ["id", "run_id", "state", "phase", "error", "seconds"]
        }

    def start(self, value: object) -> dict:
        config = settings(value)
        hashes = implementation()
        run_id = digest(
            canonical(
                {
                    "source": self.source["archive_sha256"],
                    "settings": config,
                    "implementation": hashes,
                }
            )
        )
        with self.lock:
            if self.closed:
                raise RuntimeError("Service is closing")
            if run_id in self.studies:
                return {"state": "complete", "run_id": run_id, "reused": True}
            if self.job and self.job["state"] == "running":
                if self.job["run_id"] == run_id:
                    return self.job_view()
                raise RuntimeError("An analysis is already running; cancel or wait")
            if len(self.studies) >= 8:
                raise RuntimeError(
                    "This local workspace has eight accepted studies; start a new state directory to retain more"
                )
            job_id = uuid.uuid4().hex
            folder = self.state / "jobs" / job_id
            folder.mkdir(parents=True)
            write_json(folder / "settings.json", config)
            self.job = {
                "id": job_id,
                "run_id": run_id,
                "state": "running",
                "phase": "starting",
                "error": None,
                "seconds": 0.0,
                "process": None,
                "cancelled": False,
            }
            worker = threading.Thread(
                target=self._work, args=(self.job, folder, hashes), daemon=False
            )
            self.job["thread"] = worker
            worker.start()
            return self.job_view()

    def _work(self, job: dict, folder: Path, hashes: dict) -> None:
        start = time.monotonic()
        process = None
        log_path = folder / "worker.log"
        try:
            env = os.environ.copy()
            env.update(
                {
                    "OPENBLAS_NUM_THREADS": "2",
                    "OMP_NUM_THREADS": "2",
                    "MKL_NUM_THREADS": "2",
                    "PYTHONUNBUFFERED": "1",
                }
            )
            with log_path.open("wb") as log:
                process = subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "garden.cli",
                        "run",
                        "--owned-parent",
                        "--output",
                        str(folder / "result"),
                        "--scratch",
                        str(folder / "stages"),
                        "--config",
                        str(folder / "settings.json"),
                    ],
                    cwd=ROOT,
                    env=env,
                    stdin=subprocess.PIPE,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )
                with self.lock:
                    job["process"] = process
                while process.poll() is None:
                    with self.lock:
                        cancelled = job["cancelled"] or self.closed
                    if cancelled or time.monotonic() - start > 120:
                        process.kill()
                        process.wait(timeout=10)
                        if cancelled:
                            raise InterruptedError(
                                "Analysis cancelled; accepted studies retained"
                            )
                        raise TimeoutError(
                            "Analysis exceeded the 120-second child budget"
                        )
                    text = log_path.read_text(encoding="utf-8", errors="replace")[
                        -65536:
                    ]
                    for line in reversed(text.splitlines()):
                        try:
                            item = decode(line.encode())
                            if isinstance(item, dict) and "phase" in item:
                                with self.lock:
                                    job["phase"] = item["phase"]
                                break
                        except ValueError:
                            continue
                    time.sleep(0.15)
                if process.returncode:
                    message = log_path.read_text(
                        encoding="utf-8", errors="replace"
                    ).splitlines()
                    raise ValueError(
                        message[-1] if message else "Analysis child failed"
                    )
            if implementation() != hashes:
                raise ValueError(
                    "Analysis source changed during execution; result was not accepted"
                )
            result = load_study(folder / "result", self.source["archive_sha256"])
            with self.lock:
                if job["cancelled"] or self.closed:
                    raise InterruptedError("Analysis cancelled before acceptance")
                if result["run_id"] != job["run_id"]:
                    raise ValueError("Worker result identity differs")
                target = self.state / "accepted" / result["run_id"]
                target.parent.mkdir(parents=True, exist_ok=True)
                (folder / "result").rename(target)
                self.studies[result["run_id"]] = result
                job["state"] = "complete"
        except InterruptedError as error:
            with self.lock:
                job["state"], job["error"] = "cancelled", str(error)
        except (
            OSError,
            ValueError,
            KeyError,
            TimeoutError,
            subprocess.SubprocessError,
        ) as error:
            with self.lock:
                job["state"], job["error"] = "failed", str(error)[:500]
        finally:
            if process and process.poll() is None:
                process.kill()
                process.wait(timeout=10)
            if process and process.stdin:
                process.stdin.close()
            with self.lock:
                job["seconds"] = time.monotonic() - start
                job["process"] = None
            shutil.rmtree(folder / "stages", ignore_errors=True)

    def cancel(self, job_id: str) -> dict:
        with self.lock:
            if not self.job or self.job["id"] != job_id:
                raise KeyError("Analysis job not found")
            if self.job["state"] == "running":
                self.job["cancelled"] = True
            return self.job_view()

    def close(self) -> None:
        with self.lock:
            self.closed = True
            worker = self.job.get("thread") if self.job else None
        if worker:
            worker.join(timeout=15)

    def export(self, run_id: str, indices: list[int], gene_index: int) -> bytes:
        study = self.study(run_id)
        if (
            not isinstance(indices, list)
            or len(indices) > 2700
            or any(
                type(i) is not int or not 0 <= i < len(self.barcodes) for i in indices
            )
            or len(set(indices)) != len(indices)
        ):
            raise ValueError("Cohort must contain unique source row indices")
        expression_data = self.gene(run_id, gene_index)
        accepted = {
            source: position for position, source in enumerate(study["qc"]["accepted"])
        }
        output = io.StringIO(newline="")
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(
            [
                "run_id",
                "source_row_1based",
                "barcode",
                "qc_pass",
                "exclusion_reasons",
                "total_umis",
                "detected_genes",
                "mitochondrial_percent",
                "cluster",
                "core",
                "gene_id",
                "gene_symbol",
                "gene_umis",
                "gene_log1p_per_10000",
            ]
        )
        for i in sorted(indices):
            j = accepted.get(i)
            writer.writerow(
                [
                    run_id,
                    i + 1,
                    self.barcodes[i],
                    j is not None,
                    ";".join(study["qc"]["exclusion_reasons"][i]),
                    study["qc"]["total_umis"][i],
                    study["qc"]["detected_genes"][i],
                    study["qc"]["mitochondrial_percent"][i],
                    study["clustering"]["labels"][j] if j is not None else "",
                    study["clustering"]["core"][j] if j is not None else "",
                    self.genes[gene_index]["id"],
                    self.genes[gene_index]["symbol"],
                    expression_data["raw_umis"][i],
                    expression_data["log_normalized"][i],
                ]
            )
        return output.getvalue().encode("utf-8")
