import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceLine,
} from "recharts";

function toRows(series) {
  return series.time_hr.map((t, i) => ({
    time_hr: t,
    target_Q: series.target_Q[i],
    OilRate_bbl_hr: series.OilRate_bbl_hr[i],
    WHP_psi: series.WHP_psi[i],
    FLP_psi: series.FLP_psi[i],
    BHP_psi: series.BHP_psi[i],
    choke_pct: series.choke_pct[i],
  }));
}

function safeDomain(rows, key, limit) {
  const vals = rows.map((r) => r[key]).filter((v) => typeof v === "number" && !isNaN(v));
  const dataMin = Math.min(...vals);
  const dataMax = Math.max(...vals);
  const lo = Math.min(dataMin, limit.min);
  const hi = Math.max(dataMax, limit.max);
  const pad = (hi - lo) * 0.08 || 1;
  return [Math.floor(lo - pad), Math.ceil(hi + pad)];
}

function niceTicks(domain, count = 5) {
  const [lo, hi] = domain;
  const step = (hi - lo) / (count - 1);
  return Array.from({ length: count }, (_, i) => Math.round(lo + i * step));
}

// Pick ~6 evenly spaced x-axis ticks instead of labeling every hour --
// a dense hourly axis (0,1,2,3...59) reads as noise, not signal.
function sparseTicks(rows, count = 6) {
  if (rows.length <= count) return rows.map((r) => r.time_hr);
  const step = (rows.length - 1) / (count - 1);
  return Array.from({ length: count }, (_, i) => rows[Math.round(i * step)].time_hr);
}

const GRID_STROKE = "#16202f";
const AXIS_TICK = { fontSize: 11, fill: "#6b7f93", fontFamily: "JetBrains Mono, monospace" };
const TOOLTIP_STYLE = {
  background: "#070b12",
  border: "1px solid #16202f",
  borderRadius: 8,
  fontSize: 12,
  fontFamily: "JetBrains Mono, monospace",
  color: "#eaf3fb",
};
const LIMIT_STROKE = "#ff5470";

// End-of-line dot: recharts only exposes a per-point dot renderer, so we
// draw nothing for interior points and a glowing circle on the last index.
function EndDot(color) {
  return function Dot(props) {
    const { cx, cy, index, payload, dataKey } = props;
    if (payload[dataKey] === undefined || payload[dataKey] === null) return null;
    // Only render on the final row of the dataset.
    if (props.dataLength !== undefined && index !== props.dataLength - 1) return null;
    return <circle cx={cx} cy={cy} r={5} fill={color} stroke="#030509" strokeWidth={1.5} />;
  };
}

function ChartCard({ title, children, signature }) {
  return (
    <div className={signature ? "chart-card signature" : "chart-card"}>
      <h4>{title}</h4>
      <ResponsiveContainer width="100%" height={signature ? 200 : 220}>
        {children}
      </ResponsiveContainer>
    </div>
  );
}

function PressureChart({ title, dataKey, color, gradientId, rows, limit }) {
  const domain = safeDomain(rows, dataKey, limit);
  const ticks = sparseTicks(rows);
  const lastIndex = rows.length - 1;

  return (
    <ChartCard title={title}>
      <AreaChart data={rows} margin={{ top: 5, right: 15, left: 0, bottom: 5 }}>
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity={0.45} />
            <stop offset="100%" stopColor={color} stopOpacity={0} />
          </linearGradient>
          <filter id={`glow-${gradientId}`} x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="3" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke={GRID_STROKE} />
        <XAxis dataKey="time_hr" ticks={ticks} tick={AXIS_TICK} stroke={GRID_STROKE} />
        <YAxis domain={domain} ticks={niceTicks(domain)} tick={AXIS_TICK} width={55} stroke={GRID_STROKE} />
        <Tooltip formatter={(v) => Number(v).toFixed(1)} contentStyle={TOOLTIP_STYLE} labelStyle={{ color: "#6b7f93" }} />
        <Area
          type="monotone"
          dataKey={dataKey}
          stroke={color}
          strokeWidth={2.5}
          fill={`url(#${gradientId})`}
          isAnimationActive={false}
          filter={`url(#glow-${gradientId})`}
          dot={(props) => (props.index === lastIndex ? <circle cx={props.cx} cy={props.cy} r={5} fill={color} stroke="#030509" strokeWidth={1.5} /> : null)}
          activeDot={{ r: 5, fill: color, stroke: "#030509", strokeWidth: 1.5 }}
        />
        <ReferenceLine y={limit.min} stroke={LIMIT_STROKE} strokeDasharray="5 4" strokeWidth={1.25}
          label={{ value: `min ${limit.min}`, position: "insideBottomLeft", fill: LIMIT_STROKE, fontSize: 10, fontFamily: "JetBrains Mono, monospace" }} />
        <ReferenceLine y={limit.max} stroke={LIMIT_STROKE} strokeDasharray="5 4" strokeWidth={1.25}
          label={{ value: `max ${limit.max}`, position: "insideTopLeft", fill: LIMIT_STROKE, fontSize: 10, fontFamily: "JetBrains Mono, monospace" }} />
      </AreaChart>
    </ChartCard>
  );
}

