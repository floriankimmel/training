// Annual Training Plan (TrainingPeaks-style): weekly bars planned vs. actual (minutes or TRIMP), phase band,
// race flags, events, injuries, TODAY line — one column per ISO week. Payload: training/views/season.py timeline.
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { niceTicks } from '../kit/TimeSeries';
import { Legend, fmt } from '../ui';

export interface WeekBar {
  year: number; week: number; start: string; end: string; current: boolean; future: boolean;
  hasPlan: boolean; title: string; counts: Record<string, number>;
  plannedRunMin: number; plannedBikeMin: number; plannedMin: number;
  actualRunMin: number; actualBikeMin: number; actualStrengthMin: number; actualMin: number;
  trimp: number | null; plannedTrimp: number | null;
}
export interface PmcRow { day: string; trimp: number; ctl: number; atl: number; form: number; }
export interface Timeline {
  start: string; end: string;
  range: { key: string; days: number; widened: boolean; backDays: number; aheadWeeks: number };
  bars: WeekBar[];
  trimpRates: Record<string, number>;
  pmc: PmcRow[];
  blocks: { week: number; start: string; end: string; phase: string; longRun: string; vert: string; focus: string }[];
  weeks: { start: string; end: string; week: number; title: string; runMin: number; counts: Record<string, number> }[];
  races: { date: string; name: string; outcome: string }[];
  events: { start: string; end: string; type: string; location: string; notes: string }[];
  injuries: { title: string; start: string; end: string; active: boolean }[];
}
export type AtpMetric = 'min' | 'trimp';

const DAY = 86400000;
const t = (iso: string) => Date.parse(iso.slice(0, 10) + 'T12:00:00');
const LABEL_W = 76;

export function phaseColor(p: string): string {
  const s = p.toLowerCase();
  if (s.includes('deload') || s.includes('taper')) return 'var(--y)';
  if (s.includes('peak')) return 'var(--o)';
  if (s.includes('race')) return 'var(--r)';
  if (s.includes('reboot') || s.includes('base')) return 'var(--c)';
  return 'var(--v)';
}
export const raceColor = (outcome: string) => (outcome === 'finished' ? 'var(--g)' : outcome === 'geplant' ? 'var(--b)' : outcome === 'offen' || outcome === 'vorbei' ? 'var(--tx3)' : 'var(--r)');

function Lane({ label, h = 26, children }: { label: string; h?: number; children: ReactNode }) {
  return (
    <div className="flex items-stretch border-t border-ln">
      <div className="text-[11px] text-tx3 flex items-center shrink-0" style={{ width: LABEL_W }}>{label}</div>
      <div className="relative flex-1" style={{ height: h }}>{children}</div>
    </div>
  );
}

/** Interval on a lane in px. kind 'flag' = point marker with its label as occupancy. */
interface LaneItem { key: string; left: number; right: number; label: string; title: string; color: string; kind: 'bar' | 'flag'; strong?: boolean; }
const ROW_H = 20;
const CHAR_W = 6.5;
const labelW = (s: string) => s.length * CHAR_W + 12;

/** Greedy interval packing: each item goes into the first sub-row whose last item ends before it starts. */
export function packRows<T extends { left: number; right: number }>(items: T[], gap = 2, maxRows = Infinity): { item: T; row: number }[] {
  const ends: number[] = [];
  return [...items].sort((a, b) => a.left - b.left).map(item => {
    let row = ends.findIndex(e => e + gap <= item.left);
    if (row < 0) { row = ends.length < maxRows ? ends.length : ends.indexOf(Math.min(...ends)); }
    ends[row] = Math.max(ends[row] ?? -Infinity, item.right);
    return { item, row };
  });
}

