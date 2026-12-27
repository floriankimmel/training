// Woche: one week of plan vs. what happened as a board — Stat row, day strip (compliance colours),
// selected-day panels, trend/Plan-Gate/weight, plan text. Payload: training/views/plan.py.
import { useEffect, useMemo, useRef, useState } from 'react';
import { navigate } from 'astro:transitions/client';
import { Board, Row, Panel, Stat } from '../kit/Panel';
import { TimeChart } from '../kit/TimeSeries';
import { COMPLIANCE, ComplianceLegend } from '../kit/compliance';
import { Chip, Dot, Empty, Md, fmt, sportStyle, verdictTone, type Tone } from '../ui';
import DayDetail, { STATE, SportLabel } from './DayDetail';
import type { PlanActivity, PlanData, PlanDay, PlanEinheit } from './types';

const GATE_TONE: Record<string, Tone> = { PASS: 'g', WARN: 'y', FAIL: 'r' };
const COMP_TONE: Record<string, Tone> = { green: 'g', yellow: 'y', orange: 'o', red: 'r', unplanned: 'c' };

const DAY_MS = 86400000;
const addDays = (iso: string, n: number) => new Date(Date.parse(iso + 'T12:00:00Z') + n * DAY_MS).toISOString().slice(0, 10);

function EinheitRow({ e }: { e: PlanEinheit }) {
  const st = STATE[e.state];
  const c = e.compliance === 'rest' ? null : COMPLIANCE[e.compliance];
  return (
    <div className={`flex flex-col gap-0.5 border-l-2 pl-1.5 min-w-0 ${e.cancelled ? 'opacity-60' : ''}`}
      style={{ borderLeftColor: c?.color ?? 'var(--ln2)' }} title={c ? `${c.label}${e.compliancePct != null ? ` · ${e.compliancePct} %` : ''}` : undefined}>
      <SportLabel kind={e.kind} />
      <div className={`text-[12px] text-tx leading-tight line-clamp-2 ${e.cancelled ? 'line-through' : ''}`}>{e.title.replace(/^Abends:\s*/, '')}</div>
      <div className="flex items-center justify-between gap-1 text-[11px] num">
        <span className={st.tone === 'n' ? 'text-tx3' : `text-${st.tone}`}>{st.icon} {e.byFeedback ? 'Feedback' : st.text}</span>
        <span className="text-tx3">{e.duration}{e.compliancePct != null && c && e.compliance !== 'planned' ? <span style={{ color: c.color }}> · {e.compliancePct}%</span> : ''}</span>
      </div>
    </div>
  );
}

function ExtraRow({ a }: { a: PlanActivity }) {
  const s = sportStyle(a.kind === 'other' ? a.sport : a.kind);
  return (
    <div className="flex flex-col gap-0.5 border-l-2 border-dashed pl-1.5 min-w-0" style={{ borderLeftColor: COMPLIANCE.unplanned.color }}>
      <span className="text-[11px] font-semibold" style={{ color: s.color }}>{s.label} <span style={{ color: COMPLIANCE.unplanned.color }}>+ ungeplant</span></span>
      <span className="num text-[11px] text-tx3">{a.km ? `${fmt.km(a.km)} km · ` : ''}{fmt.dur(a.min)}</span>
    </div>
  );
}

