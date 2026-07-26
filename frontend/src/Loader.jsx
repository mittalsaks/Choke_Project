// Gauge-style loader: a sweeping needle inside a pressure-dial ring,
// themed to match the well-control subject matter instead of a generic spinner.
export default function Loader({ label = "Initializing control loop" }) {
  return (
    <div className="loader-wrap">
      <svg viewBox="0 0 120 120" className="loader-gauge" width="84" height="84">
        <circle cx="60" cy="60" r="52" className="loader-ring-bg" />
        <circle cx="60" cy="60" r="52" className="loader-ring-sweep" />
        {Array.from({ length: 24 }).map((_, i) => {
          const angle = (i / 24) * 360;
          return (
            <line
              key={i}
              x1="60" y1="10" x2="60" y2="18"
              className="loader-tick"
              transform={`rotate(${angle} 60 60)`}
              style={{ animationDelay: `${(i / 24) * 1.4}s` }}
            />
          );
        })}
        <g className="loader-needle">
          <line x1="60" y1="60" x2="60" y2="22" />
          <circle cx="60" cy="60" r="5" />
        </g>
      </svg>
      <div className="loader-text">
        {label}
        <span className="loader-dots"><span>.</span><span>.</span><span>.</span></span>
      </div>
    </div>
  );
}