function PackedLane({ label, items, width, empty }: { label: string; items: LaneItem[]; width: number; empty?: string }) {
  // flags occupy their label (if there is room in ≤ 3 sub-rows), bars occupy their extent
  const occ = items.map(it => (it.kind === 'flag' ? { ...it, occRight: it.left + 10 + labelW(it.label) } : { ...it, occRight: it.right }));
  const flags = items.some(i => i.kind === 'flag');
  // adjacent bars (week n ends where week n+1 starts) may share a row; flags keep 3px between labels
  const packed = packRows(occ.map(o => ({ ...o, right: o.occRight })), flags ? 3 : -1, flags ? 3 : Infinity);
  const rows = Math.max(1, ...packed.map(p => p.row + 1));
  // label placement per sub-row: inside if it fits, else to the right if free up to the next item, else none
  const byRow = new Map<number, typeof packed>();
  packed.forEach(p => byRow.set(p.row, [...(byRow.get(p.row) ?? []), p]));
  const place = (p: (typeof packed)[number]): 'in' | 'out' | 'none' => {
    const it = p.item, lw = labelW(it.label);
    const next = (byRow.get(p.row) ?? []).filter(o => o.item.left > it.left).sort((a, b) => a.item.left - b.item.left)[0];
    const limit = next ? next.item.left : width;
    if (it.kind === 'flag') return limit - (it.left + 10) >= lw - 6 ? 'out' : 'none';
    if (it.right - it.left >= lw) return 'in';
    return limit - it.right >= lw ? 'out' : 'none';
  };
  return (
    <Lane label={label} h={rows * ROW_H + 4}>
      {!items.length && empty && <span className="absolute inset-y-0 left-1 flex items-center text-[11px] text-tx3">{empty}</span>}
      {packed.map(p => {
        const it = p.item, pos = place(p), top = 2 + p.row * ROW_H;
        if (it.kind === 'flag') {
          return (
            <div key={it.key} className="absolute flex items-center gap-1 whitespace-nowrap" style={{ left: it.left, top, height: ROW_H - 2 }} title={it.title}>
              <span className="w-0 h-0 border-y-[5px] border-y-transparent border-l-[8px] shrink-0" style={{ borderLeftColor: it.color }} />
              {pos === 'out' && <span className="text-[11px] text-tx">{it.label}</span>}
            </div>
          );
        }
        return (
          <div key={it.key} title={it.title}>
            <div className="absolute rounded-[3px] border overflow-hidden flex items-center px-1.5"
              style={{ left: it.left, width: Math.max(3, it.right - it.left - 1), top, height: ROW_H - 4, borderColor: it.color,
                background: `color-mix(in srgb, ${it.color} 35%, transparent)`, borderWidth: it.strong ? 1.5 : 1 }}>
              {pos === 'in' && <span className="text-[11px] text-tx whitespace-nowrap">{it.label}</span>}
            </div>
            {pos === 'out' && <span className="absolute text-[11px] text-tx2 whitespace-nowrap flex items-center" style={{ left: it.right + 4, top, height: ROW_H - 4 }}>{it.label}</span>}
          </div>
        );
      })}
    </Lane>
  );
}

