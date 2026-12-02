# Change Request: `drive_cycle_node_newbuild.py` early exits return two values

**To:** Author of the Raspberry Pi energy-management software, scaled FCHEV platform
**From:** Ricky Tan
**Date:** 2026-12-02
**Subject:** `_get_current()` returns a 2-tuple on two paths; `_publish()` unpacks three

---

## 1. Summary

In `EMS/ROS2/drive_cycle_node_newbuild.py` (copy in this repository:
`references/EMS/Pi_2026-11-03/EMS/ROS2/drive_cycle_node_newbuild.py`), the 2026-10-29 road-load
change made `_get_current()` return three values, `(v, P, P_mech)`, and `_publish()` unpacks
three:

```python
v_ref, P_dem, P_mech = self._get_current(elapsed)
```

The two early exits of `_get_current()` still return two values:

```python
if t <= 0:
    return 0.0, 0.0
if t >= times[-1]:
    return 0.0, 0.0
```

If `_publish()` ever calls `_get_current()` with `elapsed == 0.0` exactly, the node raises
`ValueError: not enough values to unpack (expected 3, got 2)` and dies. The second exit is
unreachable from `_publish()`, because `_publish()` returns first when
`elapsed >= self._total_s` and `_total_s` equals `times[-1]`.

## 2. Where it was seen

The laptop Pi emulator runs these node files unmodified. In the bench test plan `fw39-bench`
on 2026-12-01 and 2026-12-02, the drive-cycle node died 3.01 s after start, at the end of its
3.0 s `start_delay`, on five of six attempts. The emulator ran on Windows Python 3.12. Its
`time.monotonic()` advances in steps of about 15.6 ms. The 20 Hz timer's 60th tick falls a few
milliseconds after `_start_t`, inside the same clock step, so `elapsed` read exactly 0.0.

On the Pi, `time.monotonic()` has nanosecond resolution and `elapsed` is a few microseconds
positive at that tick, so the defect is latent there. The emulator now gives the nodes a
sub-microsecond clock (`tools/pi_emulator/live.py`, `pi_time_module()`), which hides the defect
the same way.

## 3. Requested change

Make both early exits return three values:

```python
if t <= 0:
    return 0.0, 0.0, 0.0
if t >= times[-1]:
    return 0.0, 0.0, 0.0
```

Also update the docstring, which still says `Returns (v_ref, P_demand)`.

## 4. After the change

When the fixed file is copied into this repository, `tools/test_pi_live.py`
`test_drive_cycle_node_still_dies_at_elapsed_exactly_zero` fails on purpose. Delete that test,
re-copy the file into `tools/pi_ros_nodes/`, and update its SHA-256 in `SOURCES.json`. Keep the
emulator's clock.
