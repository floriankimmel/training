// Einheiten — workout history board (payload: training/views/workouts.py).
// Rows: Überblick (Stat + Sportarten) · Aktivität (TRIMP heatmap, weekly volume by sport) · Einheiten (sortable table).
import { useEffect, useMemo, useRef, useState } from 'react';
import { Row, Panel, Stat } from '../kit/Panel';
import { TimeChart } from '../kit/TimeSeries';
import { Empty, fmt, type Tone } from '../ui';
import { SportGlyph, SparkBars, sportColor, ratingChip, type Sport } from './shared';

export interface WorkoutStats { sessions: number; runKm: number; runHm: number; minutes: number; trimp: number; }
export interface WorkoutRow {
  id: number; start: string; sport: Sport; sportLabel: string; title: string; planned: boolean;
  minutes: number | null; km: number | null; key: number | null; second: number | null;
  avgHr: number | null; hm: number | null; trimp: number | null;
  rating: string | null; ratingTone: Tone; trend: (number | null)[];
}
export interface HeatDay { date: string; trimp: number; minutes: number; items: { id: number; sport: Sport; min: number | null }[]; }
export interface WeekVol { monday: string; week: number; minutes: Record<Sport, number>; runKm: number; trimp: number; }
export interface WorkoutsData {
  sport: 'all' | Sport; range: string; days: number; today: string; from: string | null; to: string;
  stats: WorkoutStats; prevStats: WorkoutStats | null; usual: WorkoutStats | null;
  counts: Record<'all' | Sport, number>;
  heatmap: HeatDay[]; weekly: WeekVol[]; rows: WorkoutRow[]; total: number; capped: boolean;
  restHr: number; hrMax: number; dbOk: boolean;
}

const SPORTS: { key: Sport; label: string }[] = [
  { key: 'run', label: 'Lauf' }, { key: 'bike', label: 'Rad' }, { key: 'strength', label: 'Kraft' }, { key: 'other', label: 'Sonstiges' },
];
const sportLabel = (s: Sport) => SPORTS.find(x => x.key === s)!.label;

function keyCell(r: WorkoutRow): [string, string] {
  if (r.sport === 'run' || r.sport === 'bike') return [fmt.km(r.key, r.sport === 'run' ? 1 : 0) + ' km', 'Distanz'];
  return [fmt.dur(r.key), 'Dauer'];
}
function secondCell(r: WorkoutRow): [string, string] {
  if (r.sport === 'run') return [fmt.pace(r.second), '/km'];
  if (r.sport === 'bike') return [fmt.num(r.second), 'km/h'];
  return [fmt.int(r.second), 'Ø HF'];
}

/** "+12 %" vs usual; undefined when no usual. */
function vsUsual(cur: number, usual: number | undefined | null): string | undefined {
  if (usual == null || usual === 0) return undefined;
  const p = Math.round(((cur - usual) / usual) * 100);
  return `${p >= 0 ? '+' : '−'}${Math.abs(p)} %`;
}
function subLine(usual: number | undefined | null, prev: number | undefined | null, f: (v: number) => string) {
  const parts = [];
  if (usual != null) parts.push(`üblich ${f(usual)}`);
  if (prev != null) parts.push(`Vorperiode ${f(prev)}`);
  return parts.length ? parts.join(' · ') : undefined;
}

// ---------------------------------------------------------------- heatmap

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

const WD = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'];
const MONTHS = ['Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez'];
const LEVEL_MIX = [0, 28, 48, 70, 95];

