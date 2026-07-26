export default function MetricsCards({ metrics }) {
  if (!metrics) return null;
  const safe = metrics.safety_status === "SAFE";
  const errAbs = Math.abs(metrics.steady_state_error);
  const errGood = errAbs < 2;

  return (
    <>
      {/* Signature element: safety is the one thing that matters most --
          it gets its own full-width strip, not a card buried in a grid. */}
      <div className={`safety-strip ${safe ? "safe" : "unsafe"}`}>
        <div className="strip-icon">{safe ? "✓" : "!"}</div>
        <div>
          <div className="strip-title">{safe ? "Safe — all constraints held" : "Constraint violated"}</div>
          <div className="strip-sub">
            {safe
              ? "WHP, FLP and BHP stayed inside their limits for the full run"
              : `${metrics.constraint_violations} sample(s) outside safe limits`}
          </div>
        </div>
      </div>

      <div className="metrics-grid">
        <div className={`metric-card ${errGood ? "good" : ""}`}>
          <span className="metric-label">Final Oil Rate</span>
          <span className="metric-value">{metrics.final_actual_Q.toFixed(1)}</span>
          <span className="metric-sub">target {metrics.final_target_Q} bbl/hr</span>
        </div>
        <div className={`metric-card ${errGood ? "good" : "warn"}`}>
          <span className="metric-label">Steady-state error</span>
          <span className="metric-value">{metrics.steady_state_error.toFixed(2)}</span>
          <span className="metric-sub">bbl/hr from target</span>
        </div>
        <div className="metric-card">
          <span className="metric-label">Settling time</span>
          <span className="metric-value">
            {metrics.settling_time_hr !== null ? `${metrics.settling_time_hr.toFixed(0)} hr` : "—"}
          </span>
          <span className="metric-sub">{metrics.settling_time_hr !== null ? "" : "not reached"}</span>
        </div>
        <div className={`metric-card ${metrics.target_ever_infeasible ? "warn" : "good"}`}>
          <span className="metric-label">Target feasible?</span>
          <span className="metric-value">
            {metrics.target_ever_infeasible ? "No" : "Yes"}
          </span>
          <span className="metric-sub">{metrics.target_ever_infeasible ? "clamped to max safe rate" : "reached as requested"}</span>
        </div>
      </div>
    </>
  );
}