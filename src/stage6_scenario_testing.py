"""
STAGE 6 - Scenario Testing & Performance Analysis
====================================================
Goal: Run the full closed loop (Stage 4 controller + Stage 5 plant, which
auto-selects the REAL simulator if available, else the model stand-in)
against the three required scenarios, and produce every deliverable the
challenge asks for:

    Plots per scenario:
        - Target Oil Rate & Actual Oil Rate
        - Wellhead Pressure (WHP)
        - Flowline Pressure (FLP)
        - Bottom Hole Pressure (BHP)
        - Choke Position

    Plus a performance summary per scenario:
        - Tracking performance   (settling time, steady-state error, overshoot)
        - Safety performance     (any constraint violations? min safety margins)
        - Feasibility            (was the target ever marked infeasible?)

Run:
    python stage6_scenario_testing.py

    Optionally point it at the REAL simulator once available:
        python stage6_scenario_testing.py --simulator_path /path/to/simulator.py

Outputs (written to ../outputs/):
    scenarioA_full.png, scenarioB_full.png, scenarioC_full.png
    stage6_scenario_metrics.csv
"""

import os
import argparse
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

import config
from stage3_prediction_engine import ProcessModel
from stage4_mpc_controller import MPCController, Q_VAR
from stage5_plant_interface import get_plant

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
# Closed-loop runner (controller + whatever plant Stage 5 hands us)
# ---------------------------------------------------------------------------
def run_closed_loop(controller, plant, initial_choke, target_profile, n_steps, dt=None):
    """
    Works identically regardless of whether `plant` is a RealSimulatorPlant
    or a ModelStandInPlant -- both expose the same `.step(choke) -> dict`
    interface (Stage 5).

    A "bootstrap" call to plant.step(initial_choke) is made first to obtain
    the very first reading (needed because the real simulator has no
    reading available until you actually call .step() at least once).
    """
    dt = dt or config.CONTROL_INTERVAL_HR
    current_choke = initial_choke
    current_state = plant.step(current_choke)

    rows = [{
        "time_hr": 0.0, "target_Q": target_profile(0.0), "choke_pct": current_choke,
        "target_feasible": True, **current_state,
    }]

    for k in range(1, n_steps):
        t = k * dt
        target_Q = target_profile(t)

        next_choke, diag = controller.select_next_choke(current_state, current_choke, target_Q)
        current_state = plant.step(next_choke)
        current_choke = next_choke

        row = {"time_hr": t, "target_Q": target_Q, "choke_pct": next_choke,
               "target_feasible": diag["target_feasible"]}
        row.update(current_state)
        rows.append(row)

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Plotting: exactly the deliverable trends requested
# ---------------------------------------------------------------------------
def plot_scenario_full(log_df, title, filename):
    fig, axes = plt.subplots(5, 1, figsize=(11, 14), sharex=True,
                              gridspec_kw={"height_ratios": [1.2, 1, 1, 1, 0.9]})

    ax = axes[0]
    ax.plot(log_df["time_hr"], log_df["target_Q"], color="black", linestyle="--", label="Target Oil Rate")
    ax.plot(log_df["time_hr"], log_df[Q_VAR], color="tab:green", label="Actual Oil Rate")
    ax.set_ylabel("Q (bbl/hr)")
    ax.set_title(title)
    ax.legend(fontsize=8)

    plot_vars = [("WHP_psi", "tab:blue"), ("FLP_psi", "tab:orange"), ("BHP_psi", "tab:purple")]
    for ax, (var, color) in zip(axes[1:4], plot_vars):
        ax.plot(log_df["time_hr"], log_df[var], color=color)
        lim = config.SAFE_LIMITS[var]
        ax.axhline(lim["min"], color="red", linestyle=":", alpha=0.7, label="safe limit")
        ax.axhline(lim["max"], color="red", linestyle=":", alpha=0.7)
        ax.set_ylabel(LABELS[var])
        ax.legend(fontsize=7, loc="upper right")

    ax = axes[4]
    ax.step(log_df["time_hr"], log_df["choke_pct"], where="post", color="black")
    ax.set_ylabel("Choke (%)")
    ax.set_xlabel("Time (hr)")
    ax.set_ylim(-2, 102)

    fig.tight_layout()
    path = os.path.join(OUT_DIR, filename)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# Performance metrics
