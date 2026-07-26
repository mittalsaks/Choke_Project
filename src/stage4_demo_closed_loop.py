"""
STAGE 3 & 4 - Closed-Loop Demonstration (preview)
====================================================
This script wires the Stage 3 predictor + Stage 4 controller together into
a closed loop and previews behavior on the 3 required scenarios (A/B/C).

IMPORTANT: We do NOT have the real Python simulator yet, so the "plant"
being controlled here is the SAME first-order model identified in Stage 2
(`ProcessModel`), used recursively as a stand-in process. This is only to
prove out the Stage 3/Stage 4 logic end-to-end.

    ** Once the real simulator is available, replace `PlantSimulator`
    below with calls to `simulator.step(choke_position)` and re-run --
    the controller code itself (Stage 4) does not need to change. That
    full re-run against the real simulator is Stage 6 (Scenario Testing). **

Run:
    python stage4_demo_closed_loop.py

Outputs (written to ../outputs/):
    scenarioA_startup_to_target.png
    scenarioB_target_tracking.png
    scenarioC_infeasible_target.png
"""

import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

import config
from stage3_prediction_engine import ProcessModel, OUTPUT_VARS
from stage4_mpc_controller import MPCController, Q_VAR

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(THIS_DIR, "..", "outputs")
os.makedirs(OUT_DIR, exist_ok=True)

LABELS = {
    "OilRate_bbl_hr": "Oil Flow Rate, Q (bbl/hr)",
    "WHP_psi": "Wellhead Pressure, WHP (psi)",
    "FLP_psi": "Flowline Pressure, FLP (psi)",
    "BHP_psi": "Bottom Hole Pressure, BHP (psi)",
}


# ---------------------------------------------------------------------------
# Stand-in "plant" (placeholder until the real simulator is available)
# ---------------------------------------------------------------------------
class PlantSimulator:
    """
    Wraps ProcessModel to behave like a stateful process: holds the true
    current reading, and know how long the current choke has been held so
    the first-order response can be advanced correctly step by step.
    Swap this class out for the real `simulator.step(choke)` when available.
    """

    def __init__(self, model: ProcessModel, initial_choke, initial_state):
        self.model = model
        self.current_choke = initial_choke
        self.actual_state = dict(initial_state)
        self._segment_start_state = dict(initial_state)
        self._t_since_change = 0.0

    def set_choke_and_advance(self, new_choke, dt):
        if new_choke != self.current_choke:
            self._segment_start_state = dict(self.actual_state)
            self._t_since_change = 0.0
            self.current_choke = new_choke
        self._t_since_change += dt
        self.actual_state = self.model.predict_at_horizon(
            self._segment_start_state, self.current_choke, self._t_since_change
        )
        return self.actual_state


