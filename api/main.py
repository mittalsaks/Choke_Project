"""
FastAPI backend for the Autonomous Choke Controller.

This wraps the EXISTING Stage 1-6 Python code (in ../src) behind a REST
API, so a React (or any other) frontend can call it over HTTP instead of
reading terminal output / static files.

Run:
    cd api
    pip install -r requirements.txt
    uvicorn main:app --reload --port 8000

Then open http://localhost:8000/docs for interactive API docs (Swagger UI)
-- useful to test endpoints before wiring up React.
"""

import os
import sys

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(THIS_DIR, "..", "src")
sys.path.insert(0, SRC_DIR)

from typing import Optional, Callable
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import config
from stage3_prediction_engine import ProcessModel, OUTPUT_VARS
from stage4_mpc_controller import MPCController, Q_VAR
from stage5_plant_interface import get_plant
from stage6_scenario_testing import run_closed_loop, analyze_performance

app = FastAPI(title="Autonomous Choke Controller API")

# Allow the React dev server (Vite default port) to call this API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

model = ProcessModel()
controller = MPCController(model)


# ---------------------------------------------------------------------------
# Request/response schemas
# ---------------------------------------------------------------------------
class SimulateRequest(BaseModel):
    initial_choke: float = 30.0
    target_Q: float = 130.0
    hours: int = 60


def _plant_status():
    try:
        import simulator  # noqa
        return "real_simulator"
    except ImportError:
        return "model_standin"


def _log_to_json(log_df):
    return {
        "time_hr": log_df["time_hr"].tolist(),
        "target_Q": log_df["target_Q"].tolist(),
        "choke_pct": log_df["choke_pct"].tolist(),
        "OilRate_bbl_hr": log_df["OilRate_bbl_hr"].tolist(),
        "WHP_psi": log_df["WHP_psi"].tolist(),
        "FLP_psi": log_df["FLP_psi"].tolist(),
        "BHP_psi": log_df["BHP_psi"].tolist(),
        "target_feasible": log_df["target_feasible"].tolist(),
    }


def _metrics_to_json(metrics):
    # numpy/bool types aren't JSON-serializable by default -- coerce them.
    out = {}
    for k, v in metrics.items():
        if hasattr(v, "item"):
            v = v.item()
        out[k] = v
    return out


def _run_and_package(initial_choke, target_profile, n_steps, label):
    plant = get_plant(initial_choke=initial_choke, model=model, verbose=False)
    log = run_closed_loop(controller, plant, initial_choke=initial_choke,
                           target_profile=target_profile, n_steps=n_steps)
    metrics = analyze_performance(log, label)
    return {
        "label": label,
        "plant": _plant_status(),
        "safe_limits": config.SAFE_LIMITS,
        "series": _log_to_json(log),
        "metrics": _metrics_to_json(metrics),
    }


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {"status": "ok", "plant": _plant_status()}


@app.get("/api/model")
def get_model():
    """Identified Stage 2 model parameters + configured safe limits."""
    return {
        "variables": model.params,
        "safe_limits": config.SAFE_LIMITS,
        "choke_min": config.CHOKE_MIN,
        "choke_max": config.CHOKE_MAX,
        "max_ramp_per_step": config.MAX_RAMP_PER_STEP,
        "control_interval_hr": config.CONTROL_INTERVAL_HR,
    }


@app.post("/api/simulate")
def simulate(req: SimulateRequest):
    """Run the closed-loop controller for a user-chosen initial choke,
    constant target oil rate, and duration."""
    if not (config.CHOKE_MIN <= req.initial_choke <= config.CHOKE_MAX):
        raise HTTPException(400, f"initial_choke must be within {config.CHOKE_MIN}-{config.CHOKE_MAX}")
    if req.hours < 1 or req.hours > 500:
        raise HTTPException(400, "hours must be between 1 and 500")

    return _run_and_package(
        initial_choke=req.initial_choke,
        target_profile=lambda t: float(req.target_Q),
        n_steps=req.hours,
        label=f"Live run (target={req.target_Q})",
    )


SCENARIO_DEFS = {
    "A": dict(initial_choke=10.0, target_profile=lambda t: 120.0, n_steps=50,
              label="Scenario A - Startup to Target"),
    "B": dict(initial_choke=35.0, target_profile=lambda t: 100.0 if t < 30 else 150.0, n_steps=80,
              label="Scenario B - Target Tracking"),
    "C": dict(initial_choke=30.0, target_profile=lambda t: 300.0, n_steps=50,
              label="Scenario C - Infeasible Target"),
}


@app.get("/api/scenario/{key}")
def run_scenario(key: str):
    """Run one of the 3 standard challenge scenarios: A, B, or C."""
    key = key.upper()
    if key not in SCENARIO_DEFS:
        raise HTTPException(404, f"Unknown scenario '{key}'. Use A, B, or C.")
    cfg = SCENARIO_DEFS[key]
    return _run_and_package(cfg["initial_choke"], cfg["target_profile"], cfg["n_steps"], cfg["label"])
