"""
STAGE 4 - Predictive Controller Core Logic (Simplified MPC)
=============================================================
Goal: At every control interval, using ONLY the Stage 3 predictor (never
the real process directly), decide the next choke position such that:
    1. WHP, FLP, BHP are predicted to stay within their safe limits
       (config.SAFE_LIMITS) -- both right now and at the prediction
       horizon.
    2. The choke movement itself respects the ramp-rate limit
       (config.MAX_RAMP_PER_STEP) and absolute limits (0-100%).
    3. Among all candidates that satisfy (1) and (2), the one that gets
       closest to the TARGET oil rate is chosen.
    4. If NO candidate can safely reach the target, the controller falls
       back to the safe candidate that maximizes oil rate (this handles
       the "infeasible target" scenario correctly: settle at the maximum
       achievable *safe* production rate, never violate a constraint).

This is a "brute-force candidate evaluation" MPC as explicitly allowed by
the challenge statement -- no optimization library required.
"""

import numpy as np

import config
from stage3_prediction_engine import ProcessModel, OUTPUT_VARS

Q_VAR = "OilRate_bbl_hr"


class MPCController:
    def __init__(self, model: ProcessModel,
                 safe_limits=None,
                 choke_min=None, choke_max=None,
                 max_ramp=None, candidate_step=None,
                 horizon_hr=None):
        self.model = model
        # By default the controller plans against the EFFECTIVE (tightened)
        # envelope -- config.SAFE_LIMITS shrunk inward by config.SAFETY_MARGIN
        # -- so that Stage-2 model prediction error can never push the well
        # past the TRUE hard limit. Pass safe_limits explicitly to override
        # (e.g. tests that want to check against the raw hard limits).
        self.safe_limits = safe_limits or config.EFFECTIVE_LIMITS
        self.choke_min = choke_min if choke_min is not None else config.CHOKE_MIN
        self.choke_max = choke_max if choke_max is not None else config.CHOKE_MAX
        self.max_ramp = max_ramp if max_ramp is not None else config.MAX_RAMP_PER_STEP
        self.candidate_step = candidate_step if candidate_step is not None else config.CANDIDATE_STEP
        self.horizon_hr = horizon_hr if horizon_hr is not None else config.PREDICTION_HORIZON_HR

    # ------------------------------------------------------------------
    def generate_candidates(self, current_choke):
        """All choke positions reachable in ONE control step, respecting
        the ramp-rate limit and absolute [0, 100] bounds."""
        raw = np.arange(current_choke - self.max_ramp,
                         current_choke + self.max_ramp + 1e-9,
                         self.candidate_step)
        clipped = np.clip(raw, self.choke_min, self.choke_max)
        candidates = sorted(set(round(c, 6) for c in clipped))
        return candidates

    # ------------------------------------------------------------------
    def is_safe(self, predicted_state, current_state):
        """
        A candidate is considered safe if BOTH the current (pre-move) state
        AND the predicted state at the horizon are within limits. Because
        our first-order model is monotonic between current value and its
        new steady state, checking these two endpoints is sufficient to
        guarantee the whole transient stays within bounds too.
        """
        for var, limits in self.safe_limits.items():
            for state in (current_state, predicted_state):
                val = state[var]
                if val < limits["min"] or val > limits["max"]:
                    return False
        return True

    # ------------------------------------------------------------------
    def evaluate_candidates(self, current_state, current_choke):
        """
        Returns a list of dicts, one per candidate choke position:
            {choke, predicted_state, safe, predicted_Q}
        """
        results = []
        for cand in self.generate_candidates(current_choke):
            predicted = self.model.predict_at_horizon(current_state, cand, self.horizon_hr)
            safe = self.is_safe(predicted, current_state)
            results.append({
                "choke": cand,
                "predicted_state": predicted,
                "safe": safe,
                "predicted_Q": predicted[Q_VAR],
            })
        return results

    # ------------------------------------------------------------------
    def steady_state_is_safe(self, choke):
        """Would holding the well at `choke` forever (i.e. once fully
        settled) stay within the safe operating envelope?"""
        ss = self.model.steady_state_all(choke)
        for var, limits in self.safe_limits.items():
            if ss[var] < limits["min"] or ss[var] > limits["max"]:
                return False
        return True

    def find_max_safe_choke(self, resolution=0.5):
        """
        Scan choke positions from CHOKE_MAX down to CHOKE_MIN and return the
        highest choke whose STEADY STATE is safe. Since Q increases and
        pressures decrease monotonically with choke in this model, this is
        equivalent to 'the maximum achievable safe production rate'.
        (A simple linear scan is used -- fine for a 0-100% range; a bisection
        search would also work if the well ever needs a finer resolution.)
        """
        grid = np.arange(self.choke_max, self.choke_min - 1e-9, -resolution)
        for c in grid:
            if self.steady_state_is_safe(c):
                return float(c)
        return float(self.choke_min)  # nothing is safe -> most conservative

    def target_feasibility(self, target_Q):
        """
        Determine whether `target_Q` can EVER be reached safely (at full
        steady state, regardless of ramp-rate -- i.e. given enough control
        intervals to ramp there), and what the effective target choke is:
          - if feasible: the choke whose steady state gives target_Q
          - if infeasible: the maximum safe choke (max achievable safe rate)
        """
        ideal_choke = float(np.clip(
            self.model.choke_for_target(Q_VAR, target_Q), self.choke_min, self.choke_max
        ))
        if self.steady_state_is_safe(ideal_choke):
            return True, ideal_choke
        else:
            return False, self.find_max_safe_choke()

    # ------------------------------------------------------------------
    def select_next_choke(self, current_state, current_choke, target_Q):
        """
        Core decision function. Returns (next_choke, diagnostics).

        Logic:
          1. Work out the EFFECTIVE target choke position:
             - the choke that achieves target_Q at steady state, if that is
               safe; otherwise the maximum safe choke (best achievable rate).
          2. Generate ramp-limited candidates around current_choke.
          3. Reject any candidate predicted (now or at the prediction
             horizon) to violate WHP/FLP/BHP limits.
          4. Among the safe candidates, pick the one closest to the
             effective target choke -- this naturally ramps toward the
             target at the maximum allowed rate, across however many
             control intervals it takes, while never violating a limit.
        """
        target_feasible, effective_target_choke = self.target_feasibility(target_Q)

        evaluations = self.evaluate_candidates(current_state, current_choke)
        safe_candidates = [e for e in evaluations if e["safe"]]

        if not safe_candidates:
            # Should not normally happen (zero-change candidate is always
            # included, and if the plant is currently within limits it is
            # always safe). Fail safe: hold position.
            chosen = {"choke": current_choke,
                      "predicted_state": current_state,
                      "safe": True, "predicted_Q": current_state[Q_VAR]}
        else:
            chosen = min(safe_candidates, key=lambda e: abs(e["choke"] - effective_target_choke))

        diagnostics = {
            "evaluations": evaluations,
            "num_safe_candidates": len(safe_candidates),
            "target_feasible": target_feasible,
            "effective_target_choke": effective_target_choke,
            "chosen": chosen,
        }
        return chosen["choke"], diagnostics


def _demo():
    """Quick sanity check when running this file directly."""
    model = ProcessModel()
    controller = MPCController(model)

    current_state = {
        "OilRate_bbl_hr": 93.6, "WHP_psi": 268.9, "FLP_psi": 188.6, "BHP_psi": 3131.9,
    }
    current_choke = 30.0

    for target_Q in [110, 300]:
        next_choke, diag = controller.select_next_choke(current_state, current_choke, target_Q)
        print(f"\nTarget Q = {target_Q} bbl/hr")
        print(f"  Feasible at steady state? {diag['target_feasible']}")
        print(f"  Effective target choke:   {diag['effective_target_choke']:.1f}%")
        print(f"  Safe candidates found:    {diag['num_safe_candidates']} / {len(diag['evaluations'])}")
        print(f"  Chosen next choke:        {next_choke:.1f}%")
        print(f"  Predicted state @ horizon: {diag['chosen']['predicted_state']}")


if __name__ == "__main__":
    _demo()