# ---------------------------------------------------------------------------
def analyze_performance(log_df, scenario_name):
    final_target = log_df["target_Q"].iloc[-1]
    final_Q = log_df[Q_VAR].iloc[-1]
    steady_state_error = final_Q - final_target
    overshoot = max(0.0, log_df[Q_VAR].max() - final_target)
    overshoot_pct = 100 * overshoot / final_target if final_target else 0.0

    # Settling time: first time actual Q enters +/-2% of final target and
    # STAYS there for the remainder of the run.
    band = 0.02 * abs(final_target) if final_target else 1.0
    within_band = (log_df[Q_VAR] - final_target).abs() <= band
    settling_time = None
    for i in range(len(log_df)):
        if within_band.iloc[i:].all():
            settling_time = log_df["time_hr"].iloc[i]
            break

    # Safety: check every sample against limits; report worst-case margin
    violations = 0
    margins = {}
    for var, lim in config.SAFE_LIMITS.items():
        min_margin = (log_df[var] - lim["min"]).min()   # >=0 means safe
        max_margin = (lim["max"] - log_df[var]).min()    # >=0 means safe
        margins[f"{var}_min_margin"] = min_margin
        margins[f"{var}_max_margin"] = max_margin
        violations += int((log_df[var] < lim["min"]).sum())
        violations += int((log_df[var] > lim["max"]).sum())

    target_ever_infeasible = (~log_df["target_feasible"]).any()

    result = {
        "scenario": scenario_name,
        "final_target_Q": final_target,
        "final_actual_Q": final_Q,
        "steady_state_error": steady_state_error,
        "overshoot_pct": overshoot_pct,
        "settling_time_hr": settling_time,
        "constraint_violations": violations,
        "target_ever_infeasible": target_ever_infeasible,
        "safety_status": "SAFE" if violations == 0 else "VIOLATED",
    }
    result.update(margins)
    return result


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------
def scenario_A(controller, plant_factory):
    initial_choke = 10.0
    plant = plant_factory(initial_choke=initial_choke)
    log = run_closed_loop(controller, plant, initial_choke=initial_choke,
                           target_profile=lambda t: 120.0, n_steps=50)
    path = plot_scenario_full(log, "Scenario A - Startup to Target (target = 120 bbl/hr)",
                               "scenarioA_full.png")
    return log, path


def scenario_B(controller, plant_factory):
    initial_choke = 35.0
    plant = plant_factory(initial_choke=initial_choke)
    log = run_closed_loop(
        controller, plant, initial_choke=initial_choke,
        target_profile=lambda t: 100.0 if t < 30 else 150.0, n_steps=80,
    )
    path = plot_scenario_full(log, "Scenario B - Target Tracking (100 -> 150 bbl/hr at t=30 hr)",
                               "scenarioB_full.png")
    return log, path


def scenario_C(controller, plant_factory):
    initial_choke = 30.0
    plant = plant_factory(initial_choke=initial_choke)
    log = run_closed_loop(controller, plant, initial_choke=initial_choke,
                           target_profile=lambda t: 300.0, n_steps=50)
    path = plot_scenario_full(log, "Scenario C - Infeasible Target (target = 300 bbl/hr)",
                               "scenarioC_full.png")
    return log, path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--simulator_path", default=None,
                         help="Path to the real simulator .py file, if available.")
    parser.add_argument("--simulator_module", default="simulator",
                         help="Module name to try importing if no path is given.")
    args = parser.parse_args()

    model = ProcessModel()
    controller = MPCController(model)

    def plant_factory(initial_choke):
        return get_plant(initial_choke=initial_choke, model=model,
                          simulator_module_name=args.simulator_module,
                          simulator_path=args.simulator_path)

    scenarios = {
        "Scenario A - Startup to Target": scenario_A,
        "Scenario B - Target Tracking": scenario_B,
        "Scenario C - Infeasible Target": scenario_C,
    }

    all_metrics = []
    for name, fn in scenarios.items():
        print("=" * 70)
        print(name)
        log, path = fn(controller, plant_factory)
        metrics = analyze_performance(log, name)
        all_metrics.append(metrics)

        log.to_csv(os.path.join(OUT_DIR, f"{name.split(' - ')[0].replace(' ', '')}_log.csv"), index=False)

        print(f"  Final target Q       = {metrics['final_target_Q']:.1f} bbl/hr")
        print(f"  Final actual Q        = {metrics['final_actual_Q']:.1f} bbl/hr")
        print(f"  Steady-state error    = {metrics['steady_state_error']:.2f} bbl/hr")
        print(f"  Overshoot             = {metrics['overshoot_pct']:.2f} %")
        print(f"  Settling time         = {metrics['settling_time_hr']} hr")
        print(f"  Target ever infeasible? {metrics['target_ever_infeasible']}")
        print(f"  Safety status          = {metrics['safety_status']} "
              f"({metrics['constraint_violations']} violated samples)")
        print(f"  Plot saved: {path}")

    metrics_df = pd.DataFrame(all_metrics)
    metrics_path = os.path.join(OUT_DIR, "stage6_scenario_metrics.csv")
    metrics_df.to_csv(metrics_path, index=False)
    print("=" * 70)
    print(f"\nAll scenario metrics saved to: {metrics_path}")
    print(metrics_df[["scenario", "final_target_Q", "final_actual_Q", "steady_state_error",
                       "settling_time_hr", "safety_status"]].to_string(index=False))


if __name__ == "__main__":
    main()
