# Autonomous Choke Control — Stage 1 & Stage 2

This package implements **Stage 1 (Open-Loop Step Test Analysis)** and
**Stage 2 (Dynamic Model Identification)** of the Honeywell hackathon
project, using the provided sample dataset
`Autonomous_Choke_Control_Simulated_Dataset.csv`.

> NOTE: This dataset is only a *reference sample* (per the challenge FAQs).
> Once you have the real Python simulator, re-run these same scripts on
> data generated from `simulator.step(choke_position)` — the code does not
> need to change, only the CSV/data source.

## Folder structure

```
choke_project/
├── data/
│   └── Autonomous_Choke_Control_Simulated_Dataset.csv
├── src/
│   ├── stage1_step_test_analysis.py
│   └── stage2_model_identification.py
├── outputs/                     (generated when you run the scripts)
│   ├── steady_state_summary.csv
│   ├── stage1_full_response.png
│   ├── stage1_segment_zoom.png
│   ├── model_parameters.json
│   ├── stage2_gain_fit.png
│   └── stage2_model_validation.png
├── requirements.txt
└── README.md
```

## How to run

```bash
cd choke_project
pip install -r requirements.txt

cd src
python stage1_step_test_analysis.py
python stage2_model_identification.py
```

All outputs (plots, CSV, JSON) are written to `../outputs/`.

## Stage 1 — Open-Loop Step Test Analysis

`stage1_step_test_analysis.py`:
1. Loads the step-test dataset.
2. Automatically detects every segment where the choke was held constant
   (it does **not** hardcode step times — works for any step sequence).
3. Plots:
   - `stage1_full_response.png` — full time history of choke, Q, WHP, FLP,
     BHP with vertical lines at every step change.
   - `stage1_segment_zoom.png` — each step response overlaid from
     "time since step" = 0, to visually compare step sizes/directions.
4. Computes `steady_state_summary.csv` — the steady-state value reached
   for each output at the end of every segment (average of the last 3
   samples). This feeds directly into Stage 2.

## Stage 2 — Dynamic Model Identification

`stage2_model_identification.py` builds a simple **first-order-plus-gain**
model for each output variable (Q, WHP, FLP, BHP), which is exactly what a
predictive controller (Stage 3/4) needs to answer:
*"If I move the choke to X%, what will Q/WHP/FLP/BHP be in the future?"*

Two parts are identified per variable:

1. **Steady-state gain model** — linear fit of steady-state value vs choke
   position:  `y_ss(choke) = a * choke + b`
   (`stage2_gain_fit.png` shows the fit quality / R²).

2. **Time constant (tau)** — for every step transition, a first-order
   exponential is fit:
   `y(t) = y_prev + (y_ss_new - y_prev) * (1 - exp(-t/tau))`
   and tau is averaged across all transitions.

Both are saved to `model_parameters.json`, e.g.:

```json
{
  "variables": {
    "OilRate_bbl_hr": {"gain_a": 1.82, "gain_b": 38.8, "gain_r2": 0.9998, "tau_hr": 5.45},
    "WHP_psi": {"gain_a": -1.53, "gain_b": 316.7, "gain_r2": 0.987, "tau_hr": 6.98},
    ...
  }
}
```

### Validation

`predict_trajectory()` re-simulates the **entire dataset open-loop**, using
*only* the identified model (recursively — it never looks at the actual
data except for the very first sample), driven by the real choke sequence.
The result is compared against the actual simulator data in
`stage2_model_validation.png`, with RMSE printed per variable.

On the sample dataset, RMSEs obtained are small relative to the signal
range (e.g. ~1 psi/bbl-hr for Q/WHP/FLP, ~11 psi for BHP out of a ~250 psi
swing), confirming the first-order model is a reasonable approximation of
process dynamics for this challenge.

## Stage 3 — Prediction Engine

