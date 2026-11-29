// Workout analysis chart (TrainingPeaks style): stacked tracks HR · pace · altitude · power over elapsed minutes,
// one shared crosshair + tooltip, lap ranges shaded (selected lap highlighted), HR zone bands behind the HR track.
// Presentation only — series, laps and zones come from training/views/workout.py.
import { useEffect, useMemo, useRef, useState } from 'react';
import { fmt } from '../ui';
import { niceTicks } from '../kit/TimeSeries';

export interface Series {
  t: number[]; hr: (number | null)[]; pace: (number | null)[]; alt: (number | null)[];
  power?: (number | null)[]; km?: (number | null)[];
}
export interface ChartLap { index: number; tStart?: number; tEnd?: number; synthetic?: boolean; }
export interface ChartZone { zone: string; lo: number; hi: number; }

interface Track {
  key: string; label: string; unit: string; color: string; values: (number | null)[]; h: number;
  invert?: boolean; area?: boolean; zones?: boolean; fmt: (v: number) => string;
}

function useWidth(initial = 900): [React.RefObject<HTMLDivElement>, number] {
  const ref = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(initial);
  useEffect(() => {
    if (!ref.current) return;
    const ro = new ResizeObserver(es => { const cw = es[0].contentRect.width; if (cw > 0) setW(cw); });
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref as React.RefObject<HTMLDivElement>, w];
}

/** 2nd–98th percentile range (clips GPS spikes). */
function clipRange(vals: (number | null)[]): { lo: number; hi: number } | null {
  const n = vals.filter((v): v is number => v != null && isFinite(v)).sort((a, b) => a - b);
  if (n.length < 2) return null;
  const lo = n[Math.floor(n.length * 0.02)], hi = n[Math.ceil(n.length * 0.98) - 1];
  const pad = (hi - lo) * 0.08 || 1;
  return { lo: lo - pad, hi: hi + pad };
}

export default function WorkoutChart({ s, laps, zones, showPace, selLap, onLap }: {
  s: Series; laps: ChartLap[]; zones: ChartZone[]; showPace: boolean; selLap: number | null; onLap: (i: number | null) => void;
}) {
  const [ref, W] = useWidth();
  const [hover, setHover] = useState<number | null>(null);
  const tracks: Track[] = useMemo(() => {
    const out: Track[] = [];
    if (s.hr.some(v => v != null)) out.push({ key: 'hr', label: 'HF', unit: 'bpm', color: 'var(--r)', values: s.hr, h: 150, zones: true, fmt: v => String(Math.round(v)) });
    if (showPace && s.pace.some(v => v != null)) out.push({ key: 'pace', label: 'Pace', unit: '/km', color: 'var(--b)', values: s.pace, h: 110, invert: true, fmt: v => fmt.pace(v) });
    if (s.alt.length) out.push({ key: 'alt', label: 'Höhe', unit: 'm', color: 'var(--tx3)', values: s.alt, h: 80, area: true, fmt: v => String(Math.round(v)) });
    if (s.power?.length) out.push({ key: 'power', label: 'Leistung', unit: 'W', color: 'var(--v)', values: s.power, h: 90, fmt: v => String(Math.round(v)) });
    return out;
  }, [s, showPace]);

  const n = s.t.length;
  if (n < 2 || !tracks.length) return <div className="text-sm text-tx3 py-6 text-center">Keine Sekundendaten.</div>;

  const padL = 46, padR = 12, gap = 10, padB = 22;
  const tMax = s.t[n - 1] || 1;
  const plotW = Math.max(10, W - padL - padR);
  const x = (t: number) => padL + (t / tMax) * plotW;
  const H = tracks.reduce((a, t) => a + t.h + gap, 0) + padB;
  let top = 0;
  const laid = tracks.map(tr => {
    const r = clipRange(tr.values) ?? { lo: 0, hi: 1 };
    const y0 = top;
    top += tr.h + gap;
    const y = (v: number) => {
      const c = Math.max(r.lo, Math.min(r.hi, v));
      const f = (c - r.lo) / (r.hi - r.lo || 1);
      return y0 + (tr.invert ? f : 1 - f) * tr.h;
    };
    let d = '', pen = false;
    tr.values.forEach((v, i) => {
      if (v == null) { pen = false; return; }
      d += `${pen ? 'L' : 'M'}${x(s.t[i]).toFixed(1)},${y(v).toFixed(1)} `; pen = true;
    });
    const ticks = niceTicks(r.lo, r.hi, 3).filter(t => t >= r.lo && t <= r.hi);
    return { tr, r, y0, y, d, ticks };
  });
  const xt = niceTicks(0, tMax, Math.max(3, Math.floor(plotW / 90))).filter(t => t >= 0 && t <= tMax);

  const idxAt = (px: number) => {
    const t = ((px - padL) / plotW) * tMax;
    if (t < 0 || t > tMax) return null;
    let best = 0;
    for (let i = 1; i < n; i++) if (Math.abs(s.t[i] - t) < Math.abs(s.t[best] - t)) best = i;
    return best;
  };
  const lapAt = (t: number) => laps.find(l => l.tStart != null && l.tEnd != null && t >= l.tStart && t <= l.tEnd)?.index ?? null;
  const placed = laps.filter(l => l.tStart != null && l.tEnd != null);
  const hv = hover != null ? hover : null;

  return (
    <div ref={ref} className="relative w-full select-none" style={{ height: H }}>
      <svg width={W} height={H} className="absolute inset-0 block"
        onMouseMove={e => setHover(idxAt(e.clientX - e.currentTarget.getBoundingClientRect().left))}
        onMouseLeave={() => setHover(null)}
        onClick={() => { if (hv == null) return; const l = lapAt(s.t[hv]); onLap(l === selLap ? null : l); }}
        style={{ cursor: placed.length > 1 ? 'pointer' : undefined }}>
        {laid.map(({ tr, r, y0, y, d, ticks }) => (
          <g key={tr.key}>
            <rect x={padL} y={y0} width={plotW} height={tr.h} fill="var(--s2)" opacity={0.35} />
            {/* zone bands (HR track) */}
            {tr.zones && zones.map(z => {
              const lo = Math.max(r.lo, z.lo), hi = Math.min(r.hi, z.hi + 1);
              if (hi <= lo) return null;
              const ya = y(hi), yb = y(lo);
              return (
                <g key={z.zone}>
                  <rect x={padL} y={ya} width={plotW} height={Math.max(0, yb - ya)} fill={`var(--${z.zone.toLowerCase()})`} opacity={0.1} />
                  <text x={padL + plotW - 4} y={ya + 11} textAnchor="end" fontSize={9} fill={`var(--${z.zone.toLowerCase()})`} opacity={0.8} fontFamily="JetBrains Mono">{z.zone}</text>
                </g>
              );
            })}
            {/* lap shading: every other lap faint, selected lap strong */}
            {placed.map(l => (l.index % 2 === 1 || l.index === selLap) && (
              <rect key={l.index} x={x(l.tStart!)} y={y0} width={Math.max(1, x(l.tEnd!) - x(l.tStart!))} height={tr.h}
                fill={l.index === selLap ? 'var(--o)' : 'var(--tx)'} opacity={l.index === selLap ? 0.16 : 0.04} />
            ))}
            {placed.length > 1 && placed.slice(1).map(l => (
              <line key={'b' + l.index} x1={x(l.tStart!)} x2={x(l.tStart!)} y1={y0} y2={y0 + tr.h} stroke="var(--ln2)" strokeDasharray="2 3" />
            ))}
            {ticks.map(t => (
              <g key={t}>
                <line x1={padL} x2={padL + plotW} y1={y(t)} y2={y(t)} stroke="var(--ln)" opacity={0.6} />
                <text x={padL - 6} y={y(t) + 3} textAnchor="end" fontSize={10} fill="var(--tx3)" fontFamily="JetBrains Mono">{tr.fmt(t)}</text>
              </g>
            ))}
            {tr.area && d && <path d={`${d} L${x(tMax)},${y0 + tr.h} L${x(0)},${y0 + tr.h} Z`} fill={tr.color} opacity={0.18} />}
            <path d={d} fill="none" stroke={tr.color} strokeWidth={1.5} strokeLinejoin="round" />
            <text x={padL + 4} y={y0 + 11} fontSize={10} fill={tr.color} fontFamily="JetBrains Mono">{tr.label} ({tr.unit}){tr.invert ? ' ↑ schneller' : ''}</text>
          </g>
        ))}
        {xt.map(t => (
          <text key={'x' + t} x={x(t)} y={H - 6} textAnchor="middle" fontSize={10} fill="var(--tx3)" fontFamily="JetBrains Mono">{Math.round(t)}′</text>
        ))}
        {hv != null && <line x1={x(s.t[hv])} x2={x(s.t[hv])} y1={0} y2={H - padB} stroke="var(--tx2)" opacity={0.7} />}
        {hv != null && laid.map(({ tr, y }) => {
          const v = tr.values[hv];
          return v == null ? null : <circle key={tr.key} cx={x(s.t[hv])} cy={y(v)} r={3} fill={tr.color} />;
        })}
      </svg>
      {hv != null && (
        <div className="pointer-events-none absolute top-1 z-10 rounded-[4px] border border-ln2 bg-s2 px-2.5 py-1.5 text-xs shadow-card min-w-[130px]"
          style={x(s.t[hv]) > W / 2 ? { right: W - x(s.t[hv]) + 10 } : { left: x(s.t[hv]) + 10 }}>
          <div className="font-mono text-tx2 mb-1">{fmt.secs(s.t[hv] * 60)}{lapAt(s.t[hv]) != null && ` · Runde ${lapAt(s.t[hv])! + 1}`}{s.km?.[hv] != null && ` · ${fmt.km(s.km[hv], 2)} km`}</div>
          {tracks.map(tr => (
            <div key={tr.key} className="flex items-center justify-between gap-3">
              <span className="inline-flex items-center gap-1.5 text-tx2"><span className="w-2 h-2 rounded-full" style={{ background: tr.color }} />{tr.label}</span>
              <span className="num text-tx">{tr.values[hv] == null ? '–' : `${tr.fmt(tr.values[hv]!)} ${tr.unit}`}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
