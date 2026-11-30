"""Kill an owned test supervisor and observe its private-pipe child stop."""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check() -> dict:
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        child_code = "from garden.cli import watch_parent; import time; watch_parent(); print('guard ready',flush=True); time.sleep(60)"
        owner_code = "import subprocess,sys,time; from pathlib import Path; d=Path(sys.argv[1]); log=(d/'child.log').open('wb'); p=subprocess.Popen([sys.executable,'-c',sys.argv[2]],stdin=subprocess.PIPE,stdout=log,stderr=log); (d/'pid').write_text(str(p.pid)); time.sleep(60)"
        owner = subprocess.Popen(
            [sys.executable, "-c", owner_code, str(folder), child_code],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        child_pid = None
        handle = None
        start_token = None
        kernel = None

        def linux_state():
            try:
                fields = (
                    Path(f"/proc/{child_pid}/stat")
                    .read_text()
                    .split(") ", 1)[1]
                    .split()
                )
                return fields[0], fields[19]
            except FileNotFoundError:
                return None, None

        def alive():
            if os.name == "nt":
                return kernel.WaitForSingleObject(handle, 0) == 258
            state, token = linux_state()
            return state not in {None, "Z"} and token == start_token

        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if (
                    (folder / "pid").exists()
                    and (folder / "child.log").exists()
                    and b"guard ready" in (folder / "child.log").read_bytes()
                ):
                    break
                if owner.poll() is not None:
                    raise AssertionError(
                        "Test supervisor exited before child readiness"
                    )
                time.sleep(0.05)
            else:
                raise AssertionError("Child parent-lease guard did not become ready")
            child_pid = int((folder / "pid").read_text())
            if os.name == "nt":
                kernel = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel.OpenProcess.restype = ctypes.c_void_p
                kernel.OpenProcess.argtypes = [
                    ctypes.c_ulong,
                    ctypes.c_int,
                    ctypes.c_ulong,
                ]
                kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
                kernel.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
                kernel.CloseHandle.argtypes = [ctypes.c_void_p]
                handle = kernel.OpenProcess(0x100000 | 0x1, False, child_pid)
                assert handle, "Could not bind child process handle"
            else:
                _, start_token = linux_state()
            assert alive()
            started = time.monotonic()
            owner.kill()
            owner.wait(timeout=5)
            while alive() and time.monotonic() - started < 5:
                time.sleep(0.02)
            assert not alive(), "Analysis child survived lost supervisor pipe"
            return {
                "passed": True,
                "platform": sys.platform,
                "owner_was_killed": True,
                "child_terminated": True,
                "seconds_after_owner_kill": time.monotonic() - started,
                "scope": "Controlled sleeping child using the exact service parent-pipe guard. The separate service tests execute real analysis cancellation and QC failure. No physical machine-crash claim.",
            }
        finally:
            if owner.poll() is None:
                owner.kill()
                owner.wait(timeout=5)
            if (
                child_pid
                and ((os.name == "nt" and handle) or (os.name != "nt" and start_token))
                and alive()
            ):
                if os.name == "nt":
                    kernel.TerminateProcess(handle, 99)
                    kernel.WaitForSingleObject(handle, 5000)
                else:
                    os.kill(child_pid, 9)
            if handle:
                kernel.CloseHandle(handle)


if __name__ == "__main__":
    result = check()
    output = ROOT / "evidence/owner-loss.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(result))