function DayColumn({ d, selected, onSelect }: { d: PlanDay; selected: boolean; onSelect: () => void }) {
  const planned = d.einheiten.filter(e => e.kind !== 'rest');
  const extras = d.activities.filter(a => a.extra && a.kind !== 'other');
  const km = d.activities.filter(a => a.kind === 'run').reduce((s, a) => s + (a.km ?? 0), 0);
  const c = COMPLIANCE[d.compliance];
  const tone = verdictTone(d.readiness?.verdict);
  return (
    <div role="button" tabIndex={0} onClick={onSelect} onKeyDown={e => { if (e.key === ' ') { e.preventDefault(); onSelect(); } }}
      data-today={d.isToday ? 'true' : undefined} aria-pressed={selected}
      title={`${c.label}${d.compliancePct != null ? ` · ${d.compliancePct} %` : ''}`}
      className={`hv flex flex-col gap-1.5 rounded-[3px] border-l-[3px] bg-s2 p-1.5 min-w-0 cursor-pointer ${selected ? 'ring-1 ring-tx2' : d.isToday ? 'ring-1 ring-ln2' : ''}`}
      style={{ borderLeftColor: c.color }}>
      <div className="flex items-center justify-between gap-1 text-[11px]">
        <span className={d.isToday ? 'text-tx font-semibold' : 'text-tx3'}>{d.weekday}{d.isToday ? ' · heute' : ''}</span>
        <span className="flex items-center gap-1.5">
          {d.readiness && <span title={`Readiness ${d.readiness.verdict ?? '–'}${d.readiness.reasons.length ? ' · ' + d.readiness.reasons.join(' · ') : ''}`}><Dot tone={tone} /></span>}
          <span className="num text-tx2">{Number(d.date.slice(8))}.</span>
        </span>
      </div>
      {planned.length === 0 && (
        <div className="border-l-2 border-ln2 pl-1.5 min-w-0">
          <SportLabel kind="rest" />
          {d.note && <div className="text-[11px] text-tx3 line-clamp-2">{d.note}</div>}
        </div>
      )}
      {planned.map((e, i) => <EinheitRow key={i} e={e} />)}
      {extras.map(a => <ExtraRow key={a.id} a={a} />)}
      <div className="mt-auto flex items-center justify-between gap-1 border-t border-ln pt-1 num text-[11px]">
        <span className="text-tx3">{d.plannedMin ? `${d.plannedMin}′` : ''}{km > 0 ? ` · ${fmt.km(km)} km` : ''}</span>
        <span className="flex gap-1.5">
          {d.feedback.filter(f => f.rating).map((f, i) => <span key={i} className="text-g font-semibold">{f.rating}</span>)}
          <span style={{ color: c.color }}>{d.doneMin ? fmt.dur(d.doneMin) : c.short}</span>
        </span>
      </div>
    </div>
  );
}

function initialIndex(days: PlanDay[]): number {
  if (typeof window !== 'undefined') {
    const p = new URLSearchParams(window.location.search).get('day');
    if (p != null) {
      const byDate = days.findIndex(d => d.date === p);
      if (byDate >= 0) return byDate;
      const n = parseInt(p, 10);
      if (n >= 0 && n < days.length) return n;
    }
  }
  const t = days.findIndex(d => d.isToday);
  return t >= 0 ? t : 0;
}

