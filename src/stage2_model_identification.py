"""
STAGE 2 - Dynamic Model Identification
========================================
Goal: Develop a simple dynamic model that represents the process behavior
identified in Stage 1, i.e. a model that can predict how Q, WHP, FLP, BHP
respond to a change in choke position.

Approach (classic step-test system identification):
  For every output variable y in {Q, WHP, FLP, BHP}:
    1. STEADY-STATE GAIN MODEL
       Fit a linear relationship between choke position (%) and the
       steady-state value reached by y:
            y_ss(choke) = a * choke + b
    2. FIRST-ORDER DYNAMICS (time constant)
       Fit an exponential approach-to-steady-state model for every step
       transition observed in Stage 1:
            y(t) = y_prev + (y_ss_new - y_prev) * (1 - exp(-t / tau))
       and average tau across all transitions.

  Together (gain model + tau) fully define a first-order-plus-lag style
  dynamic model per output variable, driven by choke position. This model
  is what the Stage 3/4 predictive controller will use to *predict* future
  Q, WHP, FLP, BHP for a candidate choke move, without needing to call the
  real simulator.

Run:
    python stage2_model_identification.py
    (stage1_step_test_analysis.py should be run first, or this script will
     run it automatically to regenerate steady_state_summary.csv)

Outputs (written to ../outputs/):
    model_parameters.json
    stage2_gain_fit.png
    stage2_model_validation.png
"""

import os
import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.optimize import curve_fit

from stage1_step_test_analysis import (
    load_data, detect_segments, steady_state_summary, OUTPUT_VARS, LABELS, OUT_DIR
)

MODEL_PATH = os.path.join(OUT_DIR, "model_parameters.json")


# ---------------------------------------------------------------------------
# 1. Steady-state gain model:  y_ss = a * choke + b
# ---------------------------------------------------------------------------
def fit_gain_models(summary_df):
    gain_models = {}
    for var in OUTPUT_VARS:
        x = summary_df["choke_pct"].values.astype(float)
        y = summary_df[f"{var}_ss"].values.astype(float)
        a, b = np.polyfit(x, y, 1)
        y_pred = a * x + b
        ss_res = np.sum((y - y_pred) ** 2)
        ss_tot = np.sum((y - np.mean(y)) ** 2)
        r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 1.0
        gain_models[var] = {"a": float(a), "b": float(b), "r2": float(r2)}
    return gain_models


