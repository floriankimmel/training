// Time series panel body (shared kit). Presentation only.
// TimeChart: day axis, left/right y axes, lines/dots/bars/stacked bars, band, reference lines,
// hover tooltip of every series at that day, crosshair synced across all charts (crosshair.ts),
// optional click on a day.
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Legend, Empty } from '../ui';
import { setCrosshair, useCrosshair } from './crosshair';

export type Num = number | null | undefined;

export interface TSeries {
  key: string;
  label: string;
  color: string;
  values: Num[];
  kind?: 'line' | 'dots' | 'bar' | 'stack' | 'step';
  axis?: 'left' | 'right';
  dashed?: boolean;
  width?: number;
  opacity?: number;
  fmt?: (v: number) => string;
  hideInLegend?: boolean;
  hideInTooltip?: boolean;
}

export interface TBand { lo: Num[]; hi: Num[]; color: string; label: string; axis?: 'left' | 'right'; }
export interface TRef { value: number; label: string; color: string; axis?: 'left' | 'right'; dashed?: boolean; }

function useWidth<T extends HTMLElement>(initial = 720): [React.RefObject<T>, number] {
  const ref = useRef<T>(null);
  const [w, setW] = useState(initial);
  useEffect(() => {
    if (!ref.current) return;
    const ro = new ResizeObserver(es => { const cw = es[0].contentRect.width; if (cw > 0) setW(cw); });
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref as React.RefObject<T>, w];
}

/** ~n "nice" ticks covering [lo, hi]. */
export function niceTicks(lo: number, hi: number, n = 4): number[] {
  if (!isFinite(lo) || !isFinite(hi)) return [];
  if (lo === hi) { lo -= 1; hi += 1; }
  const raw = (hi - lo) / n, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw) ?? raw;
  const out: number[] = [];
  for (let t = Math.floor(lo / step) * step; t <= hi + step * 0.001; t += step) out.push(+t.toFixed(10));
  return out;
}

const MONTHS = ['Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez'];
const WD = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa'];
const dt = (iso: string) => new Date(iso.slice(0, 10) + 'T12:00:00');
export const dayLabel = (iso: string) => { const d = dt(iso); return `${WD[d.getDay()]} ${d.getDate()}.${d.getMonth() + 1}.`; };

