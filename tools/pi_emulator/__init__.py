"""Laptop Pi emulator (WQ-076 Laptop Pi Emulator).

The bench laptop stands in for the Raspberry Pi on the Teensy's Ethernet link:
it sends the Pi's 22-byte and 33-byte command packets at 50 Hz from fixed
profiles, receives telemetry v4, applies the Pi's safety reactions, and logs
each run so that it correlates with the board's RLnnnn.BLG.  The command
encoder is tools/pi_command.py, shared with tools/hil_plant_sim.py.

Version 1.1 (WQ-077 Laptop Live EMS, D-148) adds the live EMS entries: the
Pi's own ROS 2 nodes (tools/pi_ros_nodes/) run under an in-process rclpy
stand-in (rosshim.py) behind the same sender and stop path, and each live run
records a rosbag2-layout MCAP (rosbag_mcap.py).

Version 1.2 (WQ-079 Bench Test Plans) adds test plans (plan.py,
data/test_plans.json): a whole bench session queued once and run step by
step through the single-run path, with plan.json, resume and plan-collect.

Version 1.3 adds the send-grid verdict (WQ-082 Bench Plan Validity, grid.py)
and the stall record (WQ-081 Emulator Node Clock, stalls.py: stalls.csv in
every run folder; the clock record in self-test and sidecar.json).

Operator procedure: docs/LAPTOP_PI_EMULATOR.md.  Stdlib only; Python 3.8+
(the SDP node also needs numpy and scipy).
"""

__version__ = "1.3.0"
