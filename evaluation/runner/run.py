"""Run from the repository without installing dependencies: python evaluation/runner/run.py."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from byte_eval.runner import main

if __name__ == "__main__":
    raise SystemExit(main())
