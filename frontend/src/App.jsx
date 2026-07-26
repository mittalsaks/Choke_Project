import { useEffect, useState } from "react";
import { getModel, simulate, runScenario, getHealth } from "./api";
import ScenarioCharts from "./ScenarioCharts";
import MetricsCards from "./MetricsCards";
import Loader from "./Loader";
import Landing from "./Landing";
import "./App.css";
import "./Landing.css";

const TABS = ["Process Model", "Live Simulator", "Standard Scenarios (A/B/C)"];

// Decorative animated background: a faint pipeline/schematic grid with
// pulses that travel along the lines, echoing fluid flowing through a
// choke/pipeline system -- the subject of the whole app.
function FlowBackground() {
  return (
    <div className="flow-bg" aria-hidden="true">
      <svg viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
        {Array.from({ length: 9 }).map((_, i) => (
          <line key={`g${i}`} x1={i * 180} y1="0" x2={i * 180} y2="900" className="flow-grid" />
        ))}
        {Array.from({ length: 6 }).map((_, i) => (
          <line key={`h${i}`} x1="0" y1={i * 160} x2="1440" y2={i * 160} className="flow-grid" />
        ))}

        <path d="M -50 160 L 400 160 L 480 260 L 900 260 L 980 140 L 1500 140" className="flow-line" />
        <path d="M -50 160 L 400 160 L 480 260 L 900 260 L 980 140 L 1500 140" className="flow-pulse" />

        <path d="M -50 520 L 300 520 L 360 440 L 760 440 L 820 560 L 1500 560" className="flow-line" />
        <path d="M -50 520 L 300 520 L 360 440 L 760 440 L 820 560 L 1500 560" className="flow-pulse d2" />

        <path d="M -50 740 L 500 740 L 560 660 L 1040 660 L 1100 780 L 1500 780" className="flow-line" />
        <path d="M -50 740 L 500 740 L 560 660 L 1040 660 L 1100 780 L 1500 780" className="flow-pulse d3" />

        <path d="M -50 330 L 200 330 L 260 380 L 1500 380" className="flow-line" />
        <path d="M -50 330 L 200 330 L 260 380 L 1500 380" className="flow-pulse d4" />
      </svg>
    </div>
  );
}

function ProcessModelTab({ modelInfo }) {
  if (!modelInfo) return <Loader label="Loading process model" />;
  const labels = {
    OilRate_bbl_hr: "Oil Flow Rate, Q (bbl/hr)",
    WHP_psi: "Wellhead Pressure, WHP (psi)",
    FLP_psi: "Flowline Pressure, FLP (psi)",
    BHP_psi: "Bottom Hole Pressure, BHP (psi)",
  };
  return (
    <div>
      <h3>Identified Process Model (Stage 1 &amp; 2)</h3>
      <div className="metrics-grid">
        {Object.entries(modelInfo.variables).map(([key, p]) => (
          <div className="metric-card" key={key}>
            <span className="metric-label">{labels[key]}</span>
            <span className="metric-value">a = {p.gain_a.toFixed(3)}</span>
            <span className="metric-sub">tau = {p.tau_hr.toFixed(2)} hr, R² = {p.gain_r2.toFixed(4)}</span>
          </div>
        ))}
      </div>
      <h4 style={{ marginTop: 24 }}>Safe operating limits</h4>
      <ul>
        {Object.entries(modelInfo.safe_limits).map(([key, lim]) => (
          <li key={key}>
            {labels[key]}: {lim.min} – {lim.max}
          </li>
        ))}
      </ul>
      <p className="hint">
        Choke: {modelInfo.choke_min}–{modelInfo.choke_max}%, max ramp{" "}
        {modelInfo.max_ramp_per_step}%/step, control interval {modelInfo.control_interval_hr} hr
      </p>
    </div>
  );
}

