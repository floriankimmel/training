// Category-axis charts (weeks, runs, periods) for Belastung + Form & Fortschritt; day axes use kit/TimeSeries.
// Pure presentation (ADR 0001). Rendered at the container's pixel width so text never stretches.
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Empty, Legend } from '../ui';

const MONO = 'JetBrains Mono, ui-monospace, monospace';

function useWidth(initial = 640): [React.RefObject<HTMLDivElement | null>, number] {
  const ref = useRef<HTMLDivElement | null>(null);
  const [w, setW] = useState(initial);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    setW(el.clientWidth || initial);
    const ro = new ResizeObserver(e => setW(Math.max(200, e[0].contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, [initial]);
  return [ref, w];
}

/** ~count "nice" ticks covering [lo, hi]. */
export function niceTicks(lo: number, hi: number, count = 4): number[] {
  if (!isFinite(lo) || !isFinite(hi)) return [];
  if (hi - lo < 1e-9) { hi = lo + 1; }
  const raw = (hi - lo) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw) ?? raw;
  const out: number[] = [];
  for (let v = Math.floor(lo / step) * step; v <= hi + step * 1e-6; v += step) out.push(+v.toFixed(10));
  return out;
}

export interface Tip { i: number; x: number; }

function Tooltip({ x, width, children }: { x: number; width: number; children: ReactNode }) {
  const left = Math.min(Math.max(8, x + 12), Math.max(8, width - 220));
  return (
    <div className="pointer-events-none absolute top-0 z-10 w-[210px] rounded-[4px] border border-ln2 bg-s2 px-2.5 py-1.5 text-xs text-tx2 shadow-card"
      style={{ left }}>
      {children}
    </div>
  );
}

function XLabels({ labels, x, H, padB, highlight, every }: {
  labels: string[]; x: (i: number) => number; H: number; padB: number; highlight?: number | null; every: number;
}) {
  return (
    <>
      {labels.map((l, i) => (i % every === 0 || i === highlight) && (
        <text key={i} x={x(i)} y={H - padB + 14} textAnchor="middle" fontSize={10} fontFamily={MONO}
          fill={i === highlight ? 'var(--tx)' : 'var(--tx3)'}>{l}</text>
      ))}
    </>
  );
}

export interface BarSeriesDef { key: string; label: string; color: string; }

/** Stacked (or single) vertical bars with y-axis, optional reference line, markers and hover readout. */
export function BarChart({ labels, series, data, height = 220, yFmt = v => String(Math.round(v)), refLine, highlight,
  markers, tooltip, colorOf, percent = false }: {
  labels: string[]; series: BarSeriesDef[]; data: Record<string, number>[]; height?: number; yFmt?: (v: number) => string;
  refLine?: { value: number; label: string } | null; highlight?: number | null; markers?: (string | null)[];
  tooltip?: (i: number) => ReactNode; colorOf?: (i: number, key: string) => string | undefined; percent?: boolean;
}) {
  const [ref, W] = useWidth();
  const [tip, setTip] = useState<Tip | null>(null);
  const H = height, padL = 44, padR = 8, padT = 14, padB = 22;
  const totals = data.map(d => series.reduce((s, k) => s + (d[k.key] ?? 0), 0));
  const maxV = percent ? 100 : Math.max(1e-9, ...totals, refLine?.value ?? 0);
  const ticks = niceTicks(0, maxV, 4);
  const top = percent ? 100 : ticks[ticks.length - 1] || maxV;
  const n = Math.max(1, labels.length);
  const slot = (W - padL - padR) / n;
  const bw = Math.max(2, Math.min(36, slot * 0.68));
  const x = (i: number) => padL + slot * (i + 0.5);
  const y = (v: number) => padT + (1 - v / top) * (H - padT - padB);
  const every = Math.ceil(n / Math.max(2, Math.floor((W - padL) / 56)));
  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = e.clientX - r.left;
    const i = Math.floor((px - padL) / slot);
    setTip(i >= 0 && i < n ? { i, x: px } : null);
  };
  return (
    <div className="flex flex-col gap-2">
      <div ref={ref} className="relative w-full">
        <svg width={W} height={H} onMouseMove={onMove} onMouseLeave={() => setTip(null)} role="img">
          {ticks.map(t => (
            <g key={t}>
              <line x1={padL} x2={W - padR} y1={y(t)} y2={y(t)} stroke="var(--ln)" />
              <text x={padL - 6} y={y(t) + 3} textAnchor="end" fontSize={10} fontFamily={MONO} fill="var(--tx3)">{yFmt(t)}</text>
            </g>
          ))}
          {tip && <rect x={padL + slot * tip.i} y={padT} width={slot} height={H - padT - padB} fill="var(--tx)" opacity={0.07} />}
          {data.map((d, i) => {
            let acc = 0;
            const tot = totals[i] || 1;
            return (
              <g key={i}>
                {series.map(s => {
                  let v = d[s.key] ?? 0;
                  if (!v) return null;
                  if (percent) v = (v / tot) * 100;
                  const y0 = y(acc), y1 = y(acc + v);
                  acc += v;
                  return <rect key={s.key} x={x(i) - bw / 2} y={y1} width={bw} height={Math.max(1, y0 - y1)}
                    fill={colorOf?.(i, s.key) ?? s.color} opacity={0.85} rx={1} />;
                })}
                {highlight === i && <rect x={x(i) - slot / 2} y={padT} width={slot} height={H - padT - padB}
                  fill="var(--tx)" opacity={0.07} />}
                {markers?.[i] && (
                  <text x={x(i)} y={y(0) - 4} textAnchor="middle" fontSize={11} fill="var(--r)">{markers[i]}</text>
                )}
              </g>
            );
          })}
          {refLine && refLine.value > 0 && (
            <g>
              <line x1={padL} x2={W - padR} y1={y(refLine.value)} y2={y(refLine.value)} stroke="var(--tx2)" strokeDasharray="4 4" />
              <text x={W - padR} y={y(refLine.value) - 4} textAnchor="end" fontSize={10} fontFamily={MONO} fill="var(--tx2)">{refLine.label}</text>
            </g>
          )}
          <XLabels labels={labels} x={x} H={H} padB={padB} highlight={highlight} every={every} />
        </svg>
        {tip && (
          <Tooltip x={tip.x} width={W}>
            {tooltip ? tooltip(tip.i) : (
              <>
                <div className="font-semibold text-tx mb-1">{labels[tip.i]}</div>
                {series.map(s => (
                  <div key={s.key} className="flex justify-between gap-3">
                    <span className="inline-flex items-center gap-1.5"><span className="w-2 h-2 rounded-sm" style={{ background: s.color }} />{s.label}</span>
                    <span className="num text-tx">{yFmt(data[tip.i][s.key] ?? 0)}</span>
                  </div>
                ))}
                {series.length > 1 && <div className="flex justify-between border-t border-ln mt-1 pt-1"><span>Summe</span><span className="num text-tx">{yFmt(totals[tip.i])}</span></div>}
              </>
            )}
          </Tooltip>
        )}
      </div>
      {series.length > 1 && <Legend items={series.map(s => ({ label: s.label, color: s.color }))} />}
    </div>
  );
}

