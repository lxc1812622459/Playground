"""Backward-compatible entry point for the shared local validator."""
from pathlib import Path
import runpy
if __name__=="__main__":
    runpy.run_path(str(Path(__file__).with_name("preflight.py")),run_name="__main__")
