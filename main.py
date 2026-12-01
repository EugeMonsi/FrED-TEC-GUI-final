"""Inicia la GUI de control real de Al-FrED-0."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "gui"))

from arduino_gui import main

if __name__ == "__main__":
    main()
