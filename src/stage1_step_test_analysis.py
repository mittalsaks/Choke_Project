"""
STAGE 1 - Open-Loop Step Test Analysis
========================================
Goal: Study the process behavior of the naturally flowing well by applying
choke step changes, and plot the response of flow (Q) and pressures
(WHP, FLP, BHP).

This script:
1. Loads the step-test dataset (Time, Choke_pct, OilRate, WHP, FLP, BHP).
2. Automatically detects each "step segment" (a period during which the
   choke was held at a constant position).
3. Plots the full time-response of Choke, Q, WHP, FLP, BHP with vertical
   markers at every step change.
4. Computes a steady-state summary table (value reached at the end of each
   segment) which Stage 2 uses for gain identification.

Run:
    python stage1_step_test_analysis.py

Outputs (written to ../outputs/):
    stage1_full_response.png
    stage1_segment_zoom.png
    steady_state_summary.csv
"""

import os
import pandas as pd
import matplotlib.pyplot as plt

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
THIS_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(THIS_DIR, "..", "data", "Autonomous_Choke_Control_Simulated_Dataset.csv")
OUT_DIR = os.path.join(THIS_DIR, "..", "outputs")
os.makedirs(OUT_DIR, exist_ok=True)

OUTPUT_VARS = ["OilRate_bbl_hr", "WHP_psi", "FLP_psi", "BHP_psi"]
LABELS = {
    "OilRate_bbl_hr": "Oil Flow Rate, Q (bbl/hr)",
    "WHP_psi": "Wellhead Pressure, WHP (psi)",
    "FLP_psi": "Flowline Pressure, FLP (psi)",
    "BHP_psi": "Bottom Hole Pressure, BHP (psi)",
}


def load_data(path=DATA_PATH):
    df = pd.read_csv(path)
    df = df.sort_values("Time_hr").reset_index(drop=True)
    return df


def detect_segments(df):
    """
    Detect contiguous segments where Choke_pct is constant.
    Returns a list of dicts: {start_idx, end_idx, start_t, end_t, choke}
    """
    segments = []
    start_idx = 0
    choke_vals = df["Choke_pct"].values
    for i in range(1, len(df)):
        if choke_vals[i] != choke_vals[i - 1]:
            segments.append({
                "start_idx": start_idx,
                "end_idx": i - 1,
                "start_t": df["Time_hr"].iloc[start_idx],
                "end_t": df["Time_hr"].iloc[i - 1],
                "choke": choke_vals[start_idx],
            })
            start_idx = i
    # last segment
    segments.append({
        "start_idx": start_idx,
        "end_idx": len(df) - 1,
        "start_t": df["Time_hr"].iloc[start_idx],
        "end_t": df["Time_hr"].iloc[len(df) - 1],
        "choke": choke_vals[start_idx],
    })
    return segments


def steady_state_summary(df, segments, n_tail=3):
    """
    For each segment, take the average of the last `n_tail` samples as the
    'steady-state' value reached for each output variable (assumes segments
    are long enough to approach steady state -- true for this dataset).
    """
    rows = []
    for seg in segments:
        tail = df.iloc[max(seg["end_idx"] - n_tail + 1, seg["start_idx"]): seg["end_idx"] + 1]
        row = {
            "choke_pct": seg["choke"],
            "start_t": seg["start_t"],
            "end_t": seg["end_t"],
            "duration_hr": seg["end_t"] - seg["start_t"] + 1,
        }
        for var in OUTPUT_VARS:
            row[f"{var}_ss"] = tail[var].mean()
        rows.append(row)
    return pd.DataFrame(rows)


def plot_full_response(df, segments):
    fig, axes = plt.subplots(5, 1, figsize=(11, 13), sharex=True)

    axes[0].step(df["Time_hr"], df["Choke_pct"], where="post", color="black")
    axes[0].set_ylabel("Choke (%)")
    axes[0].set_title("Stage 1 - Open-Loop Step Test Response")

    for ax, var in zip(axes[1:], OUTPUT_VARS):
        ax.plot(df["Time_hr"], df[var], color="tab:blue", marker=".", markersize=3)
        ax.set_ylabel(LABELS[var])

    for seg in segments:
        for ax in axes:
            ax.axvline(seg["start_t"], color="gray", linestyle="--", alpha=0.5)
        axes[0].text(seg["start_t"] + 0.2, seg["choke"] + 1, f'{seg["choke"]}%', fontsize=8)

    axes[-1].set_xlabel("Time (hr)")
    fig.tight_layout()
    out_path = os.path.join(OUT_DIR, "stage1_full_response.png")
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path


def plot_segment_zoom(df, segments):
    """Overlay each step-response segment starting from t=0 (time-since-step)
    for the two pressure & flow variables, to visually compare step sizes."""
    fig, axes = plt.subplots(2, 2, figsize=(11, 7))
    axes = axes.flatten()

    for ax, var in zip(axes, OUTPUT_VARS):
        for seg in segments:
            seg_df = df.iloc[seg["start_idx"]: seg["end_idx"] + 1]
            t_rel = seg_df["Time_hr"] - seg["start_t"]
            ax.plot(t_rel, seg_df[var], marker=".", label=f'choke={seg["choke"]}%')
        ax.set_title(LABELS[var])
        ax.set_xlabel("Time since step (hr)")
        ax.legend(fontsize=7)

    fig.tight_layout()
    out_path = os.path.join(OUT_DIR, "stage1_segment_zoom.png")
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path


def main():
    df = load_data()
    segments = detect_segments(df)

    print("Detected step segments:")
    for seg in segments:
        print(f'  t=[{seg["start_t"]:>3}-{seg["end_t"]:>3}] hr  ->  choke = {seg["choke"]}%')

    summary = steady_state_summary(df, segments)
    summary_path = os.path.join(OUT_DIR, "steady_state_summary.csv")
    summary.to_csv(summary_path, index=False)
    print(f"\nSteady-state summary saved to: {summary_path}")
    print(summary.to_string(index=False))

    p1 = plot_full_response(df, segments)
    p2 = plot_segment_zoom(df, segments)
    print(f"\nPlots saved:\n  {p1}\n  {p2}")


if __name__ == "__main__":
    main()
