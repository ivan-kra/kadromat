"""Entry point (used for running from source and for PyInstaller)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kadromat.app import main  # noqa: E402

if __name__ == "__main__":
    main()
