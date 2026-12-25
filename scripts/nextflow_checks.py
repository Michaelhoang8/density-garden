"""Execute actual offline Nextflow cold/resume/change/failure runs in an owned container."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import shutil
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "density-garden-pipeline:26.10.0"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish-baseline", action="store_true")
    args = parser.parse_args()
    run = ROOT / ".runtime" / ("nextflow-check-" + uuid.uuid4().hex[:12])
    run.mkdir(parents=True)
    evidence = ROOT / ".runtime/nextflow"
    evidence.mkdir(parents=True, exist_ok=True)
    results = []
    accepted_hash = None
    for label, extra in [
        ("cold", []),
        ("resume", ["-resume"]),
        ("radius-change", ["-resume", "--epsilon", "8"]),
        ("corrupt-source", ["-resume", "--archive", "/run/corrupt.tar.gz"]),
    ]:
        if label == "corrupt-source":
            data = bytearray(
                (ROOT / "sources/pbmc3k/filtered-counts.tar.gz").read_bytes()
            )
            data[-1] ^= 1
            (run / "corrupt.tar.gz").write_bytes(data)
        name = "density-garden-" + uuid.uuid4().hex[:12]
        command = [
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--cpus",
            "2",
            "--memory",
            "1400m",
            "--network",
            "none",
            "--mount",
            f"type=bind,source={ROOT},target=/workspace,readonly",
            "--mount",
            f"type=bind,source={run},target=/run",
            IMAGE,
            "run",
            "/workspace/workflow/main.nf",
            "-ansi-log",
            "false",
            "-with-trace",
            f"/run/{label}.tsv",
            "-work-dir",
            "/run/work",
            *extra,
        ]
        try:
            completed = subprocess.run(
                command, cwd=ROOT, capture_output=True, timeout=240
            )
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["docker", "stop", "--time", "5", name], capture_output=True, timeout=15
            )
            raise
        transcript = completed.stdout + completed.stderr
        (run / (label + ".log")).write_bytes(transcript)
        trace_path = run / (label + ".tsv")
        rows = (
            list(
                csv.DictReader(
                    io.StringIO(trace_path.read_text(encoding="utf-8")), delimiter="\t"
                )
            )
            if trace_path.exists()
            else []
        )
        statuses = {row["name"]: row["status"] for row in rows}
        if label == "corrupt-source":
            assert (
                completed.returncode != 0
                and "Source archive integrity failure"
                in transcript.decode(errors="replace")
            ), transcript.decode(errors="replace")[-3000:]
            assert sha(run / "results/analysis/study.json") == accepted_hash, (
                "Failed source run changed the previous output"
            )
        else:
            assert completed.returncode == 0, transcript.decode(errors="replace")[
                -5000:
            ]
            if label == "cold":
                assert len(rows) == 6 and set(statuses.values()) == {"COMPLETED"}, (
                    statuses
                )
            elif label == "resume":
                assert len(rows) == 6 and set(statuses.values()) == {"CACHED"}, statuses
                assert sha(run / "results/analysis/study.json") == accepted_hash
            else:
                assert (
                    statuses.get("DENSITY") == "COMPLETED"
                    and sum(x == "CACHED" for x in statuses.values()) == 5
                ), statuses
            accepted_hash = sha(run / "results/analysis/study.json")
            target = run / (label + "-result")
            shutil.copytree(run / "results/analysis", target)
            if label == "cold" and args.publish_baseline:
                destination = ROOT / "studies/baseline"
                destination.mkdir(parents=True, exist_ok=True)
                for file in target.iterdir():
                    shutil.copyfile(file, destination / file.name)
        results.append(
            {
                "case": label,
                "exit_code": completed.returncode,
                "statuses": statuses,
                "trace_sha256": sha(trace_path) if trace_path.exists() else None,
                "log_sha256": sha(run / (label + ".log")),
                "output_sha256": accepted_hash,
            }
        )
        print(json.dumps(results[-1]), flush=True)
        if trace_path.exists():
            shutil.copyfile(trace_path, evidence / ("nextflow-" + label + ".tsv"))
    image = json.loads(subprocess.check_output(["docker", "image", "inspect", IMAGE]))[
        0
    ]
    record = {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "nextflow": "26.10.0",
        "nextflow_distribution_sha256": "c6e54be98b86b67d9f4fe994c2d87748d2de3c70bbcac2e594dd9ccdc78fb72b",
        "container_image_id": image["Id"],
        "resource_limits": {"cpus": 2, "memory": "1400m", "network": "none"},
        "runs": results,
        "fault_scope": "One authored archive-byte mutation; no publisher data changed. This is process failure/cache evidence, not a machine power-loss experiment.",
        "source_sha256": {
            p.relative_to(ROOT).as_posix(): hashlib.sha256(
                p.read_bytes().replace(b"\r\n", b"\n")
            ).hexdigest()
            for p in [
                *sorted((ROOT / "garden").glob("*.py")),
                ROOT / "workflow/main.nf",
                ROOT / "workflow/nextflow.config",
                ROOT / "requirements.txt",
            ]
        },
    }
    (evidence / "nextflow-execution.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
