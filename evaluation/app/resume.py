"""Thin CLI entry; existing ask/history/open-citation remain available."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from byte_app.resume_cli import main

if __name__ == "__main__": raise SystemExit(main())