`config.py` centralizes every constraint / tunable parameter:
- Choke limits (0–100%), ramp-rate limit (±5%/step), candidate resolution
- **`SAFE_LIMITS`** — WHP/FLP/BHP min & max. **These are PLACEHOLDER values**
  (chosen consistent with the sample dataset's behaviour). Replace them
  with the real safe operating envelope once given.
- Prediction horizon (15 hr — about 2× the largest identified tau, so
  candidates are evaluated close to their eventual steady state).

`stage3_prediction_engine.py` wraps `model_parameters.json` (from Stage 2)
in a `ProcessModel` class with:
- `steady_state(var, choke)` / `steady_state_all(choke)` — steady-state
  gain model.
- `choke_for_target(var, target_value)` — inverse gain model (what choke
  is needed for a target value).
- `predict_at_horizon(current_state, candidate_choke, horizon_hr)` — the
  key method: "if I hold the choke at X%, what will Q/WHP/FLP/BHP be in
  `horizon_hr` hours?", using the first-order formula from Stage 2.
- `predict_trajectory(...)` — full time-series prediction (for plotting).

Run `python stage3_prediction_engine.py` for a quick sanity-check demo.

## Stage 4 — Predictive Controller (simplified MPC)

`stage4_mpc_controller.py` implements `MPCController`, a brute-force
candidate-evaluation MPC (explicitly allowed by the challenge — no
optimization library needed):

1. **`target_feasibility(target_Q)`** — works out the ideal choke that
   would achieve `target_Q` at steady state, and checks whether that
   steady state is safe. If not, it finds the **maximum safe choke**
   (`find_max_safe_choke`), i.e. the best achievable safe production rate.
   This decouples "is the target achievable at all" from ramp-rate limits.
2. **`generate_candidates(current_choke)`** — every choke value reachable
   in one control step, respecting the ±5% ramp limit and 0–100% bounds.
3. **`evaluate_candidates(...)`** — predicts (via Stage 3) the outcome of
   every candidate at the prediction horizon.
4. **`is_safe(...)`** — a candidate is rejected if either the current
   state or its predicted state violates any WHP/FLP/BHP limit. (The
   model is monotonic between "now" and "new steady state", so checking
   these two points is sufficient to guarantee the whole transient is
   safe too.)
5. **`select_next_choke(...)`** — among safe candidates, picks the one
   closest to the *effective target choke* from step 1. This naturally
   ramps toward the target over as many control intervals as it takes,
   without ever proposing an unsafe move.

Run `python stage4_mpc_controller.py` for a quick sanity-check demo.

### Closed-loop preview: `stage4_demo_closed_loop.py`

Wires Stage 3 + Stage 4 together and previews all 3 required scenarios:

- **Scenario A** — startup (choke=10%) to a target of 120 bbl/hr
- **Scenario B** — target changes 100 → 150 bbl/hr mid-run (t=30 hr)
- **Scenario C** — an infeasible target (300 bbl/hr); controller settles
  at the maximum safe rate (~206 bbl/hr @ ~92% choke in this placeholder
  model) without violating any limit

**Important caveat:** since the real simulator wasn't available yet, the
"plant" being controlled in this demo (`PlantSimulator`) is the *same*
identified model used by the controller's predictor — i.e. this proves the
Stage 3/4 **logic** is correct, but has zero model-plant mismatch by
construction. Outputs: `scenarioA_startup_to_target.png`,
`scenarioB_target_tracking.png`, `scenarioC_infeasible_target.png`.

## Next steps (Stage 5/6 — INCLUDED below)

- **Stage 5 (real integration):** replace `PlantSimulator` with the actual
  provided `simulator.step(choke_position)`. No change needed to
  `MPCController` or `ProcessModel` — only the plant object changes.
- Re-identify `model_parameters.json` against the real simulator's step
  tests (re-run Stage 1 & 2 with real data) before trusting the controller
  against it, since the real process may not be perfectly first-order.
- **Stage 6 (scenario testing):** re-run Scenarios A/B/C against the real
  simulator, replace `SAFE_LIMITS` in `config.py` with the actual safe
  operating envelope, and record final tracking/safety performance.

## Stage 5 — Real Simulator Integration

`stage5_plant_interface.py` defines ONE standard interface,
`PlantInterface.step(choke_pct) -> {OilRate_bbl_hr, WHP_psi, FLP_psi, BHP_psi}`,
implemented by two classes:

- **`RealSimulatorPlant`** — thin adapter around the actual challenge
  simulator (`Q, WHP, FLP, BHP = simulator.step(choke_position)`).
- **`ModelStandInPlant`** — fallback that reuses the Stage-2 identified
  model recursively (same as the earlier Stage-4 demo `PlantSimulator`),
  used only when the real simulator isn't available yet.

**`get_plant(...)` is a factory that auto-detects which to use:**
1. If you pass `simulator_path="/path/to/simulator.py"`, it loads that file.
2. Otherwise it tries `import simulator` (so you can just drop the
   provided `simulator.py` into this `src/` folder and everything below
   picks it up automatically).
3. If neither is found, it falls back to `ModelStandInPlant` with a clear
   printed warning — so it's always obvious which plant is actually
   driving your results.

**No other code changes are needed** when you plug in the real simulator —
`MPCController` and the Stage 6 scenario tests only ever talk to the
`PlantInterface`, never to `RealSimulatorPlant`/`ModelStandInPlant` directly.

Run `python stage5_plant_interface.py` for a quick sanity-check demo (it
will show the fallback warning until a real `simulator.py` is present).

## Stage 6 — Scenario Testing & Performance Analysis

`stage6_scenario_testing.py` runs the full closed loop (Stage 4 controller
+ Stage 5 plant) against all three required scenarios and produces every
deliverable plot/metric the challenge asks for.

Run:
```bash
python stage6_scenario_testing.py
# or, once you have the real simulator:
python stage6_scenario_testing.py --simulator_path /path/to/simulator.py
```

**Per-scenario plots** (`scenarioA_full.png`, `scenarioB_full.png`,
`scenarioC_full.png`) — 5 stacked panels exactly matching the requested
deliverables: Target & Actual Oil Rate, WHP (with limit lines), FLP (with
limit lines), BHP (with limit lines), Choke Position.

**Per-scenario raw logs** (`ScenarioA_log.csv`, etc.) — full time series of
every variable, useful for the written report / appendix.

**Performance summary** (`stage6_scenario_metrics.csv`), one row per
scenario:
- `steady_state_error`, `overshoot_pct`, `settling_time_hr` — tracking
  performance
- `constraint_violations`, `safety_status`, and per-variable min/max
  safety margins — safety performance
- `target_ever_infeasible` — whether the controller correctly recognized
  an unreachable target (should be `False` for A/B, `True` for C)

### Results obtained with the placeholder (model-as-plant) setup

| Scenario | Target (bbl/hr) | Final Q (bbl/hr) | Settling time | Safety |
|---|---|---|---|---|
| A — Startup | 120 | ~120.7 | ~20 hr | SAFE |
| B — Tracking | 100 → 150 | ~149.8 | ~48 hr | SAFE |
| C — Infeasible | 300 | ~206.2 (max safe) | n/a (never reaches target) | SAFE |

Zero constraint violations in all three scenarios, and Scenario C is
correctly flagged as infeasible and settles at the maximum safe rate
instead of chasing an unsafe target — exactly the required behavior.

**Reminder:** these numbers come from the `ModelStandInPlant` fallback
(no real simulator plugged in yet). Once you run
`stage6_scenario_testing.py --simulator_path ...` against the real
simulator, update this table (and `SAFE_LIMITS` in `config.py`) with the
real results for your final submission.

## Full pipeline summary

```
Stage 1  ->  Stage 2   ->     Stage 3      ->      Stage 4      ->    Stage 5     ->    Stage 6
step-test    dynamic         prediction          MPC-style           plug in          run & score
analysis     model ID        engine              controller          real sim         all scenarios
(open loop)  (gain + tau)    (Stage-2 model      (brute-force        (or fallback      (plots +
                             as a predictor)     safe candidate      to model)         metrics)
                                                  selection)
```

## Dashboard / Web UI (two options)

### Option 1 — Streamlit (pure Python, fastest to demo)
`src/dashboard.py` — a single-file interactive dashboard (no separate
frontend needed).
```bash
cd src
pip install streamlit plotly
streamlit run dashboard.py
```
Opens at http://localhost:8501 with tabs for the process model, a live
"what-if" simulator, and the 3 standard scenarios.

### Option 2 — React frontend + FastAPI backend (for React/MERN developers)
The exact same Python control logic (Stages 1-6) is wrapped behind a REST
API (`api/main.py`), so a normal React app can call it just like it would
call any Node/Express backend — no changes to the controller code needed.

```
choke_project/
├── api/            <- FastAPI backend (wraps src/ modules as REST endpoints)
│   ├── main.py
│   └── requirements.txt
└── frontend/       <- React (Vite) app
    ├── src/App.jsx
    ├── src/api.js          (axios client)
    ├── src/ScenarioCharts.jsx  (recharts charts)
    └── src/MetricsCards.jsx
```

**Run the backend** (terminal 1):
```bash
cd api
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```
Visit http://localhost:8000/docs for interactive Swagger API docs.

**Run the frontend** (terminal 2):
```bash
cd frontend
npm install
npm run dev
```
Opens at http://localhost:5173 — 3 tabs: Process Model, Live Simulator,
Standard Scenarios (A/B/C), all with interactive recharts line charts and
metric cards, fetching live data from the FastAPI backend.

**API endpoints** (see `api/main.py`):
| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Check API is up + which plant (real/stand-in) is active |
| GET | `/api/model` | Identified Stage-2 model params + safe limits |
| POST | `/api/simulate` | Run controller for custom `{initial_choke, target_Q, hours}` |
| GET | `/api/scenario/{A\|B\|C}` | Run one of the 3 standard scenarios |

CORS is already configured in `main.py` to allow `http://localhost:5173`
(Vite's default dev port) — if you serve the React app from a different
port/domain, add it to `allow_origins` in `api/main.py`.

**Deploying:** the FastAPI backend can be deployed anywhere Python runs
(Render, Railway, EC2, etc.) and the React app anywhere static/Node apps
run (Vercel, Netlify) — just update `baseURL` in `frontend/src/api.js` to
point at the deployed backend URL instead of `localhost:8000`.