export default function PlanScreen({ data, vars = '' }: { data: PlanData; vars?: string }) {
  const { days, totals, plangate } = data;
  // vars = "range=…&sport=…" (global variables carried on every link)
  const planHref = (r: { year: number; week: number }, day?: string) =>
    `/plan?year=${r.year}&week=${r.week}${day ? `&day=${day}` : ''}${vars ? `&${vars}` : ''}`;
  const q = vars ? `?${vars}` : '';
  const [sel, setSel] = useState(() => days.findIndex(d => d.isToday) >= 0 ? days.findIndex(d => d.isToday) : 0);
  const detailRef = useRef<HTMLDivElement>(null);

  // ?day= (week wrap from j/k) wins over today; read after mount (no window during SSR).
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { setSel(initialIndex(days)); }, [days]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const t = e.target as HTMLElement;
      if (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable) return;
      if (e.metaKey || e.ctrlKey || e.altKey || document.querySelector('[data-modal-open]')) return;
      if (!days.length) return;
      const k = e.key;
      if (k === 'j' || k === 'l') {
        e.preventDefault();
        if (sel < days.length - 1) setSel(sel + 1);
        else if (data.next) void navigate(planHref(data.next, '0'));
      } else if (k === 'k' || k === 'h') {
        e.preventDefault();
        if (sel > 0) setSel(sel - 1);
        else if (data.prev) void navigate(planHref(data.prev, '6'));
      } else if (k === 'Enter' || k === 'o') {
        e.preventDefault();
        detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      } else if (k === 't') {
        e.preventDefault();
        const i = days.findIndex(d => d.isToday);
        if (i >= 0) setSel(i);
        else void navigate(data.currentWeek ? planHref(data.currentWeek, data.today) : `/plan${q}`);
      }
    }
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
    // planHref/q derive from vars only
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sel, days, data.next, data.prev, data.currentWeek, data.today, vars]);

  // weight: contiguous day axis so the chart crosshair lines up with other screens
  const weightAxis = useMemo(() => {
    const s = data.weight?.series ?? [];
    if (!s.length) return null;
    const by = new Map(s.map(x => [x.day.slice(0, 10), x.kg]));
    const out: string[] = [];
    for (let d = s[0].day.slice(0, 10); d <= s[s.length - 1].day.slice(0, 10); d = addDays(d, 1)) out.push(d);
    return { days: out, kg: out.map(d => by.get(d) ?? null) };
  }, [data.weight]);

  if (!data.week || !days.length) {
    return (
      <Board>
        <Panel w={12} title="Woche"><Empty>Kein Wochenplan gefunden (trainings/week-WW-YYYY.md).</Empty></Panel>
      </Board>
    );
  }

  const day = days[Math.min(sel, days.length - 1)];
  const range = `${fmt.day(data.monday, false)} – ${fmt.day(data.sunday, false)}`;
  const headline = data.title.includes(' — ') ? data.title.split(' — ').slice(1).join(' — ') : '';
  const prevTrend = data.trend.slice(0, -1).filter(t => t.min > 0);
  const usualMin = prevTrend.length ? prevTrend.reduce((s, t) => s + t.min, 0) / prevTrend.length : null;
  const usualHm = prevTrend.length ? prevTrend.reduce((s, t) => s + t.hm, 0) / prevTrend.length : null;
  const a = totals?.actual, p = totals?.planned;
  const runTone: Tone = totals ? COMP_TONE[totals.runCompliance] ?? 'n' : 'n';
  const weeksN = data.range?.weeks ?? data.trend.length;

  const nav = (
    <span className="flex items-center gap-1">
      {data.prev
        ? <a data-nav="prev" href={planHref(data.prev)} className="btn2 min-h-6! px-2! text-xs!" aria-label="Vorige Woche">‹ KW {data.prev.week}</a>
        : <span className="btn2 min-h-6! px-2! text-xs! opacity-30">‹</span>}
      {!data.isCurrentWeek && data.currentWeek && <a href={planHref(data.currentWeek)} className="btn2 min-h-6! px-2! text-xs!">heute</a>}
      {data.next
        ? <a data-nav="next" href={planHref(data.next)} className="btn2 min-h-6! px-2! text-xs!" aria-label="Nächste Woche">KW {data.next.week} ›</a>
        : <span className="btn2 min-h-6! px-2! text-xs! opacity-30">›</span>}
    </span>
  );

  return (
    <div className="flex flex-col gap-3">
      <Row id="plan-week" title={`KW ${data.week} · ${range}`}
        hint={[data.isCurrentWeek ? 'diese Woche' : null, data.legacy ? 'Legacy-Plan' : null, headline || null].filter(Boolean).join(' · ')}>
        {a && p ? <>
          <Stat w={2} title="Lauf" value={fmt.int(a.runMin)} unit={`/ ${fmt.int(p.runMin)}′`} tone={runTone}
            delta={totals?.runCompliancePct != null ? `${totals.runCompliancePct} %` : undefined} deltaTone={runTone}
            sub={usualMin != null ? `Ø ${fmt.int(usualMin)}′ letzte Wochen · ${a.runN} Läufe` : `${a.runN} Läufe`}
            info="Lauf-Minuten aufgezeichnet / geplant · Farbe = Compliance (training/compliance.py, 80–120 % grün)" />
          <Stat w={2} title="Distanz" value={fmt.km(a.runKm)} unit="km" sub={a.runAvgHr ? `ø HF ${a.runAvgHr} · ${a.runN} Läufe` : `${a.runN} Läufe`} />
          <Stat w={2} title="Höhe" value={fmt.int(a.runHm)} unit="hm" sub={usualHm != null ? `Ø ${fmt.int(usualHm)} hm letzte Wochen` : '–'} />
          <Stat w={2} title="Kraft" value={a.strength} unit={`/ ${p.strength}`}
            sub={a.bikeMin ? `Rad ${fmt.dur(a.bikeMin)}${p.bikeMin ? ` / ${fmt.dur(p.bikeMin)}` : ''} · Kraft ${fmt.dur(a.strengthMin)}` : `${fmt.dur(a.strengthMin)} gesamt`} />
          <Stat w={2} title="Einheiten" value={totals!.done} unit={`/ ${p.sessions}`} tone={totals!.missed ? 'y' : 'n'}
            sub={`${totals!.done} erledigt · ${totals!.missed} verpasst · ${p.sessions} geplant`} info="Lauf/Rad/Kraft-Einheiten mit passender Aktivität oder Feedback" />
          <Stat w={2} title="Plan-Gate" value={plangate?.verdict ?? '–'} tone={plangate ? GATE_TONE[plangate.verdict] : 'n'} bg={!!plangate}
            sub={plangate ? (plangate.acwr != null ? `ACWR proj. ${fmt.num(plangate.acwr, 2)}` : 'Umfang/ACWR') : 'kein Gate (keine DB/kein Plan)'}
            info="Lauf-Min ≤ +10 % vs. letzte normale Woche, projizierte ACWR ≤ 1,3, Readiness, Build-Plan (training/plangate.py)" />
        </> : null}

        <Panel w={12} title="Plan vs. Ist" tools={<><ComplianceLegend />{nav}</>}
          info="Tagesrand = Compliance: aufgezeichnete vs. geplante Minuten Lauf/Rad/Kraft. ● = Readiness. Klick/j·k·h·l wählt den Tag, t = heute, ←/→ Woche.">
          {data.philosophy && <p className="text-[13px] text-tx2 leading-snug">{data.philosophy}</p>}
          {!data.hasPlan && <Empty>Kein Plan für diese Woche — nur aufgezeichnete Aktivitäten.</Empty>}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-1">
            {days.map((d, i) => <DayColumn key={d.date} d={d} selected={i === sel} onSelect={() => setSel(i)} />)}
          </div>
          <div className="flex flex-wrap gap-x-4 gap-y-1 num text-[11px] text-tx3">
            <span>j/k · h/l Tag</span><span>Enter/o Details</span><span>t heute</span><span>←/→ Woche</span>
            {totals && <span className="ml-auto">{totals.done} erledigt · {totals.missed} verpasst · {p?.sessions ?? 0} geplant</span>}
          </div>
        </Panel>
      </Row>

      <div ref={detailRef} className="scroll-mt-16">
        <Row id="plan-day" title={`${fmt.day(day.date)}${day.isToday ? ' · heute' : ''}`}
          hint={day.einheiten.find(e => e.kind !== 'rest' && !e.cancelled)?.title ?? (day.note || 'Ruhetag')}>
          <DayDetail day={day} zones={data.zones} vars={q} />
        </Row>
      </div>

      <Row id="plan-trend" title="Trend & Gate" hint={`${weeksN} Wochen (Zeitraum ${data.range?.key ?? '90d'}, min. 8)`}>
        <Panel w={5} title="Lauf-Umfang" info={`Lauf-Minuten (Balken) und km (Linie) pro Woche, ${weeksN} Wochen · Klick = Woche öffnen`}>
          {data.trend.length ? (
            <TimeChart days={data.trend.map(t => t.start)} height={190} markDay={data.monday ?? undefined} zeroRight
              onDay={d => { const t = data.trend.find(x => x.start === d); if (t) void navigate(planHref(t)); }}
              series={[
                { key: 'min', label: 'Lauf-Min', color: 'var(--run)', values: data.trend.map(t => t.min || null), kind: 'bar', opacity: 0.8, fmt: v => fmt.dur(v) },
                { key: 'km', label: 'km', color: 'var(--tx2)', values: data.trend.map(t => t.km || null), axis: 'right', width: 1.5, fmt: v => `${fmt.km(v)} km` },
              ]} />
          ) : <Empty>Keine Daten.</Empty>}
          <div className="flex gap-6 text-xs text-tx3">
            <span>km <span className="text-tx num">{data.trend.map(t => fmt.km(t.km)).slice(-3).join(' · ')}</span></span>
            <span>hm <span className="text-tx num">{data.trend.map(t => fmt.int(t.hm)).slice(-3).join(' · ')}</span></span>
          </div>
        </Panel>

        <Panel w={3} title="Plan-Gate" info="Umfang ≤ +10 % · ACWR ≤ 1,3 · Readiness · Build-Plan (training/plangate.py)"
          tools={plangate ? <Chip tone={GATE_TONE[plangate.verdict]}>{plangate.verdict}</Chip> : undefined}>
          {plangate ? (
            <table className="w-full text-[13px]">
              <tbody>
                {plangate.checks.map((c, i) => (
                  <tr key={i} className="border-t border-ln first:border-0 align-top">
                    <td className="py-1 pr-2 w-1"><span className={`text-[11px] font-semibold text-${GATE_TONE[c.level]}`}>{c.level}</span></td>
                    <td className="py-1 text-tx2">{c.text}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <Empty>Kein Plan-Gate (keine DB oder kein Plan).</Empty>}
          {plangate && (
            <div className="grid grid-cols-2 gap-2 text-[11px] text-tx3">
              <span>geplant Lauf <b className="num text-tx">{fmt.int(plangate.plannedRun)}′</b></span>
              <span>Basis <b className="num text-tx">{fmt.int(plangate.baselineRun)}′</b></span>
              {plangate.plannedBike > 0 && <span>geplant Rad <b className="num text-tx">{fmt.int(plangate.plannedBike)}′</b></span>}
              {plangate.projectedTrimp != null && <span>TRIMP proj. <b className="num text-tx">{fmt.int(plangate.projectedTrimp)}</b></span>}
            </div>
          )}
          {data.verifyNote && <p className="text-[11px] text-tx3">{data.verifyNote}</p>}
        </Panel>

        <Panel w={4} title="Körpergewicht" href={`/body${q}`}
          info={`7-Tage-Ø vs. Vorwoche · Warnung ab ±${data.weight?.limit_kg ?? 1.5} kg/Woche (training/weight.py) · ${weeksN} Wochen`}
          tools={data.weight?.warning ? <Chip tone="y">{data.weight.warning === 'loss' ? 'Abnahme' : 'Zunahme'} ≥ {data.weight.limit_kg} kg/Wo</Chip> : undefined}>
          {data.weight ? <>
            <div className="flex items-baseline gap-3">
              <span className="num text-2xl">{fmt.num(data.weight.avg_7d)}<span className="text-xs text-tx3 ml-1">kg Ø7d</span></span>
              <span className={`text-[13px] num ${data.weight.warning ? 'text-y' : 'text-tx2'}`}>{fmt.signed(data.weight.delta_7d)} kg/Wo</span>
              <span className="text-xs text-tx3">vs 28d {fmt.signed(data.weight.delta_28d)}</span>
            </div>
            {weightAxis && (
              <TimeChart days={weightAxis.days} height={130} markDay={day.date} yFmt={v => v.toFixed(1)} legend={false}
                refs={data.weight.avg_7d != null ? [{ value: data.weight.avg_7d, label: 'Ø7d', color: 'var(--tx3)' }] : []}
                series={[{ key: 'kg', label: 'Wiegung', color: 'var(--b)', values: weightAxis.kg, kind: 'dots', opacity: 0.8, fmt: v => `${v.toFixed(1)} kg` }]} />
            )}
            <span className="text-[11px] text-tx3">Letzte Messung {fmt.num(data.weight.latest_kg)} kg · {fmt.day(data.weight.latest_day)} · {data.weight.n_7d}× in 7 Tagen</span>
          </> : <Empty>Keine Wiegungen.</Empty>}
        </Panel>
      </Row>

      {(data.intro || data.summaryTable || data.sections.length > 0 || data.problems.length > 0) && (
        <Row id="plan-text" title="Plan-Text" hint={`trainings/week-${String(data.week).padStart(2, '0')}-${data.year}.md`}>
          {data.intro && (
            <Panel w={6} title="Status & Vorwoche" bodyClass="max-h-[420px] overflow-y-auto">
              <Md text={data.intro} className="text-[13px]!" />
            </Panel>
          )}
          {data.summaryTable && (
            <Panel w={6} title="Wochen-Übersicht" bodyClass="max-h-[420px] overflow-auto">
              <Md text={data.summaryTable} className="text-[13px]!" />
            </Panel>
          )}
          {data.sections.filter(s => s.title !== 'Weekly Summary').map(s => (
            <Panel key={s.title} w={6} title={s.title} bodyClass="max-h-[420px] overflow-auto">
              <Md text={s.md} className="text-[13px]!" />
            </Panel>
          ))}
          {data.problems.length > 0 && (
            <Panel w={6} title={`Plan-Probleme · ${data.problems.length}`} info="training/plan.py Parser-Hinweise (lint)">
              <ul className="text-[13px] text-y list-disc pl-5">{data.problems.map(x => <li key={x}>{x}</li>)}</ul>
            </Panel>
          )}
        </Row>
      )}
    </div>
  );
}