def plot_gain_fits(summary_df, gain_models):
    fig, axes = plt.subplots(2, 2, figsize=(10, 7))
    axes = axes.flatten()
    choke_range = np.linspace(summary_df["choke_pct"].min(), summary_df["choke_pct"].max(), 50)

    for ax, var in zip(axes, OUTPUT_VARS):
        x = summary_df["choke_pct"].values
        y = summary_df[f"{var}_ss"].values
        a, b, r2 = gain_models[var]["a"], gain_models[var]["b"], gain_models[var]["r2"]
        ax.scatter(x, y, color="tab:red", zorder=5, label="observed steady-state")
        ax.plot(choke_range, a * choke_range + b, color="tab:blue", label=f"fit (R²={r2:.3f})")
        ax.set_title(LABELS[var])
        ax.set_xlabel("Choke (%)")
        ax.legend(fontsize=8)

    fig.suptitle("Stage 2 - Steady-State Gain Models (y_ss = a*choke + b)")
    fig.tight_layout()
    path = os.path.join(OUT_DIR, "stage2_gain_fit.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# 2. First-order time constant per transition
# ---------------------------------------------------------------------------
def _first_order(t, y0, yss, tau):
    return y0 + (yss - y0) * (1 - np.exp(-t / tau))


def fit_time_constants(df, segments, summary_df):
    """
    For every transition (segment i -> segment i+1), fit tau per variable
    using the *actual* first sample of the new segment as y0, and the
    steady-state value already estimated for that segment as yss.
    Returns per-variable list of tau values (one per transition) plus the
    mean tau used in the final model.
    """
    tau_records = {var: [] for var in OUTPUT_VARS}

    for i in range(1, len(segments)):
        seg = segments[i]
        seg_df = df.iloc[seg["start_idx"]: seg["end_idx"] + 1]
        t_rel = (seg_df["Time_hr"] - seg["start_t"]).values.astype(float)
        yss_row = summary_df.iloc[i]

        for var in OUTPUT_VARS:
            y_actual = seg_df[var].values.astype(float)
            y0 = y_actual[0]
            yss = yss_row[f"{var}_ss"]

            def model(t, tau, y0=y0, yss=yss):
                return _first_order(t, y0, yss, tau)

            try:
                popt, _ = curve_fit(model, t_rel, y_actual, p0=[3.0], bounds=(0.1, 100))
                tau_records[var].append(float(popt[0]))
            except Exception:
                pass

    tau_mean = {var: float(np.mean(vals)) if vals else 3.0 for var, vals in tau_records.items()}
    return tau_records, tau_mean


# ---------------------------------------------------------------------------
# 3. Full model: predicts next state given previous state + new choke + dt
# ---------------------------------------------------------------------------
def build_model_dict(gain_models, tau_mean):
    return {
        "description": "First-order-plus-gain model per output variable. "
                        "steady_state(choke) = a*choke + b. "
                        "y(t) = y_prev + (y_ss_new - y_prev)*(1 - exp(-t/tau)).",
        "variables": {
            var: {
                "gain_a": gain_models[var]["a"],
                "gain_b": gain_models[var]["b"],
                "gain_r2": gain_models[var]["r2"],
                "tau_hr": tau_mean[var],
            }
            for var in OUTPUT_VARS
        },
    }


def predict_trajectory(df, segments, model):
    """
    Open-loop validation: walk through the ACTUAL choke sequence and predict
    each output using ONLY the identified model (recursively, using the
    model's own previous prediction as y_prev) - a true open-loop simulation.
    """
    n = len(df)
    preds = {var: np.zeros(n) for var in OUTPUT_VARS}

    # initialize with actual first sample
    for var in OUTPUT_VARS:
        preds[var][0] = df[var].iloc[0]

    choke = df["Choke_pct"].values
    time = df["Time_hr"].values

    # time since last choke change, for the exponential term
    for var in OUTPUT_VARS:
        a, b, tau = model["variables"][var]["gain_a"], model["variables"][var]["gain_b"], model["variables"][var]["tau_hr"]
        y_prev_step_start = preds[var][0]
        t_since_step = 0.0
        for k in range(1, n):
            if choke[k] != choke[k - 1]:
                # new step begins: reset reference to last predicted value, restart clock
                y_prev_step_start = preds[var][k - 1]
                t_since_step = 0.0
            else:
                t_since_step += (time[k] - time[k - 1])
            yss = a * choke[k] + b
            preds[var][k] = _first_order(t_since_step, y_prev_step_start, yss, tau)

    return preds


def plot_validation(df, preds):
    fig, axes = plt.subplots(4, 1, figsize=(11, 11), sharex=True)
    rmse_report = {}
    for ax, var in zip(axes, OUTPUT_VARS):
        actual = df[var].values
        pred = preds[var]
        rmse = float(np.sqrt(np.mean((actual - pred) ** 2)))
        rmse_report[var] = rmse
        ax.plot(df["Time_hr"], actual, color="tab:red", label="Actual (simulator)", marker=".", markersize=3)
        ax.plot(df["Time_hr"], pred, color="tab:blue", linestyle="--", label="Model prediction")
        ax.set_ylabel(LABELS[var])
        ax.set_title(f"{LABELS[var]}  (RMSE = {rmse:.2f})")
        ax.legend(fontsize=8)
    axes[-1].set_xlabel("Time (hr)")
    fig.suptitle("Stage 2 - Open-Loop Model Validation (identified model vs actual simulator data)")
    fig.tight_layout()
    path = os.path.join(OUT_DIR, "stage2_model_validation.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path, rmse_report


def main():
    df = load_data()
    segments = detect_segments(df)
    summary = steady_state_summary(df, segments)

    gain_models = fit_gain_models(summary)
    print("Steady-state gain models (y_ss = a*choke + b):")
    for var, g in gain_models.items():
        print(f"  {var:16s}  a={g['a']:.4f}  b={g['b']:.4f}  R²={g['r2']:.4f}")

    tau_records, tau_mean = fit_time_constants(df, segments, summary)
    print("\nFitted time constants (tau, hours) per transition:")
    for var in OUTPUT_VARS:
        vals = ", ".join(f"{v:.2f}" for v in tau_records[var])
        print(f"  {var:16s}  per-transition: [{vals}]   mean tau = {tau_mean[var]:.2f} hr")

    model = build_model_dict(gain_models, tau_mean)
    with open(MODEL_PATH, "w") as f:
        json.dump(model, f, indent=2)
    print(f"\nModel parameters saved to: {MODEL_PATH}")

    gain_plot = plot_gain_fits(summary, gain_models)
    print(f"Gain fit plot saved to: {gain_plot}")

    preds = predict_trajectory(df, segments, model)
    val_plot, rmse_report = plot_validation(df, preds)
    print(f"Validation plot saved to: {val_plot}")
    print("\nValidation RMSE (identified model vs actual data):")
    for var, rmse in rmse_report.items():
        print(f"  {var:16s}  RMSE = {rmse:.3f}")


if __name__ == "__main__":
    main()