export function TimeChart({
  days, series, band, refs = [], height = 220, yFmt = v => String(Math.round(v)), yFmtRight, markDay, onDay,
  zeroLeft = false, zeroRight = false, invertLeft = false, legend = true, gaps, footer,
}: {
  days: string[]; series: TSeries[]; band?: TBand; refs?: TRef[]; height?: number;
  yFmt?: (v: number) => string; yFmtRight?: (v: number) => string; markDay?: string; onDay?: (day: string) => void;
  zeroLeft?: boolean; zeroRight?: boolean; invertLeft?: boolean; legend?: boolean;
  /** true = day has no data (e.g. nutrition not logged) → faint marker on the x axis */
  gaps?: boolean[]; footer?: ReactNode;
}) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const [local, setLocal] = useState<number | null>(null);
  const synced = useCrosshair();
  const n = days.length;
  const syncedI = synced ? days.indexOf(synced) : -1;
  const hover = local ?? (syncedI >= 0 ? syncedI : null);
  const setHover = (i: number | null) => { setLocal(i); setCrosshair(i == null ? null : days[i]); };
  const hasRight = series.some(s => s.axis === 'right');
  const padL = 44, padR = hasRight ? 44 : 10, padT = 10, padB = 22;
  const H = height, plotW = Math.max(10, W - padL - padR), plotH = H - padT - padB;

  const scale = useMemo(() => {
    const mk = (axis: 'left' | 'right', zero: boolean) => {
      const vals: number[] = [];
      const ss = series.filter(s => (s.axis ?? 'left') === axis);
      const stacks = ss.filter(s => s.kind === 'stack');
      ss.filter(s => s.kind !== 'stack').forEach(s => s.values.forEach(v => v != null && isFinite(v) && vals.push(v)));
      if (stacks.length) for (let i = 0; i < n; i++) vals.push(stacks.reduce((a, s) => a + (s.values[i] ?? 0), 0));
      if (band && (band.axis ?? 'left') === axis) [...band.lo, ...band.hi].forEach(v => v != null && vals.push(v));
      refs.filter(r => (r.axis ?? 'left') === axis).forEach(r => vals.push(r.value));
      if (!vals.length) return null;
      let lo = Math.min(...vals), hi = Math.max(...vals);
      if (zero || ss.some(s => s.kind === 'bar' || s.kind === 'stack')) lo = Math.min(0, lo);
      const pad = (hi - lo) * 0.06 || 1;
      if (lo !== 0) lo -= pad;
      hi += pad;
      const ticks = niceTicks(lo, hi, 4).filter(t => t >= lo - 1e-9 && t <= hi + 1e-9);
      return { lo, hi, ticks };
    };
    return { left: mk('left', zeroLeft), right: mk('right', zeroRight) };
  }, [series, band, refs, n, zeroLeft, zeroRight]);

  if (!n || (!scale.left && !scale.right)) return <Empty>Keine Daten im Zeitraum.</Empty>;

  const slot = plotW / n;
  const x = (i: number) => padL + slot * (i + 0.5);
  const y = (v: number, axis: 'left' | 'right' = 'left') => {
    const s = scale[axis] ?? scale.left ?? scale.right!;
    const f = (v - s.lo) / (s.hi - s.lo || 1);
    return padT + ((axis === 'left' && invertLeft) ? f : 1 - f) * plotH;
  };
  const path = (vals: Num[], axis: 'left' | 'right', step = false) => {
    let d = '', pen = false, prevY = 0;
    vals.forEach((v, i) => {
      if (v == null || !isFinite(v)) { pen = false; return; }
      const yy = y(v, axis);
      if (step && pen) d += `L${x(i).toFixed(1)},${prevY.toFixed(1)} `;
      d += `${pen ? 'L' : 'M'}${x(i).toFixed(1)},${yy.toFixed(1)} `;
      pen = true; prevY = yy;
    });
    return d;
  };
  const bandPath = () => {
    if (!band) return '';
    const ax = band.axis ?? 'left';
    let d = '';
    let seg: number[] = [];
    const flush = () => {
      if (seg.length > 1) {
        d += seg.map((i, k) => `${k ? 'L' : 'M'}${x(i).toFixed(1)},${y(band.hi[i]!, ax).toFixed(1)}`).join(' ');
        d += ' ' + [...seg].reverse().map(i => `L${x(i).toFixed(1)},${y(band.lo[i]!, ax).toFixed(1)}`).join(' ') + ' Z ';
      }
      seg = [];
    };
    for (let i = 0; i < n; i++) { if (band.lo[i] != null && band.hi[i] != null) seg.push(i); else flush(); }
    flush();
    return d;
  };

  // x ticks: month starts for long ranges, else every k days
  const xt: { i: number; label: string }[] = [];
  const monthly = n > 1 && (dt(days[1]).getTime() - dt(days[0]).getTime()) / 864e5 >= 27;
  if (monthly) {
    const k = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(plotW / 56))));
    days.forEach((d, i) => { if ((n - 1 - i) % k === 0) { const t = dt(d); xt.push({ i, label: `${MONTHS[t.getMonth()]}${t.getMonth() === 0 || i === 0 ? ` ’${String(t.getFullYear()).slice(2)}` : ''}` }); } });
  } else if (n > 120) days.forEach((d, i) => { const t = dt(d); if (t.getDate() === 1) xt.push({ i, label: MONTHS[t.getMonth()] }); });
  else {
    const k = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(plotW / 70))));
    days.forEach((d, i) => { if ((n - 1 - i) % k === 0) { const t = dt(d); xt.push({ i, label: `${t.getDate()}.${t.getMonth() + 1}.` }); } });
  }

  const stacks = series.filter(s => s.kind === 'stack');
  const bars = series.filter(s => s.kind === 'bar');
  const bw = Math.max(1, slot * (bars.length > 1 ? 0.8 / bars.length : 0.72));
  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
    const i = Math.floor((e.clientX - r.left - padL) / slot);
    setHover(i >= 0 && i < n ? i : null);
  };
  const fmtFor = (s: TSeries) => s.fmt ?? (s.axis === 'right' && yFmtRight ? yFmtRight : yFmt);
  const markI = markDay ? days.indexOf(markDay) : -1;

  return (
    <div className="flex flex-col gap-2 min-w-0">
      <div ref={ref} className="relative w-full overflow-hidden" style={{ height: H }}>
        <svg width={W} height={H} className="absolute inset-0 block select-none" onMouseMove={onMove} onMouseLeave={() => setHover(null)}
          onClick={() => hover != null && onDay?.(days[hover])} style={{ cursor: onDay ? 'pointer' : undefined }}>
          {scale.left?.ticks.map(t => (
            <g key={'l' + t}>
              <line x1={padL} x2={W - padR} y1={y(t)} y2={y(t)} stroke="var(--ln)" />
              <text x={padL - 6} y={y(t) + 3} textAnchor="end" fontSize={10} fill="var(--tx3)" fontFamily="JetBrains Mono">{yFmt(t)}</text>
            </g>
          ))}
          {hasRight && scale.right?.ticks.map(t => (
            <text key={'r' + t} x={W - padR + 6} y={y(t, 'right') + 3} fontSize={10} fill="var(--tx3)" fontFamily="JetBrains Mono">{(yFmtRight ?? yFmt)(t)}</text>
          ))}
          {!scale.left && scale.right?.ticks.map(t => <line key={'rg' + t} x1={padL} x2={W - padR} y1={y(t, 'right')} y2={y(t, 'right')} stroke="var(--ln)" />)}
          {xt.map(t => (
            <text key={'x' + t.i} x={x(t.i)} y={H - 6} textAnchor="middle" fontSize={10} fill="var(--tx3)" fontFamily="JetBrains Mono">{t.label}</text>
          ))}
          {markI >= 0 && <rect x={x(markI) - slot / 2} y={padT} width={slot} height={plotH} fill="var(--tx)" opacity={0.07} />}
          {band && <path d={bandPath()} fill={band.color} opacity={0.14} />}
          {gaps?.map((g, i) => g && <rect key={'g' + i} x={x(i) - Math.max(1, slot * 0.3)} y={padT + plotH - 2} width={Math.max(2, slot * 0.6)} height={2} fill="var(--tx3)" opacity={0.35} />)}
          {stacks.length > 0 && days.map((_, i) => {
            let acc = 0;
            return (
              <g key={'s' + i}>
                {stacks.map(s => {
                  const v = s.values[i];
                  if (!v) return null;
                  const ax = s.axis ?? 'left';
                  const y0 = y(acc, ax), y1 = y(acc + v, ax);
                  acc += v;
                  return <rect key={s.key} x={x(i) - bw / 2} y={y1} width={bw} height={Math.max(0.5, y0 - y1)} fill={s.color} opacity={s.opacity ?? 0.9} />;
                })}
              </g>
            );
          })}
          {bars.map((s, bi) => s.values.map((v, i) => {
            if (v == null || !isFinite(v) || v === 0) return null;
            const ax = s.axis ?? 'left';
            const off = bars.length > 1 ? (bi - (bars.length - 1) / 2) * bw : 0;
            const y0 = y(0, ax), y1 = y(v, ax);
            return <rect key={s.key + i} x={x(i) - bw / 2 + off} y={Math.min(y0, y1)} width={bw} height={Math.max(0.5, Math.abs(y0 - y1))} rx={Math.min(2, bw / 3)} fill={s.color} opacity={s.opacity ?? 0.85} />;
          }))}
          {refs.map(r => (
            <g key={r.label}>
              <line x1={padL} x2={W - padR} y1={y(r.value, r.axis)} y2={y(r.value, r.axis)} stroke={r.color} strokeDasharray={r.dashed === false ? undefined : '4 4'} strokeWidth={1.2} />
              <text x={W - padR - 4} y={y(r.value, r.axis) - 4} textAnchor="end" fontSize={10} fill={r.color} fontFamily="JetBrains Mono">{r.label}</text>
            </g>
          ))}
          {series.filter(s => s.kind === 'line' || s.kind === 'step' || !s.kind).map(s => (
            <path key={s.key} d={path(s.values, s.axis ?? 'left', s.kind === 'step')} fill="none" stroke={s.color} strokeWidth={s.width ?? 2}
              strokeDasharray={s.dashed ? '5 4' : undefined} strokeLinejoin="round" strokeLinecap="round" opacity={s.opacity ?? 1} />
          ))}
          {series.filter(s => s.kind === 'line' || s.kind === 'step' || !s.kind).map(s => s.values.map((v, i) => {
            const lone = v != null && isFinite(v) && (s.values[i - 1] == null) && (s.values[i + 1] == null);
            return lone ? <circle key={s.key + 'lone' + i} cx={x(i)} cy={y(v!, s.axis ?? 'left')} r={3} fill={s.color} opacity={s.opacity ?? 1} /> : null;
          }))}
          {series.filter(s => s.kind === 'dots').map(s => s.values.map((v, i) => v != null && isFinite(v) && (
            <circle key={s.key + i} cx={x(i)} cy={y(v, s.axis ?? 'left')} r={n > 200 ? 1.6 : n > 60 ? 2.2 : 3} fill={s.color} opacity={s.opacity ?? 0.55} />
          )))}
          {hover != null && <line x1={x(hover)} x2={x(hover)} y1={padT} y2={padT + plotH} stroke="var(--tx2)" strokeWidth={1} opacity={0.6} />}
        </svg>
        {local != null && hover != null && (
          <div className="pointer-events-none absolute top-1 z-10 rounded-lg border border-ln2 bg-s2 px-2.5 py-1.5 text-xs shadow-card min-w-[140px]"
            style={x(hover) > W / 2 ? { right: W - x(hover) + 10 } : { left: x(hover) + 10 }}>
            <div className="font-mono text-tx2 mb-1">{dayLabel(days[hover])}</div>
            {series.filter(s => !s.hideInTooltip).map(s => {
              const v = s.values[hover];
              return (
                <div key={s.key} className="flex items-center justify-between gap-3">
                  <span className="inline-flex items-center gap-1.5 text-tx2"><span className="w-2 h-2 rounded-full" style={{ background: s.color }} />{s.label}</span>
                  <span className="num text-tx">{v == null || !isFinite(v) ? '–' : fmtFor(s)(v)}</span>
                </div>
              );
            })}
            {band && band.lo[hover] != null && (
              <div className="flex justify-between gap-3 text-tx3"><span>{band.label}</span>
                <span className="num">{yFmt(band.lo[hover]!)}–{yFmt(band.hi[hover]!)}</span></div>
            )}
            {gaps?.[hover] && <div className="text-tx3">nicht erfasst</div>}
          </div>
        )}
      </div>
      {legend && (
        <Legend items={[
          ...series.filter(s => !s.hideInLegend).map(s => ({ label: s.label, color: s.color, dashed: s.dashed })),
          ...(band ? [{ label: band.label, color: band.color }] : []),
          ...refs.map(r => ({ label: r.label, color: r.color, dashed: true })),
        ]} />
      )}
      {footer}
    </div>
  );
}

