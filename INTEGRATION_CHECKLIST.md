# Final Integration Checklist (do this the moment organizers give you the real simulator / limits)

This project is fully built and tested against a Stage-2 identified model used
as a stand-in "plant". Two things are placeholders until the organizers hand
them over — this checklist is the exact, minimal set of steps to swap them in.
**No controller/logic code needs to change** for either step.

---

## ✅ Step 1 — Plug in the real simulator

1. Copy the simulator file(s) the organizers give you into `src/`
   (e.g. `src/simulator.py`).
2. Open it and check what it actually exposes — compare against what
   `src/stage5_plant_interface.py`'s `_resolve_simulator_object()` already
   auto-detects:
   - `simulator.step(choke_pct)` → a pre-made instance called `simulator` ✅ handled
   - `Simulator()` / `WellSimulator()` class you must instantiate first ✅ handled
   - a bare module-level `step(choke_pct)` function ✅ handled
   - anything else (e.g. `simulator.get_output()`, a different method name) →
     add one more branch to `_resolve_simulator_object()` in
     `stage5_plant_interface.py` (it's a ~5 line function, easy to extend).
3. Re-run Stage 1 & 2 **against real data generated from the simulator**
   (not the sample CSV) — this is important, the real process may not have
   identical gains/tau to the sample dataset:
   ```bash
   cd src
   python stage1_step_test_analysis.py
   python stage2_model_identification.py
   ```
   This overwrites `outputs/model_parameters.json` with the real identified model.
4. Sanity-check it worked:
   ```bash
   python stage5_plant_interface.py
   ```
   You should see `[stage5] Loaded REAL simulator via ...` (NOT the fallback
   warning) and `Plant type in use: RealSimulatorPlant`.
5. Re-run the full scenario suite and regenerate all report plots/metrics:
   ```bash
   python stage6_scenario_testing.py
   ```

## ✅ Step 2 — Update the real safe operating limits

1. Open `src/config.py`.
2. Replace the `SAFE_LIMITS` dict with the organizers' real WHP/FLP/BHP
   min/max values:
   ```python
   SAFE_LIMITS = {
       "WHP_psi": {"min": ..., "max": ...},
       "FLP_psi": {"min": ..., "max": ...},
       "BHP_psi": {"min": ..., "max": ...},
   }
   ```
3. Re-check `SAFETY_MARGIN` — it should stay roughly the size of the Stage-2
   validation RMSE you get in Step 1.4 above (printed by
   `stage2_model_identification.py`). If the real simulator has larger
   prediction error than the sample data, widen the margin a bit.
4. Re-run `python stage6_scenario_testing.py` — everything downstream
   (controller, dashboard, report) reads from this one dict automatically.

## ✅ Step 3 — Refresh all deliverables

Once Steps 1 & 2 are done:
- Re-run `node build_report.js` (or ask Claude to regenerate the Word report)
  to pull in the new plots/metrics.
- Update the "Next Steps" section of the technical report to confirm these
  are done, not pending.
- Re-deploy the Streamlit app (push to GitHub → Streamlit Cloud auto-redeploys).

---

**Why this is safe to do last-minute:** every stage (1→6), the MPC controller,
the FastAPI backend, and the Streamlit dashboard all read `SAFE_LIMITS` from
`config.py` and get their plant via `stage5_plant_interface.get_plant()` —
there is exactly ONE place to change data in each case, nothing is hardcoded
elsewhere.
