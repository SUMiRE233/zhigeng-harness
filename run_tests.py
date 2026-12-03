"""Run the whole stdlib unittest suite in one command.

The tests live in per-feature directories without __init__.py, so a single
`python -m unittest discover -s tests` only finds tests/test_duet.py.
This runner discovers each directory explicitly and reports a total.
"""
from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
TESTS = ROOT / "tests"


def main() -> int:
    targets = [TESTS]
    targets += sorted(p for p in TESTS.iterdir() if p.is_dir() and not p.name.startswith("__"))
    total = 0
    failed: list[str] = []
    for target in targets:
        cmd = [sys.executable, "-m", "unittest", "discover", "-s", str(target), "-p", "test_*.py"]
        proc = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
        out = proc.stdout + proc.stderr
        ran = ""
        for line in out.splitlines():
            if line.startswith("Ran ") and " test" in line:
                ran = line
        if ran:
            total += int(ran.split()[1])
        status = "OK" if proc.returncode == 0 else "FAILED"
        print(f"{target.relative_to(ROOT)} :: {status} :: {ran or 'no tests'}")
        if proc.returncode != 0:
            failed.append(str(target.relative_to(ROOT)))
            print(out[-2000:])
    print(f"\nTOTAL: {total} tests; {'all green' if not failed else 'failed: ' + ', '.join(failed)}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