/** Scatter with least-squares fit line (display only; r comes from the core). */
export function Scatter({ points, xFmt = v => String(Math.round(v)), yFmt = v => String(Math.round(v)), color = 'var(--b)', height = 200, highlight }: {
  points: { x: number; y: number; day: string }[]; xFmt?: (v: number) => string; yFmt?: (v: number) => string;
  color?: string; height?: number; highlight?: string;
}) {
  const [ref, W] = useWidth<HTMLDivElement>(360);
  const [hover, setHover] = useState<number | null>(null);
  if (points.length < 3) return <Empty>Zu wenig Punkte.</Empty>;
  const padL = 40, padB = 22, padT = 8, padR = 8, H = height;
  const xs = points.map(p => p.x), ys = points.map(p => p.y);
  const xl = Math.min(...xs), xh = Math.max(...xs), yl = Math.min(...ys), yh = Math.max(...ys);
  const xp = (xh - xl) * 0.05 || 1, yp = (yh - yl) * 0.08 || 1;
  const X = (v: number) => padL + ((v - (xl - xp)) / (xh - xl + 2 * xp)) * (W - padL - padR);
  const Y = (v: number) => padT + (1 - (v - (yl - yp)) / (yh - yl + 2 * yp)) * (H - padT - padB);
  const mx = xs.reduce((a, b) => a + b, 0) / xs.length, my = ys.reduce((a, b) => a + b, 0) / ys.length;
  const den = xs.reduce((a, v) => a + (v - mx) ** 2, 0);
  const slope = den ? xs.reduce((a, v, i) => a + (v - mx) * (ys[i] - my), 0) / den : 0;
  const fy = (v: number) => my + slope * (v - mx);
  const recent = new Set(points.slice(-7).map(p => p.day));
  return (
    <div ref={ref} className="relative w-full overflow-hidden" style={{ height: H }}>
      <svg width={W} height={H} className="absolute inset-0 block">
        {niceTicks(yl - yp, yh + yp, 4).filter(t => t >= yl - yp && t <= yh + yp).map(t => (
          <g key={'y' + t}><line x1={padL} x2={W - padR} y1={Y(t)} y2={Y(t)} stroke="var(--ln)" />
            <text x={padL - 6} y={Y(t) + 3} textAnchor="end" fontSize={10} fill="var(--tx3)" fontFamily="JetBrains Mono">{yFmt(t)}</text></g>
        ))}
        {niceTicks(xl - xp, xh + xp, 4).filter(t => t >= xl - xp && t <= xh + xp).map(t => (
          <text key={'x' + t} x={X(t)} y={H - 6} textAnchor="middle" fontSize={10} fill="var(--tx3)" fontFamily="JetBrains Mono">{xFmt(t)}</text>
        ))}
        {points.map((p, i) => (
          <circle key={i} cx={X(p.x)} cy={Y(p.y)} r={p.day === highlight ? 5 : recent.has(p.day) ? 3.5 : 2.4}
            fill={p.day === highlight || recent.has(p.day) ? 'var(--tx)' : color} opacity={p.day === highlight || recent.has(p.day) ? 0.95 : 0.4}
            onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} />
        ))}
        <line x1={X(xl)} x2={X(xh)} y1={Y(fy(xl))} y2={Y(fy(xh))} stroke={color} strokeWidth={2} strokeDasharray="6 4" />
      </svg>
      {hover != null && (
        <div className="pointer-events-none absolute top-1 right-1 rounded-lg border border-ln2 bg-s2 px-2 py-1 text-xs">
          <span className="font-mono text-tx2">{dayLabel(points[hover].day)}</span>{' '}
          <span className="num">{xFmt(points[hover].x)} → {yFmt(points[hover].y)}</span>
        </div>
      )}
    </div>
  );
}

/** Range picker as links (?range=N, other params kept). */
export function RangeLinks({ ranges, current, params = {} }: { ranges: number[]; current: number; params?: Record<string, string | undefined> }) {
  const label = (r: number) => (r >= 365 ? '1 J' : r >= 180 ? '6 M' : `${r} T`);
  return (
    <div className="inline-flex rounded-xl border border-ln2 p-0.5">
      {ranges.map(r => {
        const q = new URLSearchParams();
        Object.entries({ ...params, range: String(r) }).forEach(([k, v]) => v && q.set(k, v));
        return (
          <a key={r} href={`?${q}`} className={`px-3 py-1.5 rounded-[10px] text-xs font-semibold ${r === current ? 'bg-tx text-on' : 'text-tx2 hover:bg-s2'}`}>{label(r)}</a>
        );
      })}
    </div>
  );
}

/** Clock minutes after 18:00 → "23:40". */
export function clockFmt(v: number): string {
  const t = (Math.round(v) + 18 * 60) % (24 * 60);
  return `${String(Math.floor(t / 60)).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`;
}