function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [w, setW] = useState(900);
  useEffect(() => {
    if (!ref.current) return;
    const ro = new ResizeObserver(es => { const cw = es[0].contentRect.width; if (cw > 0) setW(cw); });
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

/** Consecutive weeks with the same phase → one segment. */
function mergeBlocks(blocks: Timeline['blocks']): { start: string; end: string; phase: string; title: string }[] {
  const out: { start: string; end: string; phase: string; title: string }[] = [];
  for (const b of blocks) {
    const line = `W${b.week} · LR ${b.longRun} · ${b.vert} hm — ${b.focus}`;
    const last = out[out.length - 1];
    if (last && last.phase === b.phase) { last.end = b.end; last.title += `\n${line}`; }
    else out.push({ start: b.start, end: b.end, phase: b.phase, title: `${b.phase}\n${line}` });
  }
  return out;
}

export function AnnualPlan({ t: tl, today, metric, vars }: { t: Timeline; today: string; metric: AtpMetric; vars: string }) {
  const [hover, setHover] = useState<number | null>(null);
  const [laneRef, laneW] = useWidth<HTMLDivElement>();
  const t0 = t(tl.start), t1 = t(tl.end) + DAY, span = t1 - t0;
  const x = (iso: string) => Math.max(0, Math.min(100, ((t(iso) - t0) / span) * 100));
  const w = (a: string, b: string) => Math.max(0.5, Math.min(100 - x(a), x(b) + (DAY / span) * 100 - x(a)));
  const px = (iso: string) => (x(iso) / 100) * laneW;
  const pw = (a: string, b: string) => (w(a, b) / 100) * laneW;
  const months: string[] = [];
  for (let d = new Date(tl.start.slice(0, 8) + '01T12:00:00'); d.getTime() < t1; d.setMonth(d.getMonth() + 1)) {
    const iso = d.toISOString().slice(0, 10);
    if (t(iso) >= t0) months.push(iso);
  }
  const bars = tl.bars;
  const plannedOf = (b: WeekBar) => (metric === 'min' ? b.plannedMin : b.plannedTrimp ?? 0);
  const actualOf = (b: WeekBar) => (metric === 'min' ? b.actualMin : b.trimp ?? 0);
  const top = Math.max(60, ...bars.map(b => Math.max(plannedOf(b), actualOf(b))));
  const ticks = niceTicks(0, top, 4).filter(v => v <= top * 1.05);
  const max = Math.max(top, ticks[ticks.length - 1] ?? top);
  const H = 190;
  const pct = (v: number) => `${Math.max(0, (v / max) * 100)}%`;
  const todayX = x(today);
  const hb = hover != null ? bars[hover] : null;
  const unit = metric === 'min' ? '′' : '';

  return (
    <div className="flex flex-col gap-2 min-w-0">
      <div className="overflow-x-auto -mx-1 px-1">
        <div className="relative min-w-[760px]">
          {/* month header */}
          <div className="flex">
            <div style={{ width: LABEL_W }} className="shrink-0" />
            <div className="relative flex-1 h-5">
              {months.filter(m => Math.abs(x(m) - todayX) > 4).map(m => (
                <span key={m} className="absolute top-0 num text-[10px] text-tx3 pl-1 border-l border-ln h-full" style={{ left: `${x(m)}%` }}>
                  {new Date(m + 'T12:00:00').toLocaleDateString('de-AT', { month: 'short' }).replace('.', '')}
                  {m.slice(5, 7) === '01' ? ` ’${m.slice(2, 4)}` : ''}
                </span>
              ))}
              <span className="absolute top-0 -translate-x-1/2 rounded-[2px] bg-b text-on text-[10px] font-semibold px-1 z-10" style={{ left: `${todayX}%` }}>HEUTE</span>
            </div>
          </div>

          {/* weekly bars */}
          <div className="flex">
            <div style={{ width: LABEL_W, height: H }} className="relative shrink-0">
              {ticks.map(v => (
                <span key={v} className="absolute right-2 num text-[10px] text-tx3 -translate-y-1/2" style={{ bottom: pct(v) }}>{fmt.int(v)}{unit}</span>
              ))}
            </div>
            <div ref={laneRef} className="relative flex-1" style={{ height: H }} onMouseLeave={() => setHover(null)}>
              {ticks.map(v => <div key={v} className="absolute inset-x-0 h-px bg-ln" style={{ bottom: pct(v) }} />)}
              {bars.map((b, i) => {
                const left = x(b.start), width = w(b.start, b.end);
                const pl = plannedOf(b);
                const run = metric === 'min' ? b.actualRunMin : 0, bike = metric === 'min' ? b.actualBikeMin : 0;
                const str = metric === 'min' ? b.actualStrengthMin : 0;
                return (
                  <a key={b.start} href={`/plan?year=${b.year}&week=${b.week}${vars ? `&${vars}` : ''}`}
                    className={`absolute inset-y-0 ${hover === i ? 'bg-s3/60' : ''}`} style={{ left: `${left}%`, width: `${width}%` }}
                    onMouseEnter={() => setHover(i)} aria-label={`KW ${b.week}`}>
                    {pl > 0 && (
                      <div className="absolute bottom-0 left-[12%] right-[12%] border border-dashed border-tx3 rounded-t-[2px]"
                        style={{ height: pct(pl), background: 'color-mix(in srgb, var(--tx3) 10%, transparent)' }} />
                    )}
                    {metric === 'min' ? (
                      <div className="absolute bottom-0 left-[24%] right-[24%] flex flex-col-reverse rounded-t-[2px] overflow-hidden" style={{ height: pct(run + bike + str) }}>
                        {run > 0 && <div style={{ flexGrow: run, background: 'var(--run)' }} />}
                        {bike > 0 && <div style={{ flexGrow: bike, background: 'var(--bike)' }} />}
                        {str > 0 && <div style={{ flexGrow: str, background: 'var(--strength)' }} />}
                      </div>
                    ) : (
                      b.trimp ? <div className="absolute bottom-0 left-[24%] right-[24%] rounded-t-[2px]" style={{ height: pct(b.trimp), background: 'var(--ctl)' }} /> : null
                    )}
                  </a>
                );
              })}
              <div className="pointer-events-none absolute inset-y-0 w-px bg-b" style={{ left: `${todayX}%` }} />
              {hb && (
                <div className="pointer-events-none absolute top-1 z-20 rounded-[4px] border border-ln2 bg-s2 px-2.5 py-1.5 text-xs shadow-card min-w-[200px] max-w-[280px]"
                  style={x(hb.start) > 55 ? { right: `${100 - x(hb.start) + 0.5}%` } : { left: `${x(hb.start) + w(hb.start, hb.end) + 0.5}%` }}>
                  <div className="num text-tx2">KW {hb.week} · {fmt.short(hb.start)}–{fmt.short(hb.end)}{hb.current ? ' · diese Woche' : ''}</div>
                  {hb.title && <div className="text-tx text-[12px] leading-snug line-clamp-2 mb-1">{hb.title}</div>}
                  {!hb.hasPlan && <div className="text-tx3">kein Wochenplan</div>}
                  <table className="w-full num">
                    <thead><tr className="text-tx3"><td /><td className="text-right">Plan</td><td className="text-right">Ist</td></tr></thead>
                    <tbody>
                      <tr><td className="text-tx2">Lauf</td><td className="text-right">{fmt.dur(hb.plannedRunMin)}</td><td className="text-right">{hb.future ? '–' : fmt.dur(hb.actualRunMin)}</td></tr>
                      <tr><td className="text-tx2">Rad</td><td className="text-right">{fmt.dur(hb.plannedBikeMin)}</td><td className="text-right">{hb.future ? '–' : fmt.dur(hb.actualBikeMin)}</td></tr>
                      <tr><td className="text-tx2">Kraft</td><td className="text-right">{hb.counts.strength ? `${hb.counts.strength}×` : '–'}</td><td className="text-right">{hb.future ? '–' : fmt.dur(hb.actualStrengthMin)}</td></tr>
                      <tr className="border-t border-ln"><td className="text-tx2">Summe</td><td className="text-right">{fmt.dur(hb.plannedMin)}</td><td className="text-right">{hb.future ? '–' : fmt.dur(hb.actualMin)}</td></tr>
                      <tr><td className="text-tx2">TRIMP</td><td className="text-right">{fmt.int(hb.plannedTrimp)}</td><td className="text-right">{fmt.int(hb.trimp)}</td></tr>
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>

          <PackedLane label="Phase" width={laneW} empty="kein Build-Plan im Fenster — Base-Modus"
            items={mergeBlocks(tl.blocks).map(bk => ({ key: bk.start, left: px(bk.start), right: px(bk.start) + pw(bk.start, bk.end), label: bk.phase, title: bk.title, color: phaseColor(bk.phase), kind: 'bar' as const }))} />

          <Lane label="Plan" h={14}>
            {bars.filter(b => b.hasPlan).map(b => (
              <div key={b.start} className="absolute top-1 bottom-1 rounded-[1px]" title={`KW ${b.week}: ${b.title}`}
                style={{ left: `calc(${x(b.start)}% + 1px)`, width: `calc(${w(b.start, b.end)}% - 2px)`, background: 'var(--ln2)' }} />
            ))}
          </Lane>

          <PackedLane label="Rennen" width={laneW}
            items={tl.races.map(r => ({ key: r.date + r.name, left: px(r.date) - 1, right: px(r.date) + 9, label: r.name.replace(/\s*20\d\d.*$/, ''), title: `${r.name} · ${r.outcome} · ${r.date}`, color: raceColor(r.outcome), kind: 'flag' as const }))} />

          <PackedLane label="Events" width={laneW} empty="keine Termine in calendar.md"
            items={tl.events.map(e => ({ key: e.start + e.type, left: px(e.start), right: px(e.start) + pw(e.start, e.end), label: `${e.type} ${e.location}`.trim(), title: `${e.type} ${e.location} — ${e.notes}`, color: 'var(--o)', kind: 'bar' as const }))} />

          <PackedLane label="Verletzung" width={laneW}
            items={tl.injuries.map(i => ({ key: i.start + i.title, left: px(i.start), right: px(i.start) + pw(i.start, i.end), label: i.title.replace(/^\d{4}\s*—\s*/, '').replace(/\s*\(.*$/, ''), title: `${i.title}: ${i.start} → ${i.active ? 'offen' : i.end}`, color: 'var(--r)', kind: 'bar' as const, strong: i.active }))} />

          {/* TODAY line through the lanes */}
          <div className="pointer-events-none absolute bottom-0 flex inset-x-0" style={{ top: 20 + H }}>
            <div style={{ width: LABEL_W }} className="shrink-0" />
            <div className="relative flex-1"><div className="absolute inset-y-0 w-px bg-b" style={{ left: `${todayX}%` }} /></div>
          </div>
        </div>
      </div>
      <Legend items={metric === 'min' ? [
        { label: 'geplant (Summe Lauf/Rad/Kraft)', color: 'var(--tx3)', dashed: true },
        { label: 'Lauf', color: 'var(--run)' }, { label: 'Rad', color: 'var(--bike)' }, { label: 'Kraft', color: 'var(--strength)' },
        { label: 'Phase', color: 'var(--v)' }, { label: 'Event', color: 'var(--o)' }, { label: 'Verletzung', color: 'var(--r)' },
      ] : [
        { label: 'TRIMP geplant (Projektion)', color: 'var(--tx3)', dashed: true }, { label: 'TRIMP Ist', color: 'var(--ctl)' },
        { label: 'Phase', color: 'var(--v)' }, { label: 'Event', color: 'var(--o)' }, { label: 'Verletzung', color: 'var(--r)' },
      ]} />
    </div>
  );
}
