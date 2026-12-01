"""`python -m pi_emulator` (run from tools/) and the PyInstaller entry point."""
import os
import sys

if __package__ in (None, ""):
    # Frozen executable / plain script: make `pi_emulator` and `pi_command` importable.
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.dirname(here))
    from pi_emulator.app import main
else:
    from .app import main

if __name__ == "__main__":
    sys.exit(main())