export interface LineDef { label: string; color: string; values: (number | null)[]; dashed?: boolean; area?: boolean; }

/** Multi-series line chart: y-axis, optional shaded bands + reference lines, crosshair readout. */
export function LineChart({ labels, series, height = 200, yFmt = v => String(Math.round(v)), invert = false, bands = [],
  refLines = [], yMin, yMax, tooltip, highlight, legend = true }: {
  labels: string[]; series: LineDef[]; height?: number; yFmt?: (v: number) => string; invert?: boolean;
  bands?: { from: number; to: number; color: string; label?: string }[];
  refLines?: { value: number; label: string; color?: string }[]; yMin?: number; yMax?: number;
  tooltip?: (i: number) => ReactNode; highlight?: number | null; legend?: boolean;
}) {
  const [ref, W] = useWidth();
  const [tip, setTip] = useState<Tip | null>(null);
  const nums = series.flatMap(s => s.values.filter((v): v is number => v != null && isFinite(v)));
  if (!nums.length) return <Empty>Keine Daten im Zeitraum.</Empty>;
  const extra = [...refLines.map(r => r.value)];
  let lo = yMin ?? Math.min(...nums, ...extra), hi = yMax ?? Math.max(...nums, ...extra);
  const pad = (hi - lo || Math.abs(hi) || 1) * 0.08;
  if (yMin == null) lo -= pad;
  if (yMax == null) hi += pad;
  const ticks = niceTicks(lo, hi, 4).filter(t => t >= lo - 1e-9 && t <= hi + 1e-9);
  const H = height, padL = 48, padR = 10, padT = 10, padB = 22;
  const n = labels.length;
  const x = (i: number) => n <= 1 ? (padL + W - padR) / 2 : padL + (i / (n - 1)) * (W - padL - padR);
  const y = (v: number) => {
    const f = (Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo || 1);
    return padT + (invert ? f : 1 - f) * (H - padT - padB);
  };
  const every = Math.ceil(n / Math.max(2, Math.floor((W - padL) / 64)));
  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = e.clientX - r.left;
    const i = n <= 1 ? 0 : Math.round(((px - padL) / (W - padL - padR)) * (n - 1));
    setTip(i >= 0 && i < n ? { i, x: px } : null);
  };
  return (
    <div className="flex flex-col gap-2">
      <div ref={ref} className="relative w-full">
        <svg width={W} height={H} onMouseMove={onMove} onMouseLeave={() => setTip(null)} role="img">
          {bands.map((b, k) => {
            const y1 = y(invert ? b.from : b.to), y2 = y(invert ? b.to : b.from);
            return (
              <g key={k}>
                <rect x={padL} width={W - padL - padR} y={Math.min(y1, y2)} height={Math.max(0, Math.abs(y2 - y1))} fill={b.color} />
                {b.label && <text x={padL + 6} y={Math.min(y1, y2) + 12} fontSize={10} fontFamily={MONO} fill="var(--tx3)">{b.label}</text>}
              </g>
            );
          })}
          {ticks.map(t => (
            <g key={t}>
              <line x1={padL} x2={W - padR} y1={y(t)} y2={y(t)} stroke="var(--ln)" />
              <text x={padL - 6} y={y(t) + 3} textAnchor="end" fontSize={10} fontFamily={MONO} fill="var(--tx3)">{yFmt(t)}</text>
            </g>
          ))}
          {refLines.map((r, k) => (
            <g key={k}>
              <line x1={padL} x2={W - padR} y1={y(r.value)} y2={y(r.value)} stroke={r.color ?? 'var(--tx2)'} strokeDasharray="4 4" />
              <text x={W - padR} y={y(r.value) - 4} textAnchor="end" fontSize={10} fontFamily={MONO} fill={r.color ?? 'var(--tx2)'}>{r.label}</text>
            </g>
          ))}
          {highlight != null && <line x1={x(highlight)} x2={x(highlight)} y1={padT} y2={H - padB} stroke="var(--ln2)" />}
          {tip && <line x1={x(tip.i)} x2={x(tip.i)} y1={padT} y2={H - padB} stroke="var(--tx3)" />}
          {series.map(s => {
            let d = '', pen = false;
            s.values.forEach((v, i) => {
              if (v == null || !isFinite(v)) { pen = false; return; }
              d += `${pen ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)} `; pen = true;
            });
            const pts = s.values.map((v, i) => [v, i] as const).filter(([v]) => v != null && isFinite(v as number));
            const area = s.area && pts.length > 1
              ? `M${x(pts[0][1])},${y(invert ? hi : lo)} ` + pts.map(([v, i]) => `L${x(i)},${y(v as number)}`).join(' ') + ` L${x(pts[pts.length - 1][1])},${y(invert ? hi : lo)} Z`
              : null;
            return (
              <g key={s.label}>
                {area && <path d={area} fill={s.color} opacity={0.12} />}
                <path d={d} fill="none" stroke={s.color} strokeWidth={s.dashed ? 1.5 : 2} strokeDasharray={s.dashed ? '5 4' : undefined} strokeLinejoin="round" />
                {s.values.map((v, i) => v != null && isFinite(v) && (
                  <circle key={i} cx={x(i)} cy={y(v)} r={tip?.i === i ? 3.5 : pts.length > 40 ? 0 : 2} fill={s.color} />
                ))}
              </g>
            );
          })}
          <XLabels labels={labels} x={x} H={H} padB={padB} highlight={highlight} every={every} />
        </svg>
        {tip && (
          <Tooltip x={tip.x} width={W}>
            {tooltip ? tooltip(tip.i) : (
              <>
                <div className="font-semibold text-tx mb-1">{labels[tip.i]}</div>
                {series.map(s => (
                  <div key={s.label} className="flex justify-between gap-3">
                    <span className="inline-flex items-center gap-1.5"><span className="w-2 h-2 rounded-sm" style={{ background: s.color }} />{s.label}</span>
                    <span className="num text-tx">{s.values[tip.i] == null ? '–' : yFmt(s.values[tip.i]!)}</span>
                  </div>
                ))}
              </>
            )}
          </Tooltip>
        )}
      </div>
      {legend && series.length > 1 && <Legend items={series.map(s => ({ label: s.label, color: s.color, dashed: s.dashed }))} />}
    </div>
  );
}

