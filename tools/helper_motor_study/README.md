# Helper motor study: simulation scripts

These scripts reproduce the results of `docs/modeling/helper_motor_friction_estimator_20261123.md`.
They are exploration models, not firmware tooling. No test suite covers them.

## 1. Requirements

The scripts need Python 3 with numpy. `envelope/creep.py`, `envelope/margins.py` and
`envelope/steps.py` also need scipy. The repository `.venv_hil` does not have numpy; use a
numpy-capable interpreter such as miniforge. Each script finds `tools/ftp75_profile.py` and its
sibling modules from its own location, so the working directory does not matter. Each script
writes its outputs (`.pkl`, `.npy`) beside itself. These outputs are ignored by git.

## 2. Contents

### 2.1 `estimator/` (note §4–6)

- `friction_est_sim.py`: the closed-loop plant, PI drive loop and RLS friction estimator.
  `run(...)` returns the per-cycle residual and regen share. Run as a script, it runs the
  baseline configurations and saves `fe_results.npy`.
- `coast_check.py`: the non-circular coast-down validation (note §6.3). It reads
  `fe_results.npy`, so run `friction_est_sim.py` first.
- `bias_hunt.py`, `sweep2.py`, `sweep3.py`: the estimator variant sweeps of note Table 2 and §6.2.
- `results/fe_main.txt`: the baseline output.

### 2.2 `clearpath/` (note §7)

- `clearpath_helper_sim.py`: `friction_est_sim.py` plus a ClearPath helper model
  (`run(..., cp=dict)`). `cp=None` reproduces `estimator/friction_est_sim.py` exactly.
- `runs.py`: the cases of note Table 6.
- `sizing.py`: the coupling sizing of note Table 3.

### 2.3 `loadcell/` (note §7.10)

- `lc_sim.py`: `clearpath_helper_sim.py` plus a load-cell model (`run(..., lc=dict)`): cell
  latency, noise, gain, drift, creep and play; zeroing at boot or at stops; the integral force
  trim; and the cogging detent phase `cp['cog_ph']`. `lc=None` reproduces
  `clearpath/clearpath_helper_sim.py` exactly.
- `cases.py`: the cases of note Table 7. Run it with case names as arguments, or with none for all
  47 cases. It merges its results into `results/results.json`.
- `diag.py`: the single-factor runs behind the leak figures of note §7.10.2. It imports
  `cases.py` and merges into the same file.
- `results/results.json`: every case result that the note quotes.

### 2.4 `envelope/` (note §8)

- `env_sim.py`, `env_sim2.py`: `friction_est_sim.py` plus the runaway mechanisms, the detuned
  drive loops and the acceleration detector. `env='none'` reproduces the original model exactly.
  `env_sim2.py` is a superset of `env_sim.py`.
- `common.py`, `drives.py`: the estimator variants, the drive-loop sets and the report row format.
- `base.py`, `base2.py`, `margins.py`, `where.py`, `signcheck.py`: no-envelope baselines and
  offline margin analysis.
- `step_tune.py`, `steps.py`: drive-loop detuning to the fw v37 step response, and the step
  sequence.
- `mech.py`: the mechanism comparison of note Table 8.
- `sweep_env.py`, `sweep_sum.py`: the bounds sweep of note §8.3 (610 runs) and its summary.
- `steps_env.py`: the envelope on the step sequence.
- `accdet.py`: the acceleration-detector variants of note §8.5.
- `creep.py`: the creep equilibrium of note §8.4. It reads `mech.pkl`, so run `mech.py` first.
- `results/`: the text outputs of `mech.py`, `sweep_env.py`, `steps_env.py` and `accdet.py`.

## 3. Run time

The multiprocessing scripts use at most 8 worker processes, so that the host stays usable. One
1000 s simulation takes about 5–20 s of CPU time. `sweep_env.py` runs 610 simulations, so it
takes several tens of minutes on 8 workers. The `base*.pkl` outputs record 1 ms arrays and are
about 300 MB each.

## 4. Model limits

The encoder model has 180 slots on a 0.076 m radius. The bench disc has 90 slots on a 0.0762 m
radius. The drive loop is a PI stand-in for the fw v37 Youla law. The note §11 lists the other
assumptions.
