"""Reconcile native browser exports with raw counts and accepted artifact storage."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from verify_reference import ROOT, verify


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, default=ROOT / ".runtime/review")
    args = parser.parse_args()
    exported = ROOT / "evidence/browser-radius-study.json"
    value = json.loads(exported.read_text(encoding="utf-8"))
    accepted = args.state / "accepted" / value["run_id"]
    original = accepted / "study.json"
    assert json.loads(original.read_text(encoding="utf-8")) == value
    manifest = json.loads((accepted / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["run_id"] == value["run_id"]
    for name, entry in manifest["files"].items():
        assert Path(name).name == name
        path = accepted / name
        assert path.stat().st_size == entry["bytes"]
        assert sha(path) == entry["sha256"]
    reports = {}
    for label, filename in [
        ("cluster_2", "browser-cluster-2.csv"),
        ("mitochondrial_exclusions", "browser-mito-exclusions.csv"),
    ]:
        report = verify(exported, ROOT / "evidence" / filename)
        actual = report["cohort_csv"]["source_indices_zero_based"]
        if label == "cluster_2":
            expected = [
                source
                for source, cluster in zip(
                    value["qc"]["accepted"], value["clustering"]["labels"], strict=True
                )
                if cluster == 1
            ]
        else:
            expected = [
                i
                for i, reasons in enumerate(value["qc"]["exclusion_reasons"])
                if "mitochondrial_fraction" in reasons
            ]
        assert actual == expected, "Export is not the complete named cohort"
        reports[label] = report
    result = {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "run_id": value["run_id"],
        "download_sha256": sha(exported),
        "accepted_study_sha256": sha(original),
        "accepted_manifest_sha256": sha(accepted / "manifest.json"),
        "semantic_json_equality": True,
        "storage": "Immutable accepted directory; no SQLite database is used.",
        "cohorts": reports,
        "scope": "Actual root-browser downloads, independently re-read original publisher counts, complete named cohorts, and the exact local accepted artifact. Download key ordering differs from the stored pretty JSON; semantic equality and canonical receipt links are verified.",
    }
    target = ROOT / "evidence/browser-export-verification.json"
    target.write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        json.dumps(
            {
                "passed": True,
                "run_id": value["run_id"],
                "semantic_json_equality": True,
                "cohort_rows": {
                    key: report["cohort_csv"]["rows"] for key, report in reports.items()
                },
            }
        )
    )


if __name__ == "__main__":
    main()