export default function ScenarioCharts({ series, safeLimits }) {
  const rows = toRows(series);
  const lastIndex = rows.length - 1;
  const chokeTicks = sparseTicks(rows);

  return (
    <div className="charts-grid">
      {/* SIGNATURE ELEMENT: the choke move is the controller's actual decision --
          full-width hero slot, glowing gradient-filled step area so ramp-limited
          steps read clearly and the final holding value pops with an end dot. */}
      <ChartCard title="Choke Position — the controller's decision (%)" signature>
        <AreaChart data={rows} margin={{ top: 5, right: 15, left: 0, bottom: 5 }}>
          <defs>
            <linearGradient id="chokeFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#5ec8ff" stopOpacity={0.55} />
              <stop offset="100%" stopColor="#5ec8ff" stopOpacity={0.03} />
            </linearGradient>
            <filter id="glow-choke" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="3.5" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke={GRID_STROKE} />
          <XAxis dataKey="time_hr" ticks={chokeTicks} tick={AXIS_TICK} stroke={GRID_STROKE} label={{ value: "hours", position: "insideBottom", offset: -5, fontSize: 11, fill: "#6b7f93" }} />
          <YAxis domain={[0, 100]} tick={AXIS_TICK} width={50} stroke={GRID_STROKE} />
          <Tooltip formatter={(v) => `${Number(v).toFixed(1)}%`} contentStyle={TOOLTIP_STYLE} labelStyle={{ color: "#6b7f93" }} />
          <Area
            type="stepAfter"
            dataKey="choke_pct"
            stroke="#5ec8ff"
            strokeWidth={3}
            fill="url(#chokeFill)"
            isAnimationActive={false}
            filter="url(#glow-choke)"
            dot={(props) => (props.index === lastIndex ? <circle cx={props.cx} cy={props.cy} r={5.5} fill="#5ec8ff" stroke="#030509" strokeWidth={1.5} /> : null)}
            activeDot={{ r: 5.5, fill: "#5ec8ff", stroke: "#030509", strokeWidth: 1.5 }}
          />
        </AreaChart>
      </ChartCard>

      <ChartCard title="Oil Flow Rate — Target vs Actual (bbl/hr)">
        <AreaChart data={rows} margin={{ top: 5, right: 15, left: 0, bottom: 5 }}>
          <defs>
            <linearGradient id="oilFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#3ee089" stopOpacity={0.45} />
              <stop offset="100%" stopColor="#3ee089" stopOpacity={0} />
            </linearGradient>
            <filter id="glow-oil" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="3" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke={GRID_STROKE} />
          <XAxis dataKey="time_hr" ticks={chokeTicks} tick={AXIS_TICK} stroke={GRID_STROKE} label={{ value: "hours", position: "insideBottom", offset: -5, fontSize: 11, fill: "#6b7f93" }} />
          <YAxis tick={AXIS_TICK} width={50} stroke={GRID_STROKE} />
          <Tooltip formatter={(v) => Number(v).toFixed(1)} contentStyle={TOOLTIP_STYLE} labelStyle={{ color: "#6b7f93" }} />
          <Legend wrapperStyle={{ fontSize: 12, fontFamily: "JetBrains Mono, monospace", color: "#6b7f93" }} />
          <Area
            type="monotone"
            dataKey="target_Q"
            name="Target Q"
            stroke="#f4b942"
            strokeWidth={2}
            strokeDasharray="7 4"
            fill="none"
            dot={false}
            isAnimationActive={false}
          />
          <Area
            type="monotone"
            dataKey="OilRate_bbl_hr"
            name="Actual Q"
            stroke="#3ee089"
            strokeWidth={2.75}
            fill="url(#oilFill)"
            isAnimationActive={false}
            filter="url(#glow-oil)"
            dot={(props) => (props.index === lastIndex ? <circle cx={props.cx} cy={props.cy} r={5} fill="#3ee089" stroke="#030509" strokeWidth={1.5} /> : null)}
            activeDot={{ r: 5, fill: "#3ee089", stroke: "#030509", strokeWidth: 1.5 }}
          />
        </AreaChart>
      </ChartCard>

      <PressureChart title="Wellhead Pressure — WHP (psi)" dataKey="WHP_psi" color="#a78bfa" gradientId="whpFill" rows={rows} limit={safeLimits.WHP_psi} />
      <PressureChart title="Flowline Pressure — FLP (psi)" dataKey="FLP_psi" color="#2dd4bf" gradientId="flpFill" rows={rows} limit={safeLimits.FLP_psi} />
      <PressureChart title="Bottom Hole Pressure — BHP (psi)" dataKey="BHP_psi" color="#f4b942" gradientId="bhpFill" rows={rows} limit={safeLimits.BHP_psi} />
    </div>
  );
}