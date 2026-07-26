"""
STAGE 5 - Real Simulator Integration
======================================
Goal: Provide ONE standard interface that both (a) the real, provided
Python simulator and (b) our Stage-2 identified model (as a fallback
stand-in) can be accessed through -- so that Stage 4's MPCController and
the Stage 6 scenario-testing script never need to know or care which one
is actually running underneath.

Per the challenge document, the real simulator's expected interface is:

    Q, WHP, FLP, BHP = simulator.step(choke_position)

i.e. a STATEFUL object where every call to `.step()` advances the well by
one control interval (Ts = 1 hr) using whatever choke_position you pass in,
and returns the four readings at that new point in time.

This file defines:
    PlantInterface        - abstract base (step, get_state_dict)
    RealSimulatorPlant     - thin adapter around the ACTUAL simulator
    ModelStandInPlant      - FALLBACK adapter around our Stage 2 model
    get_plant(...)         - factory that auto-detects which one to use

HOW TO PLUG IN THE REAL SIMULATOR
----------------------------------
Once you have the simulator file(s) from the challenge:
  1. Copy them into this `src/` folder (e.g. `simulator.py`), OR
  2. Note their path and call `get_plant(simulator_path="/path/to/simulator.py")`

`get_plant()` will then automatically use `RealSimulatorPlant` instead of
the model-based fallback -- no other code (controller, scenario tests)
needs to change.
"""

import importlib
import importlib.util
import numpy as np

import config
from stage3_prediction_engine import ProcessModel, OUTPUT_VARS


class PlantInterface:
    """Common interface every plant (real or stand-in) must implement."""

    def step(self, choke_pct):
        """Apply `choke_pct` for one control interval and return the new
        state as a dict: {OilRate_bbl_hr, WHP_psi, FLP_psi, BHP_psi}."""
        raise NotImplementedError

    def get_state_dict(self):
        """Return the most recent state dict without advancing time."""
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Real simulator adapter
# ---------------------------------------------------------------------------
class RealSimulatorPlant(PlantInterface):
    """
    Adapter around the ACTUAL simulator provided by the challenge.
    Assumes `simulator_obj.step(choke_position)` returns a 4-tuple
    (Q, WHP, FLP, BHP), exactly as documented in the challenge brief.
    """

    def __init__(self, simulator_obj):
        self.sim = simulator_obj
        self._last_state = None

    def step(self, choke_pct):
        choke_pct = float(np.clip(choke_pct, config.CHOKE_MIN, config.CHOKE_MAX))
        Q, WHP, FLP, BHP = self.sim.step(choke_pct)
        state = {"OilRate_bbl_hr": Q, "WHP_psi": WHP, "FLP_psi": FLP, "BHP_psi": BHP}
        self._last_state = state
        return state

    def get_state_dict(self):
        return self._last_state


# ---------------------------------------------------------------------------
# Fallback: Stage-2-identified model used recursively as a stand-in plant
# ---------------------------------------------------------------------------
class ModelStandInPlant(PlantInterface):
    """
    FALLBACK ONLY. Used when the real simulator is not available so that
    the controller and scenario tests can still be exercised end-to-end.
    Internally re-uses the same first-order model the controller's
    predictor is built from -- so it has ZERO model-plant mismatch by
    construction. Results obtained with this plant demonstrate the
    CONTROL LOGIC is correct, but are NOT a substitute for testing against
    the real simulator.
    """

    def __init__(self, model: ProcessModel, initial_choke, dt=None):
        self.model = model
        self.dt = dt or config.CONTROL_INTERVAL_HR
        self.current_choke = initial_choke
        self.actual_state = model.steady_state_all(initial_choke)  # assume pre-settled
        self._segment_start_state = dict(self.actual_state)
        self._t_since_change = 0.0

    def step(self, choke_pct):
        choke_pct = float(np.clip(choke_pct, config.CHOKE_MIN, config.CHOKE_MAX))
        if choke_pct != self.current_choke:
            self._segment_start_state = dict(self.actual_state)
            self._t_since_change = 0.0
            self.current_choke = choke_pct
        self._t_since_change += self.dt
        self.actual_state = self.model.predict_at_horizon(
            self._segment_start_state, self.current_choke, self._t_since_change
        )
        return self.actual_state

    def get_state_dict(self):
        return self.actual_state


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------
def get_plant(initial_choke=10.0, model=None,
              simulator_module_name="simulator", simulator_path=None,
              verbose=True):
    """
    Try to obtain the REAL simulator; fall back to the model stand-in if
    it isn't available.

    Search order:
      1. `simulator_path` (explicit .py file path), if given.
      2. `import <simulator_module_name>` (default: "simulator") -- e.g.
         drop the provided simulator.py into this src/ folder.
      3. Fallback: ModelStandInPlant (with a clear warning).
    """
    model = model or ProcessModel()

    if simulator_path:
        spec = importlib.util.spec_from_file_location("real_simulator", simulator_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sim_obj = _resolve_simulator_object(mod)
        if verbose:
            print(f"[stage5] Loaded REAL simulator from path: {simulator_path}")
        return RealSimulatorPlant(sim_obj)

    try:
        mod = importlib.import_module(simulator_module_name)
        sim_obj = _resolve_simulator_object(mod)
        if verbose:
            print(f"[stage5] Loaded REAL simulator via `import {simulator_module_name}`")
        return RealSimulatorPlant(sim_obj)
    except ImportError:
        if verbose:
            print(f"[stage5] WARNING: real simulator module '{simulator_module_name}' not "
                  f"found on the path. Falling back to the Stage-2 identified model as a "
                  f"STAND-IN plant. This is only a placeholder for development/testing -- "
                  f"replace with the real simulator (see this file's docstring) before "
                  f"trusting the results.")
        return ModelStandInPlant(model, initial_choke)


def _resolve_simulator_object(mod):
    """
    Best-effort auto-detection of the actual simulator object inside the
    provided module, covering the shapes we're likely to see:
      1. module.simulator            -- an already-instantiated object with .step()
      2. module.Simulator() / module.WellSimulator()  -- a class to instantiate
      3. module itself                -- has a module-level .step() function
    Raises a clear error (instead of a confusing AttributeError deep in
    RealSimulatorPlant.step) if none of these match, so it's obvious what
    to fix.
    """
    if hasattr(mod, "simulator") and hasattr(mod.simulator, "step"):
        return mod.simulator
    for cls_name in ("Simulator", "WellSimulator", "ChokeSimulator", "ProcessSimulator"):
        cls = getattr(mod, cls_name, None)
        if cls is not None and callable(cls):
            instance = cls()
            if hasattr(instance, "step"):
                return instance
    if hasattr(mod, "step") and callable(mod.step):
        return mod
    raise AttributeError(
        "[stage5] Could not find a usable simulator interface in the provided module. "
        "Expected one of: `module.simulator.step(choke)`, a `Simulator`/`WellSimulator` "
        "class to instantiate, or a module-level `step(choke)` function. Open the real "
        "simulator file and check what it actually exposes, then adjust "
        "_resolve_simulator_object() in stage5_plant_interface.py accordingly."
    )


def _demo():
    plant = get_plant(initial_choke=30.0)
    print("\nPlant type in use:", type(plant).__name__)
    for choke in [30, 32, 35]:
        state = plant.step(choke)
        print(f"  choke={choke:>3}%  ->  {state}")


if __name__ == "__main__":
    _demo()