function LiveSimulatorTab() {
  const [initialChoke, setInitialChoke] = useState(30);
  const [targetQ, setTargetQ] = useState(130);
  const [hours, setHours] = useState(60);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const run = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await simulate(initialChoke, targetQ, hours);
      setResult(data);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <h3>Run the controller with your own settings</h3>
      <div className="controls-row">
        <label>
          Initial choke (%)
          <input
            type="number" min="0" max="100" value={initialChoke}
            onChange={(e) => setInitialChoke(Number(e.target.value))}
          />
        </label>
        <label>
          Target oil rate (bbl/hr)
          <input
            type="number" min="0" max="300" value={targetQ}
            onChange={(e) => setTargetQ(Number(e.target.value))}
          />
        </label>
        <label>
          Duration (hr)
          <input
            type="number" min="1" max="300" value={hours}
            onChange={(e) => setHours(Number(e.target.value))}
          />
        </label>
        <button onClick={run} disabled={loading}>
          {loading && <span className="btn-spin" />}
          {loading ? "Running" : "▶ Run controller"}
        </button>
      </div>

      {error && <p className="error">Error: {error}</p>}

      {loading && !result && <Loader label="Running closed-loop simulation" />}

      {result && (
        <>
          <MetricsCards metrics={result.metrics} />
          <ScenarioCharts series={result.series} safeLimits={result.safe_limits} />
        </>
      )}
    </div>
  );
}

function ScenariosTab() {
  const scenarios = [
    { key: "A", label: "Scenario A — Startup to Target" },
    { key: "B", label: "Scenario B — Target Tracking (100 → 150 bbl/hr)" },
    { key: "C", label: "Scenario C — Infeasible Target (300 bbl/hr)" },
  ];
  const [selected, setSelected] = useState("A");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const run = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await runScenario(selected);
      setResult(data);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <h3>Standard challenge scenarios</h3>
      <div className="controls-row">
        <select value={selected} onChange={(e) => setSelected(e.target.value)}>
          {scenarios.map((s) => (
            <option key={s.key} value={s.key}>{s.label}</option>
          ))}
        </select>
        <button onClick={run} disabled={loading}>
          {loading && <span className="btn-spin" />}
          {loading ? "Running" : "▶ Run scenario"}
        </button>
      </div>

      {error && <p className="error">Error: {error}</p>}

      {loading && !result && <Loader label={`Running scenario ${selected}`} />}

      {result && (
        <>
          <MetricsCards metrics={result.metrics} />
          <ScenarioCharts series={result.series} safeLimits={result.safe_limits} />
        </>
      )}
    </div>
  );
}

function Dashboard() {
  const [tab, setTab] = useState(TABS[0]);
  const [modelInfo, setModelInfo] = useState(null);
  const [plantStatus, setPlantStatus] = useState({ live: false, label: "checking…" });
  const [backendUp, setBackendUp] = useState(true);

  useEffect(() => {
    getModel().then(setModelInfo).catch(() => setBackendUp(false));
    getHealth()
      .then((h) =>
        setPlantStatus({
          live: h.plant === "real_simulator",
          label:
            h.plant === "real_simulator"
              ? "Live simulator connected"
              : "Internal validated model — real simulator not yet connected",
        })
      )
      .catch(() => setBackendUp(false));
  }, []);

  return (
    <>
      <header className="app-header">
        <div className="app-header-inner">
          <div>
            <h1>🛢️ Autonomous Production Choke Controller</h1>
            <p className="subtitle">Single Naturally Flowing Well · Real-Time Optimization</p>
          </div>
          <span className={`plant-badge ${plantStatus.live ? "live" : ""}`}>
            <span className="dot" />
            {plantStatus.label}
          </span>
        </div>
      </header>

      <div className="app-body">
        {!backendUp && (
          <p className="error">
            Cannot reach the backend API at http://localhost:8000. Make sure it's running:
            <br />
            <code>cd api && uvicorn main:app --reload --port 8000</code>
          </p>
        )}

        <nav className="tabs">
          {TABS.map((t) => (
            <button key={t} className={t === tab ? "tab active" : "tab"} onClick={() => setTab(t)}>
              {t}
            </button>
          ))}
        </nav>

        <main className="tab-content" key={tab}>
          {tab === "Process Model" && <ProcessModelTab modelInfo={modelInfo} />}
          {tab === "Live Simulator" && <LiveSimulatorTab />}
          {tab === "Standard Scenarios (A/B/C)" && <ScenariosTab />}
        </main>
      </div>
    </>
  );
}

export default function App() {
  // Same idea as landing.py's st.session_state.entered flag, just as
  // React state: landing shows first, "Enter Control Room" flips this
  // and the dashboard takes over -- one app, one continuous session.
  const [entered, setEntered] = useState(false);

  return (
    <div className="app">
      <FlowBackground />
      {entered ? <Dashboard /> : <Landing onEnter={() => setEntered(true)} />}
    </div>
  );
}