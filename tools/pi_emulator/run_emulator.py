"""Fallback launcher: run the laptop Pi emulator as a plain script (WQ-076).

    py -3 pi_emulator\run_emulator.py            (the launcher screen)
    py -3 pi_emulator\run_emulator.py self-test

Works from the repository (tools/pi_emulator/run_emulator.py) and from the
release folder (fallback/pi_emulator/run_emulator.py), where pi_command.py sits
next to the pi_emulator folder.  Stdlib only; Python 3.8 or newer.
"""
import os
import sys

if sys.version_info < (3, 8):
    sys.stderr.write("The Pi emulator needs Python 3.8 or newer (this is %s).\n"
                     % sys.version.split()[0])
    sys.exit(2)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pi_emulator.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
