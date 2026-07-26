"""
STAGE 3 - Prediction Engine
============================
Goal: Turn the model identified in Stage 2 (model_parameters.json) into a
reusable PREDICTOR: given the current process state and a candidate choke
position, predict future Q, WHP, FLP, BHP -- WITHOUT calling the real
simulator. This is the "internal model" a Model Predictive Controller (MPC)
needs to evaluate candidate control moves before committing to one.

Model form (per output variable y in {Q, WHP, FLP, BHP}):

    y_ss(choke) = a * choke + b                     (steady-state gain, Stage 2)
    y(t)        = y_prev + (y_ss(choke) - y_prev) * (1 - exp(-t / tau))

where:
    y_prev = the LAST KNOWN ACTUAL value of y (measured at the moment the
             candidate choke move is applied)
    t      = time elapsed since the candidate choke move was applied (hr)
    tau    = the identified time constant for that variable

This lets us ask two kinds of questions:
    1. predict_at_horizon(...)  -> "what will y be H hours after this move?"
    2. predict_trajectory(...)  -> "what is the full y(t) curve over the
                                    next H hours?" (used for plotting /
                                    more careful constraint checking)
"""

import os
import json
import numpy as np

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MODEL_PATH = os.path.join(THIS_DIR, "..", "outputs", "model_parameters.json")

OUTPUT_VARS = ["OilRate_bbl_hr", "WHP_psi", "FLP_psi", "BHP_psi"]


class ProcessModel:
    """Wraps the Stage-2-identified first-order-plus-gain model and exposes
    prediction methods used by the Stage 4 controller."""

    def __init__(self, model_path=DEFAULT_MODEL_PATH):
        with open(model_path, "r") as f:
            self.params = json.load(f)["variables"]

    # -- steady state --------------------------------------------------
    def steady_state(self, var, choke):
        """Predicted steady-state value of `var` if the well is held at
        `choke` (%) forever."""
        p = self.params[var]
        return p["gain_a"] * choke + p["gain_b"]

    def steady_state_all(self, choke):
        return {var: self.steady_state(var, choke) for var in OUTPUT_VARS}

    # -- inverse steady state (choke needed for a target Q) -------------
    def choke_for_target(self, var, target_value):
        """Inverse of the gain model: what choke position would (in
        steady state) produce `target_value` for `var`? Useful to know
        directly what choke the target oil rate requires."""
        p = self.params[var]
        return (target_value - p["gain_b"]) / p["gain_a"]

    # -- single-point-in-time prediction ---------------------------------
    def predict_at_horizon(self, current_state, candidate_choke, horizon_hr):
        """
        Predict the value of every output variable `horizon_hr` hours after
        applying `candidate_choke` (held constant), starting from
        `current_state` (dict of actual current readings).
        """
        preds = {}
        for var in OUTPUT_VARS:
            y_prev = current_state[var]
            yss = self.steady_state(var, candidate_choke)
            tau = self.params[var]["tau_hr"]
            preds[var] = y_prev + (yss - y_prev) * (1 - np.exp(-horizon_hr / tau))
        return preds

    # -- full trajectory (for plotting / thorough constraint checks) ----
    def predict_trajectory(self, current_state, candidate_choke, horizon_hr, dt=1.0):
        """
        Predict the trajectory of every output variable at times
        t = 0, dt, 2*dt, ..., horizon_hr after applying `candidate_choke`.
        Returns dict: var -> np.array of predicted values, and the time
        vector used.
        """
        t = np.arange(0, horizon_hr + 1e-9, dt)
        traj = {}
        for var in OUTPUT_VARS:
            y_prev = current_state[var]
            yss = self.steady_state(var, candidate_choke)
            tau = self.params[var]["tau_hr"]
            traj[var] = y_prev + (yss - y_prev) * (1 - np.exp(-t / tau))
        return t, traj

    # -- single control-interval step (used to drive the closed loop when
    #    no real simulator is available yet -- see stage4_demo) ----------
    def step(self, current_state, choke_applied_since_last_change, choke,
              t_since_choke_change, dt=1.0):
        """
        Advance the model by one control interval `dt`, given that the
        choke has been held at `choke` since `t_since_choke_change` hours
        ago (relative to the reference state `current_state` which was the
        actual value AT the moment the choke was last changed).
        Returns the predicted state at (t_since_choke_change + dt).
        """
        return self.predict_at_horizon(current_state, choke, t_since_choke_change + dt)


def _demo():
    """Quick sanity check when running this file directly."""
    model = ProcessModel()
    current_state = {
        "OilRate_bbl_hr": 93.6, "WHP_psi": 268.9, "FLP_psi": 188.6, "BHP_psi": 3131.9,
    }  # matches end of the choke=30% segment from Stage 1 data
    print("Steady state at choke=55%:", model.steady_state_all(55))
    print("Choke needed for target Q=150 bbl/hr:",
          round(model.choke_for_target("OilRate_bbl_hr", 150), 2), "%")

    preds = model.predict_at_horizon(current_state, candidate_choke=55, horizon_hr=10)
    print("\nPrediction 10 hr after moving choke 30% -> 55%:")
    for var, val in preds.items():
        print(f"  {var:16s} = {val:.2f}")


if __name__ == "__main__":
    _demo()
