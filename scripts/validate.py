"""Run bounded local checks and retain their actual transcripts and source binding."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ruff", type=Path)
    args = parser.parse_args()
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError("npm must be installed before running checks")
    steps = [
        (
            "python-tests",
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        ),
        ("node-tests", [npm, "test"]),
        ("javascript-syntax", [npm, "run", "check"]),
        ("frontend-format", [npm, "run", "format:check"]),
        ("independent-reference", [sys.executable, "scripts/verify_reference.py"]),
        ("owner-loss", [sys.executable, "scripts/check_owner_loss.py"]),
    ]
    if args.ruff:
        paths = ["garden", "scripts", "tests", "serve.py"]
        steps.extend(
            [
                ("python-lint", [str(args.ruff), "check", *paths]),
                ("python-format", [str(args.ruff), "format", "--check", *paths]),
            ]
        )
    folder = ROOT / ".runtime/validation"
    folder.mkdir(parents=True, exist_ok=True)
    results = []
    env = {
        **os.environ,
        "PYTHONUTF8": "1",
        "OPENBLAS_NUM_THREADS": "2",
        "OMP_NUM_THREADS": "2",
    }
    for name, command in steps:
        start = time.monotonic()
        completed = subprocess.run(
            command, cwd=ROOT, env=env, capture_output=True, timeout=240
        )
        transcript = completed.stdout + completed.stderr
        (folder / f"{name}.log").write_bytes(transcript)
        result = {
            "name": name,
            "command": command,
            "exit_code": completed.returncode,
            "seconds": round(time.monotonic() - start, 3),
            "transcript_sha256": hashlib.sha256(transcript).hexdigest(),
            "tail": transcript.decode("utf-8", errors="replace")[-2600:],
        }
        results.append(result)
        print(
            json.dumps({k: result[k] for k in ["name", "exit_code", "seconds"]}),
            flush=True,
        )
        if completed.returncode:
            print(result["tail"], flush=True)
            break
    paths = [
        *sorted((ROOT / "garden").glob("*.py")),
        *sorted((ROOT / "scripts").glob("*.py")),
        *sorted((ROOT / "tests").glob("*.*")),
        *sorted((ROOT / "web").glob("*.*")),
        ROOT / "serve.py",
        ROOT / "run.py",
        ROOT / "core.js",
        ROOT / "app.js",
        ROOT / "worker.js",
        ROOT / "requirements.txt",
        ROOT / "package.json",
        ROOT / "package-lock.json",
    ]
    report = {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "passed": len(results) == len(steps)
        and all(x["exit_code"] == 0 for x in results),
        "checks": results,
        "source_sha256_lf": {
            p.relative_to(ROOT).as_posix(): hashlib.sha256(
                p.read_bytes().replace(b"\r\n", b"\n")
            ).hexdigest()
            for p in paths
            if p.is_file()
        },
        "scope": "Executed host checks. Actual Nextflow qualification and root browser workflows have separate evidence records; this runner does not claim to execute them.",
    }
    (ROOT / "evidence/local-checks.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
