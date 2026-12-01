"""Laptop Pi emulator (WQ-076 Laptop Pi Emulator).

The bench laptop stands in for the Raspberry Pi on the Teensy's Ethernet link:
it sends the Pi's 22-byte and 33-byte command packets at 50 Hz from fixed
profiles, receives telemetry v4, applies the Pi's safety reactions, and logs
each run so that it correlates with the board's RLnnnn.BLG.  The command
encoder is tools/pi_command.py, shared with tools/hil_plant_sim.py.

Operator procedure: docs/LAPTOP_PI_EMULATOR.md.  Stdlib only; Python 3.8+.
"""

__version__ = "1.0.0"