function Heatmap({ days, today, search }: { days: HeatDay[]; today: string; search: string }) {
  const [ref, W] = useWidth();
  const [hover, setHover] = useState<HeatDay | null>(null);
  // levels = quartiles of TRIMP over active days (presentation only)
  const cuts = useMemo(() => {
    const v = days.map(d => d.trimp).filter(t => t > 0).sort((a, b) => a - b);
    if (!v.length) return [1, 2, 3];
    return [0.25, 0.5, 0.75].map(q => v[Math.min(v.length - 1, Math.floor(v.length * q))]);
  }, [days]);
  if (!days.length) return <Empty>Keine Tage im Zeitraum.</Empty>;
  const level = (d: HeatDay) => (d.trimp <= 0 ? (d.items.length ? 1 : 0) : d.trimp <= cuts[0] ? 1 : d.trimp <= cuts[1] ? 2 : d.trimp <= cuts[2] ? 3 : 4);
  // pad to Monday so columns are ISO weeks
  const first = new Date(days[0].date + 'T12:00:00');
  const lead = (first.getDay() + 6) % 7;
  const cells: (HeatDay | null)[] = [...Array(lead).fill(null), ...days];
  const weeks = Math.ceil(cells.length / 7);
  const labelW = 22, gap = 3;
  const size = Math.max(8, Math.min(36, Math.floor((W - labelW) / weeks) - gap));
  const big = size >= 20;
  const cols: (HeatDay | null)[][] = Array.from({ length: weeks }, (_, w) => cells.slice(w * 7, w * 7 + 7));
  const shown = hover ?? [...days].reverse().find(d => d.items.length) ?? null;

  return (
    <div className="flex flex-col gap-2">
      <div ref={ref} className="w-full overflow-hidden">
        <div className="flex" style={{ gap }}>
          <div className="flex flex-col shrink-0" style={{ gap, width: labelW, paddingTop: 14 }}>
            {WD.map((d, i) => <div key={d} className="text-[10px] text-tx3 leading-none flex items-center" style={{ height: size }}>{i % 2 === 0 || big ? d : ''}</div>)}
          </div>
          {cols.map((col, wi) => {
            const firstDay = col.find(Boolean);
            const dt = firstDay ? new Date(firstDay.date + 'T12:00:00') : null;
            const prev = wi > 0 ? cols[wi - 1].find(Boolean) : null;
            const showMonth = dt && (prev ? new Date(prev.date + 'T12:00:00').getMonth() !== dt.getMonth() : dt.getDate() <= 21);
            return (
              <div key={wi} className="flex flex-col shrink-0" style={{ gap, width: size }}>
                <div className="text-[10px] text-tx3 leading-none h-[11px] whitespace-nowrap overflow-visible">{showMonth ? MONTHS[dt!.getMonth()] : ''}</div>
                {Array.from({ length: 7 }, (_, di) => {
                  const d = col[di] ?? null;
                  if (!d) return <div key={di} style={{ height: size }} />;
                  const lv = level(d);
                  const bg = lv === 0 ? 'var(--s2)' : `color-mix(in srgb, var(--g) ${LEVEL_MIX[lv]}%, var(--s2))`;
                  const title = `${fmt.day(d.date)} · TRIMP ${d.trimp} · ${fmt.dur(d.minutes)}${d.items.length ? '\n' + d.items.map(i => `${sportLabel(i.sport)} ${fmt.dur(i.min)}`).join('\n') : ''}`;
                  const inner = big && d.items.length ? (
                    <span className="flex gap-[2px]">{d.items.slice(0, 3).map(i => <span key={i.id} className="w-1.5 h-1.5 rounded-full" style={{ background: sportColor(i.sport) }} />)}</span>
                  ) : null;
                  const cls = `rounded-[2px] grid place-items-center ${d.date === today ? 'outline outline-1 outline-tx2' : ''} ${hover?.date === d.date ? 'ring-1 ring-tx' : ''}`;
                  const common = { style: { height: size, background: bg }, title, onMouseEnter: () => setHover(d) };
                  return d.items.length ? (
                    <a key={di} href={`/workouts/${d.items[0].id}${search}`} className={cls} {...common}>{inner}</a>
                  ) : <div key={di} className={cls} {...common} />;
                })}
              </div>
            );
          })}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs min-h-6" onMouseLeave={() => setHover(null)}>
        <span className="inline-flex items-center gap-1 text-tx3">weniger
          {LEVEL_MIX.map((m, i) => <span key={i} className="w-2.5 h-2.5 rounded-[2px]" style={{ background: i ? `color-mix(in srgb, var(--g) ${m}%, var(--s2))` : 'var(--s2)' }} />)}
          mehr TRIMP</span>
        {shown && (
          <span className="flex flex-wrap items-center gap-2 text-tx2">
            <span className="num text-tx">{fmt.day(shown.date)}</span>
            <span className="num">TRIMP {shown.trimp} · {fmt.dur(shown.minutes)}</span>
            {shown.items.map(i => (
              <a key={i.id} href={`/workouts/${i.id}${search}`} className="inline-flex items-center gap-1 hover:text-tx">
                <SportGlyph sport={i.sport} size={16} />{sportLabel(i.sport)} {fmt.dur(i.min)}
              </a>
            ))}
            {!shown.items.length && <span className="text-tx3">Ruhetag</span>}
          </span>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- table sort

type SortKey = 'start' | 'title' | 'minutes' | 'key' | 'second' | 'avgHr' | 'hm' | 'trimp';
const COLS: { key: SortKey | null; label: string; title?: string }[] = [
  { key: 'start', label: 'Datum' }, { key: 'title', label: 'Einheit' }, { key: 'minutes', label: 'Zeit' },
  { key: 'key', label: 'Kennzahl', title: 'Lauf/Rad: Distanz · sonst Dauer' },
  { key: 'second', label: 'Zweite', title: 'Lauf: Pace · Rad: km/h · sonst Ø HF' },
  { key: 'avgHr', label: 'Ø HF' }, { key: 'hm', label: 'hm' }, { key: 'trimp', label: 'TRIMP' }, { key: null, label: 'Trend' },
];

const TABLE_PAGE = 100;

/** `search` = current query string (global vars), carried into detail links. */
export default function Workouts({ data, search = '' }: { data: WorkoutsData; search?: string }) {
  const { stats, prevStats: p, usual: u } = data;
  const [sel, setSel] = useState(-1);
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: 'start', dir: -1 });
  // long ranges (2y ≈ 400 rows) render in pages: keeps the server render + hydration small
  const [limit, setLimit] = useState(TABLE_PAGE);

  const rows = useMemo(() => {
    const k = sort.key;
    return [...data.rows].sort((a, b) => {
      const va = a[k], vb = b[k];
      if (va == null && vb == null) return 0;
      if (va == null) return 1;      // nulls last either way
      if (vb == null) return -1;
      return (typeof va === 'string' ? va.localeCompare(vb as string) : (va as number) - (vb as number)) * sort.dir;
    });
  }, [data.rows, sort]);
  const clickSort = (k: SortKey) => setSort(s => (s.key === k ? { key: k, dir: (s.dir * -1) as 1 | -1 } : { key: k, dir: k === 'title' ? 1 : -1 }));

  // j/k select a row, Enter opens it (screen keys win over the global panel jump)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
      if (document.querySelector('[data-modal-open]')) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === 'j' || e.key === 'k') {
        e.preventDefault();
        const n = Math.max(0, Math.min(rows.length - 1, sel + (e.key === 'j' ? 1 : -1)));
        if (n >= limit) setLimit(l => l + TABLE_PAGE);
        setSel(n);
      } else if (e.key === 'Enter' && sel >= 0 && rows[sel]) {
        e.preventDefault();
        window.location.href = `/workouts/${rows[sel].id}${search}`;
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [sel, rows, search, limit]);
  useEffect(() => {
    if (sel >= 0) document.getElementById(`wr-${sel}`)?.scrollIntoView({ block: 'nearest' });
  }, [sel]);

  const wk = data.weekly;
  const wkSessions = wk.map(w => {
    const end = new Date(w.monday + 'T12:00:00'); end.setDate(end.getDate() + 7);
    const e = end.toISOString().slice(0, 10);
    return data.heatmap.filter(d => d.date >= w.monday && d.date < e).reduce((a, d) => a + d.items.length, 0);
  });
  const wkMin = wk.map(w => SPORTS.reduce((a, s) => a + (w.minutes[s.key] ?? 0), 0));
  const visibleSports = SPORTS.filter(s => wk.some(w => w.minutes[s.key] > 0));
  const sportHref = (s: string) => {
    const q = new URLSearchParams(search); if (s === 'all') q.delete('sport'); else q.set('sport', s);
    const qs = q.toString(); return `/workouts${qs ? `?${qs}` : ''}`;
  };
  const period = `${data.from ? fmt.day(data.from, false) : '–'} – ${fmt.day(data.to, false)}`;
  const usualInfo = '% oben rechts = Abweichung vs. üblich · üblich = Ø der 4 vorherigen gleich langen Zeiträume (mit Einheiten) · Vorperiode = direkt davor';

  return (
    <div className="flex flex-col gap-3">
      {!data.dbOk && <Empty>Datenbank nicht erreichbar — keine Einheiten.</Empty>}

      <Row id="wo-overview" title="Überblick" hint={`${period} · ${data.days} Tage${data.sport !== 'all' ? ` · ${sportLabel(data.sport)}` : ''}`}>
        <Stat w={2} title="Einheiten" value={fmt.int(stats.sessions)} delta={vsUsual(stats.sessions, u?.sessions)} spark={wkSessions}
          sub={subLine(u?.sessions, p?.sessions, v => fmt.num(v, v % 1 ? 1 : 0))} info={usualInfo} />
        <Stat w={2} title="Zeit" value={fmt.dur(stats.minutes)} unit="h" delta={vsUsual(stats.minutes, u?.minutes)} spark={wkMin}
          sub={subLine(u?.minutes, p?.minutes, v => fmt.dur(v))} info={`Bewegte Zeit · ${usualInfo}`} />
        <Stat w={2} title="Lauf-km" tone="b" value={fmt.km(stats.runKm, 0)} delta={vsUsual(stats.runKm, u?.runKm)} spark={wk.map(w => w.runKm)}
          sub={subLine(u?.runKm, p?.runKm, v => fmt.km(v, 0))} info={usualInfo} />
        <Stat w={2} title="Höhenmeter" value={fmt.int(stats.runHm)} unit="hm" delta={vsUsual(stats.runHm, u?.runHm)}
          sub={subLine(u?.runHm, p?.runHm, v => fmt.int(v))} info={`Lauf-Höhenmeter (total_ascent) · ${usualInfo}`} />
        <Stat w={2} title="TRIMP" tone="o" value={fmt.int(stats.trimp)} delta={vsUsual(stats.trimp, u?.trimp)} spark={wk.map(w => w.trimp)}
          sub={subLine(u?.trimp, p?.trimp, v => fmt.int(v))}
          info={`Banister über HF-Reserve (Ruhe-HF ${Math.round(data.restHr)}, HFmax ${Math.round(data.hrMax)}), wie im Load-Report · ${usualInfo}`} />
        <Panel w={2} sm={3} title="Sportarten" info="Einheiten je Sportart im Zeitraum · Klick filtert (globale Sport-Variable)">
          <div className="flex flex-col text-[13px]">
            {[{ key: 'all' as const, label: 'Alle' }, ...SPORTS].map(s => (
              <a key={s.key} href={sportHref(s.key)}
                className={`flex items-center gap-2 rounded-[3px] px-1 py-0.5 hv ${data.sport === s.key ? 'bg-s3 text-tx' : 'text-tx2'}`}>
                <span className="w-1.5 h-3 rounded-sm" style={{ background: s.key === 'all' ? 'var(--tx3)' : sportColor(s.key) }} />
                <span className="flex-1">{s.label}</span>
                <span className="num">{data.counts[s.key] ?? 0}</span>
              </a>
            ))}
          </div>
        </Panel>
      </Row>

      <Row id="wo-activity" title="Aktivität">
        <Panel w={6} title="Aktivität je Tag" info="Eine Zelle pro Tag · Farbe = TRIMP (Quartile der aktiven Tage) · Punkte = Sportarten · Klick öffnet die (erste) Einheit">
          <Heatmap days={data.heatmap} today={data.today} search={search} />
        </Panel>
        <Panel w={6} title="Wochenvolumen nach Sportart" info="Bewegte Stunden pro ISO-Woche, gestapelt nach Sportart">
          <TimeChart days={wk.map(w => w.monday)} height={200} yFmt={v => fmt.dur(v * 60)} legend
            series={visibleSports.map(s => ({
              key: s.key, label: s.label, color: sportColor(s.key), kind: 'stack' as const,
              values: wk.map(w => (w.minutes[s.key] ? w.minutes[s.key] / 60 : null)), fmt: (v: number) => fmt.dur(v * 60),
            }))} />
        </Panel>
      </Row>

      <Row id="wo-table" title="Einheiten" hint="Klick auf Spaltenkopf sortiert · j/k wählen · Enter öffnen">
        <Panel w={12} title={`${data.total} Einheiten`} bodyClass="p-0!"
          info="Trend = Kennzahl der letzten 8 Einheiten derselben Sportart (hell = diese). TRIMP wie im Load-Report.">
          {rows.length === 0 ? <div className="p-3"><Empty>Keine Einheiten im Zeitraum.</Empty></div> : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] text-[13px]">
                <thead>
                  <tr className="text-left border-b border-ln text-tx3">
                    {COLS.map((c, i) => (
                      <th key={i} className="font-normal px-2.5 py-1.5 whitespace-nowrap" title={c.title}
                        aria-sort={c.key && sort.key === c.key ? (sort.dir === 1 ? 'ascending' : 'descending') : undefined}>
                        {c.key ? (
                          <button type="button" onClick={() => clickSort(c.key!)} className={`hover:text-tx ${sort.key === c.key ? 'text-tx' : ''}`}>
                            {c.label}{sort.key === c.key ? (sort.dir === 1 ? ' ▲' : ' ▼') : ''}
                          </button>
                        ) : c.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.slice(0, limit).map((r, i) => {
                    const [kv, kl] = keyCell(r);
                    const [sv, sl] = secondCell(r);
                    const href = `/workouts/${r.id}${search}`;
                    return (
                      <tr key={r.id} id={`wr-${i}`} onClick={() => { window.location.href = href; }}
                        className={`border-b border-ln last:border-0 cursor-pointer hv ${sel === i ? 'bg-s3' : ''}`}>
                        <td className="px-2.5 py-1 whitespace-nowrap">
                          <span className="num text-tx">{fmt.day(r.start)}</span> <span className="font-mono text-[11px] text-tx3">{r.start.slice(11, 16)}</span>
                        </td>
                        <td className="px-2.5 py-1">
                          <a href={href} className="flex items-center gap-2 min-w-0" onClick={e => e.stopPropagation()}>
                            <span className="w-1 h-5 rounded-sm shrink-0" style={{ background: sportColor(r.sport) }} />
                            <span className="text-tx truncate max-w-[280px]">{r.title}</span>
                            <span className="text-[11px] shrink-0" style={{ color: sportColor(r.sport) }}>{r.sportLabel}</span>
                            {r.planned && <span className="text-[11px] text-g shrink-0" title="Einheit im Wochenplan">✓ geplant</span>}
                            {ratingChip(r.rating, r.ratingTone)}
                          </a>
                        </td>
                        <td className="px-2.5 py-1 num whitespace-nowrap">{fmt.dur(r.minutes)}</td>
                        <td className="px-2.5 py-1 whitespace-nowrap"><span className="num">{kv}</span> <span className="text-[11px] text-tx3">{kl}</span></td>
                        <td className="px-2.5 py-1 whitespace-nowrap"><span className="num">{sv}</span> <span className="text-[11px] text-tx3">{sl}</span></td>
                        <td className="px-2.5 py-1 num">{fmt.int(r.avgHr)}</td>
                        <td className="px-2.5 py-1 num">{r.hm ? fmt.int(r.hm) : '–'}</td>
                        <td className="px-2.5 py-1 num text-o">{fmt.int(r.trimp)}</td>
                        <td className="px-2.5 py-1"><SparkBars values={r.trend} color={sportColor(r.sport)} height={18} /></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          {rows.length > limit && (
            <button type="button" onClick={() => setLimit(l => l + TABLE_PAGE)}
              className="w-full px-3 py-2 text-xs text-tx2 border-t border-ln hover:bg-s2 hover:text-tx">
              {limit} von {rows.length} gezeigt · {Math.min(TABLE_PAGE, rows.length - limit)} weitere anzeigen
            </button>
          )}
          {data.capped && <div className="px-3 py-2 text-xs text-tx3 border-t border-ln">Neueste {data.rows.length} von {data.total} Einheiten gezeigt.</div>}
        </Panel>
      </Row>
    </div>
  );
}
