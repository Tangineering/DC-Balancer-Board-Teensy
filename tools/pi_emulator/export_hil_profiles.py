"""Export the HIL leg profiles the laptop Pi emulator plays (WQ-076).

Run from the repository with the stdlib interpreter:

    .venv_hil/Scripts/python.exe tools/pi_emulator/export_hil_profiles.py
    .venv_hil/Scripts/python.exe tools/pi_emulator/export_hil_profiles.py --check

It reads tools/hil_plant_sim.py SCENARIOS and writes
tools/pi_emulator/data/hil_profiles.json, the profile DATA of the legs below
(speed profile, Run-entry and Run-exit times, timeline, look-ahead default and
fault hooks).  The emulator does not import hil_plant_sim.py (17 000 lines with
the plant models), so the data is exported once and committed; `--check` (and a
test in tools/test_pi_emulator.py) fails when the file and the simulator differ.
The command ENCODER is never copied: both sides import tools/pi_command.py.

Only legs whose commands are meaningful on the real bench are exported: the
hold-5050 legs (a constant 0.50 share, charge_goal 0) and the share-step
timeline.  A timeline with a charge_goal above 0 is refused (WQ-076: the
emulator sends charge_goal 0).
"""

import argparse
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
OUT = os.path.join(HERE, "data", "hil_profiles.json")

# (leg, title).  hold-5050 legs export their ems_v_profile; timeline legs their
# pi_timeline.
LEGS = (
    ("ems-drive-cycle", "HIL ems-drive-cycle: 58 s accelerate / cruise / stop"),
    ("drive-ripple-meas-ff", "HIL drive-ripple speeds 1.0/1.5/2.2/2.7 m/s + 0->2 m/s step "
                             "(bench: a plain speed profile; the ripple is a HIL injection)"),
    ("exact-tick", "HIL exact-tick: 1.5 m/s cruise, 15 s"),
    ("purge-dip", "HIL purge-dip speed: 1.2 m/s cruise, 8 s (bench: a plain cruise; the "
                  "purge is a HIL stimulus)"),
    ("lookahead-fallback", "HIL lookahead-fallback: 1.5 m/s cruise with drop/late/22-byte faults"),
    ("share-step", "HIL share-step: 50 Hz ramp to 2.7 m/s, share 0.50 -> 0.70"),
)


def build():
    sys.path.insert(0, TOOLS)
    import hil_plant_sim as hil
    out = {"format": 1,
           "source": "tools/hil_plant_sim.py SCENARIOS (exported by "
                     "tools/pi_emulator/export_hil_profiles.py)",
           "run_entry_s": hil.EMS_RUN_ENTRY_S,
           "legs": {}}
    for name, title in LEGS:
        meta = hil.SCENARIOS[name]
        leg = {"title": title, "duration_s": float(meta["duration_s"]),
               "lookahead": bool(meta.get("pi_lookahead", False)),
               "la_faults": meta.get("pi_lookahead_faults") or None}
        if meta.get("ems") is not None:
            if meta["ems"] != "hold-5050":
                raise ValueError("%s: only hold-5050 legs are exported" % name)
            exit_s = meta.get("ems_run_exit_s")
            leg["kind"] = "policy"
            leg["v_profile"] = [[float(t), float(v)] for t, v in meta["ems_v_profile"]]
            leg["run_exit_s"] = float(hil.EMS_RUN_EXIT_S if exit_s is None else exit_s)
            leg["share"] = 0.50          # ems_hold_5050's constant split
        else:
            tl = meta["pi_timeline"]
            for t, fields in tl:
                if float(fields.get("charge_goal", 0.0)) > 0.0:
                    raise ValueError("%s: timeline sets charge_goal > 0" % name)
            leg["kind"] = "timeline"
            leg["timeline"] = [[float(t), dict(fields)] for t, fields in tl]
        out["legs"][name] = leg
    return out


def dumps(obj):
    return json.dumps(obj, indent=1, sort_keys=True) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="exit 1 when the committed file differs from the simulator")
    args = ap.parse_args(argv)
    text = dumps(build())
    if args.check:
        try:
            with io.open(OUT, encoding="utf-8") as fh:
                cur = fh.read()
        except OSError:
            cur = None
        if cur != text:
            print("hil_profiles.json is OUT OF DATE: run this tool without --check")
            return 1
        print("hil_profiles.json matches tools/hil_plant_sim.py")
        return 0
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with io.open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print("wrote %s (%d legs)" % (OUT, len(LEGS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
