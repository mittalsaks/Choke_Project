import { useEffect, useState } from "react";

// Signature element: a live-looking hero readout that mirrors the real
// dashboard's metric cards, so the landing page reads as "this is already
// running" rather than a static marketing screen. The sparkline is a fixed
// illustrative curve (climbing to target) -- not live data, just a preview
// of the shape the controller produces once you're inside.
const SPARK_POINTS = [
  4, 22, 46, 78, 118, 150, 168, 178, 183, 186, 187, 188,
];

function Sparkline() {
  const w = 480;
  const h = 90;
  const max = Math.max(...SPARK_POINTS);
  const min = Math.min(...SPARK_POINTS);
  const step = w / (SPARK_POINTS.length - 1);
  const norm = (v) => h - ((v - min) / (max - min)) * (h - 10) - 5;

  const linePath = SPARK_POINTS.map((v, i) => `${i === 0 ? "M" : "L"} ${i * step} ${norm(v)}`).join(" ");
  const areaPath = `${linePath} L ${w} ${h} L 0 ${h} Z`;

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="spark-svg" preserveAspectRatio="none">
      <defs>
        <linearGradient id="sparkFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#5ec8ff" stopOpacity="0.35" />
          <stop offset="100%" stopColor="#5ec8ff" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={areaPath} fill="url(#sparkFill)" />
      <path d={linePath} fill="none" stroke="#5ec8ff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      <line x1="0" y1={norm(max) - 4} x2={w} y2={norm(max) - 4} stroke="#3c4a5c" strokeDasharray="4 4" strokeWidth="1" />
      <circle cx={w} cy={norm(SPARK_POINTS[SPARK_POINTS.length - 1])} r="4" fill="#d6f0ff" />
    </svg>
  );
}

export default function Landing({ onEnter }) {
  // Small ambient tick so the hero card feels alive without pulling in
  // real data -- the value gently breathes around the target.
  const [flow, setFlow] = useState(148.2);

  useEffect(() => {
    const id = setInterval(() => {
      setFlow((f) => {
        const next = f + (Math.random() - 0.5) * 0.6;
        return Math.min(150.4, Math.max(146.8, next));
      });
    }, 2200);
    return () => clearInterval(id);
  }, []);

  return (
    <div className="landing">
      <header className="landing-topbar">
        <span className="landing-well">
          <span className="well-dot" /> Well OF-14 · Naturally Flowing
        </span>
        <span className="landing-live-badge">
          <span className="dot" /> Live Predictive Control
        </span>
      </header>

      <div className="landing-grid">
        <div className="landing-copy">
          <h1>
            Autonomous Production
            <br />
            <span className="accent">Choke</span> Controller
          </h1>
          <p className="landing-sub">
            A self-tuning predictive controller for a single naturally flowing oil well —
            drives the choke to hit production targets while wellhead, flowline and
            bottom-hole pressure stay inside their safe envelope.
          </p>

          <div className="landing-specs">
            <div className="spec">
              <span className="spec-label">Choke Range</span>
              <span className="spec-value">0–100%</span>
            </div>
            <div className="spec">
              <span className="spec-label">Ramp Limit</span>
              <span className="spec-value">±5%/hr</span>
            </div>
            <div className="spec">
              <span className="spec-label">Control Interval</span>
              <span className="spec-value">1 hr</span>
            </div>
          </div>

          <div className="landing-cta-row">
            <button className="landing-cta" onClick={onEnter}>
              Enter Control Room <span className="cta-arrow">→</span>
            </button>
            <span className="landing-cta-hint">
              Simplified MPC · <b>Brute-force safe candidate selection</b>
            </span>
          </div>
        </div>

        <div className="landing-hero-card">
          <div className="hero-card-top">
            <span className="hero-card-label">Oil Flow Rate</span>
            <span className="hero-card-status">
              <span className="status-dot" /> On Target
            </span>
          </div>
          <div className="hero-card-value">
            {flow.toFixed(1)} <span className="hero-card-unit">bbl/hr</span>
          </div>
          <div className="hero-card-target">
            target <b>150 bbl/hr</b> · steady-state error 0.69
          </div>

          <Sparkline />

          <div className="hero-card-sub-grid">
            <div className="sub-readout">
              <span className="sub-label">WHP</span>
              <span className="sub-value">275 psi</span>
            </div>
            <div className="sub-readout">
              <span className="sub-label">FLP</span>
              <span className="sub-value">178 psi</span>
            </div>
            <div className="sub-readout">
              <span className="sub-label">BHP</span>
              <span className="sub-value">3,050 psi</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}