/** Progress bar with the full-week usual (solid tick) and the usual-by-today pace (dashed tick). */
export function UsualMeter({ value, usual, byToday, tone = 'var(--b)' }: { value: number; usual: number; byToday?: number | null; tone?: string }) {
  const max = Math.max(value, usual, byToday ?? 0) * 1.12 || 1;
  const pct = (v: number) => `${Math.max(0, Math.min(100, (v / max) * 100))}%`;
  return (
    <div className="relative h-3.5 rounded-[2px] bg-s3" title={`Wert ${Math.round(value)} · üblich ${Math.round(usual)}${byToday != null ? ` · üblich bis heute ${Math.round(byToday)}` : ''}`}>
      <div className="absolute inset-y-0 left-0 rounded-[2px]" style={{ width: pct(value), background: tone }} />
      {byToday != null && byToday < usual - 0.5 && (
        <div className="absolute -top-1 -bottom-1 w-0 border-l-2 border-dashed border-tx2" style={{ left: pct(byToday) }} />
      )}
      <div className="absolute -top-1.5 -bottom-1.5 w-0.5 bg-tx" style={{ left: pct(usual) }} />
    </div>
  );
}

export function askCoach(message: string) {
  document.dispatchEvent(new CustomEvent('coach-ask', { detail: { message, autoSend: true } }));
}

export function AskButton({ message, children = 'Coach fragen' }: { message: string; children?: ReactNode }) {
  return <button type="button" className="btn2 min-h-7! text-xs!" onClick={() => askCoach(message)}>{children}</button>;
}