# ---------------------------------------------------------------------------
# Closed-loop runner
# ---------------------------------------------------------------------------
def run_closed_loop(model, controller, initial_choke, target_profile, n_steps, dt=None):
    dt = dt or config.CONTROL_INTERVAL_HR
    initial_state = model.steady_state_all(initial_choke)  # assume already settled
    plant = PlantSimulator(model, initial_choke, initial_state)
    current_choke = initial_choke

    rows = []
    for k in range(n_steps):
        t = k * dt
        target_Q = target_profile(t)
        current_state = plant.actual_state

        next_choke, diag = controller.select_next_choke(current_state, current_choke, target_Q)
        new_state = plant.set_choke_and_advance(next_choke, dt)
        current_choke = next_choke

        row = {"time_hr": t, "target_Q": target_Q, "choke_pct": next_choke,
               "target_feasible": diag["target_feasible"]}
        row.update(new_state)
        rows.append(row)

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Plotting
# ---------------------------------------------------------------------------
def plot_scenario(log_df, title, filename):
    fig, axes = plt.subplots(3, 1, figsize=(11, 9), sharex=True,
                              gridspec_kw={"height_ratios": [1.3, 1, 1]})

    # --- Q: target vs actual ---
    ax = axes[0]
    ax.plot(log_df["time_hr"], log_df["target_Q"], color="black", linestyle="--", label="Target Q")
    ax.plot(log_df["time_hr"], log_df[Q_VAR], color="tab:green", label="Actual Q")
    ax.set_ylabel(LABELS[Q_VAR])
    ax.set_title(title)
    ax.legend(fontsize=8)

    # --- pressures with limit lines ---
    ax = axes[1]
    colors = {"WHP_psi": "tab:blue", "FLP_psi": "tab:orange", "BHP_psi": "tab:purple"}
    for var in ["WHP_psi", "FLP_psi"]:
        ax.plot(log_df["time_hr"], log_df[var], color=colors[var], label=LABELS[var])
        lim = config.SAFE_LIMITS[var]
        ax.axhline(lim["min"], color=colors[var], linestyle=":", alpha=0.6)
        ax.axhline(lim["max"], color=colors[var], linestyle=":", alpha=0.6)
    ax.set_ylabel("WHP / FLP (psi)")
    ax.legend(fontsize=8)

    ax2 = ax.twinx()
    var = "BHP_psi"
    ax2.plot(log_df["time_hr"], log_df[var], color=colors[var], label=LABELS[var])
    lim = config.SAFE_LIMITS[var]
    ax2.axhline(lim["min"], color=colors[var], linestyle=":", alpha=0.6)
    ax2.axhline(lim["max"], color=colors[var], linestyle=":", alpha=0.6)
    ax2.set_ylabel("BHP (psi)", color=colors[var])

    # --- choke position ---
    ax = axes[2]
    ax.step(log_df["time_hr"], log_df["choke_pct"], where="post", color="black")
    ax.set_ylabel("Choke (%)")
    ax.set_xlabel("Time (hr)")
    ax.set_ylim(-2, 102)

    fig.tight_layout()
    path = os.path.join(OUT_DIR, filename)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def check_constraint_violations(log_df):
    violations = []
    for var, lim in config.SAFE_LIMITS.items():
        bad = log_df[(log_df[var] < lim["min"]) | (log_df[var] > lim["max"])]
        if len(bad) > 0:
            violations.append((var, len(bad)))
    return violations


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------
def scenario_A(model, controller):
    """Startup to target: well starts at a low choke (10%) and the
    controller must bring it up to a target of 120 bbl/hr."""
    log = run_closed_loop(model, controller, initial_choke=10.0,
                           target_profile=lambda t: 120.0, n_steps=40)
    path = plot_scenario(log, "Scenario A - Startup to Target (target = 120 bbl/hr)",
                          "scenarioA_startup_to_target.png")
    return log, path


def scenario_B(model, controller):
    """Target tracking: production target changes mid-operation,
    100 bbl/hr -> 150 bbl/hr at t = 30 hr."""
    log = run_closed_loop(
        model, controller, initial_choke=35.0,
        target_profile=lambda t: 100.0 if t < 30 else 150.0, n_steps=70,
    )
    path = plot_scenario(log, "Scenario B - Target Tracking (100 -> 150 bbl/hr at t=30 hr)",
                          "scenarioB_target_tracking.png")
    return log, path


def scenario_C(model, controller):
    """Infeasible target: request a production rate (300 bbl/hr) that
    exceeds what can be achieved without violating safety limits."""
    log = run_closed_loop(model, controller, initial_choke=30.0,
                           target_profile=lambda t: 300.0, n_steps=40)
    path = plot_scenario(log, "Scenario C - Infeasible Target (target = 300 bbl/hr, unreachable safely)",
                          "scenarioC_infeasible_target.png")
    return log, path


def main():
    model = ProcessModel()
    controller = MPCController(model)

    print("=" * 70)
    print("SCENARIO A - Startup to Target")
    logA, pA = scenario_A(model, controller)
    print(f"  Final Q = {logA[Q_VAR].iloc[-1]:.1f} bbl/hr (target 120)")
    print(f"  Final choke = {logA['choke_pct'].iloc[-1]:.1f}%")
    print(f"  Constraint violations: {check_constraint_violations(logA)}")
    print(f"  Plot: {pA}")

    print("=" * 70)
    print("SCENARIO B - Target Tracking (100 -> 150 bbl/hr)")
    logB, pB = scenario_B(model, controller)
    print(f"  Q before change (t=29): {logB[logB.time_hr==29][Q_VAR].values}")
    print(f"  Final Q = {logB[Q_VAR].iloc[-1]:.1f} bbl/hr (target 150)")
    print(f"  Constraint violations: {check_constraint_violations(logB)}")
    print(f"  Plot: {pB}")

    print("=" * 70)
    print("SCENARIO C - Infeasible Target (300 bbl/hr)")
    logC, pC = scenario_C(model, controller)
    print(f"  Requested target = 300 bbl/hr")
    print(f"  Final achieved Q = {logC[Q_VAR].iloc[-1]:.1f} bbl/hr (max safe rate)")
    print(f"  Final choke = {logC['choke_pct'].iloc[-1]:.1f}%")
    print(f"  Target ever marked feasible? {logC['target_feasible'].any()}")
    print(f"  Constraint violations: {check_constraint_violations(logC)}")
    print(f"  Plot: {pC}")
    print("=" * 70)


if __name__ == "__main__":
    main()
