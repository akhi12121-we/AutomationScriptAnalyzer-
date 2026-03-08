"""Entry point: run Streamlit UI (app.py)."""

import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    app = root / "app.py"
    subprocess.run([sys.executable, "-m", "streamlit", "run", str(app), *sys.argv[1:]])
