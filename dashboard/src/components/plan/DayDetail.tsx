// Selected-day panels: Geplant (zone bar + text), Ist (recorded activities), Erholung & Ernährung, Feedback.
// Rendered inside a <Row> (kit/Panel); all values come from training/views/plan.py.
import { useState } from 'react';
import { Panel } from '../kit/Panel';
import { COMPLIANCE } from '../kit/compliance';
import { Chip, Dot, Empty, Md, fmt, sportStyle, verdictTone, type Tone } from '../ui';
import ZoneBar, { type ZoneInfo } from './ZoneBar';
import type { EinheitState, PlanActivity, PlanDay, PlanEinheit, PlanFeedback } from './types';

const ask = (message: string, autoSend = true) =>
  document.dispatchEvent(new CustomEvent('coach-ask', { detail: { message, autoSend } }));

export const STATE: Record<EinheitState, { text: string; tone: Tone; icon: string }> = {
  done: { text: 'Erledigt', tone: 'g', icon: '✓' },
  missed: { text: 'Nicht gemacht', tone: 'r', icon: '—' },
  today: { text: 'Heute', tone: 'b', icon: '●' },
  planned: { text: 'Geplant', tone: 'n', icon: '○' },
  untracked: { text: 'nicht erfasst', tone: 'n', icon: '·' },
  cancelled: { text: 'Gestrichen', tone: 'n', icon: '×' },
  rest: { text: 'Ruhe', tone: 'n', icon: '·' },
};

export function SportLabel({ kind, className = '' }: { kind: string | null; className?: string }) {
  const s = sportStyle(kind);
  return (
    <span className={`inline-flex items-center gap-1.5 text-[11px] font-semibold ${className}`} style={{ color: s.color }}>
      <span className="w-1.5 h-1.5 rounded-[1px]" style={{ background: s.color }} />{s.label}
    </span>
  );
}

/** Compliance tag of an Einheit (nothing for footwork/cancelled = 'rest'). */
export function ComplianceTag({ c, pct }: { c: PlanEinheit['compliance']; pct: number | null }) {
  if (c === 'rest') return null;
  const k = COMPLIANCE[c];
  return (
    <span className="inline-flex items-center gap-1 text-[11px] num" style={{ color: k.color }} title={k.label}>
      <span className="w-2 h-2 rounded-[2px]" style={{ background: k.color }} />{pct != null && c !== 'planned' ? `${pct} %` : k.label.split(' (')[0]}
    </span>
  );
}

function EinheitBlock({ e, zones }: { e: PlanEinheit; zones: ZoneInfo[] }) {
  const st = STATE[e.state];
  const c = COMPLIANCE[e.compliance];
  return (
    <div className="flex flex-col gap-2 border-l-[3px] pl-3 py-1 min-w-0" style={{ borderLeftColor: e.compliance === 'rest' ? 'var(--ln2)' : c.color }}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <SportLabel kind={e.kind} />
          <div className={`text-[15px] font-semibold leading-tight ${e.cancelled ? 'line-through text-tx3' : 'text-tx'}`}>{e.title}</div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {e.duration && <span className="num text-lg">{e.duration}</span>}
          <Chip tone={e.byFeedback ? 'y' : st.tone}>{st.icon} {e.byFeedback ? 'Feedback · keine .fit' : st.text}</Chip>
          <ComplianceTag c={e.compliance} pct={e.compliancePct} />
        </div>
      </div>
      {(e.kind === 'run' || e.kind === 'bike') && <ZoneBar segments={e.segments} zone={e.zone} minutes={e.minutes} zones={zones} />}
      {e.body && <Md text={e.body} className="text-[13px]!" />}
      {e.pageRefs.length > 0 && (
        <div className="flex flex-wrap gap-1.5">{e.pageRefs.map(p => <Chip key={p}>S.{p}</Chip>)}</div>
      )}
    </div>
  );
}

function ActivityRows({ acts, vars }: { acts: PlanActivity[]; vars: string }) {
  return (
    <div className="overflow-x-auto -mx-1">
      <table className="w-full text-[13px] min-w-[420px]">
        <thead>
          <tr className="text-[11px] text-tx3 text-left">
            <th className="font-normal px-1 py-1">Sport</th><th className="font-normal px-1">Start</th>
            <th className="font-normal px-1 text-right">km</th><th className="font-normal px-1 text-right">Zeit</th>
            <th className="font-normal px-1 text-right">Pace</th><th className="font-normal px-1 text-right">ø/max HF</th>
            <th className="font-normal px-1 text-right">hm</th><th className="font-normal px-1 text-right">kcal</th>
          </tr>
        </thead>
        <tbody>
          {acts.map(a => {
            const s = sportStyle(a.kind === 'other' ? a.sport : a.kind);
            return (
              <tr key={a.id} className="border-t border-ln">
                <td className="px-1 py-1.5 whitespace-nowrap">
                  <a href={`/workouts/${a.id}${vars}`} className="inline-flex items-center gap-1.5 hover:underline" style={{ color: s.color }} title="Details">
                    <span className="w-1 h-4 rounded-sm" style={{ background: s.color }} />{s.label} ↗
                  </a>
                  {a.extra && <span className="ml-1.5 text-[11px]" style={{ color: COMPLIANCE.unplanned.color }}>+ ungeplant</span>}
                </td>
                <td className="px-1 num text-tx3">{a.start}</td>
                <td className="px-1 num text-right">{a.km ? fmt.km(a.km, 2) : '–'}</td>
                <td className="px-1 num text-right">{fmt.dur(a.min)}</td>
                <td className="px-1 num text-right">{a.pace ? fmt.pace(a.pace) : '–'}</td>
                <td className="px-1 num text-right whitespace-nowrap">{a.avgHr ?? '–'}{a.maxHr ? <span className="text-tx3">/{a.maxHr}</span> : ''}</td>
                <td className="px-1 num text-right">{a.hm ? fmt.int(a.hm) : '–'}</td>
                <td className="px-1 num text-right text-tx3">{a.kcal ? fmt.int(a.kcal) : '–'}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Recovery({ day }: { day: PlanDay }) {
  const m = day.metrics, r = day.readiness;
  if (!m && !r) return <Empty>Keine Erholungs- oder Ernährungsdaten für diesen Tag.</Empty>;
  const sleep = (v: number | null | undefined) => (v == null ? '–' : `${Math.floor(v / 60)}:${String(Math.round(v % 60)).padStart(2, '0')}`);
  const rows: [string, string, string | null, boolean | null | undefined][] = [
    ['Schlaf', sleep(m?.sleepMin), r?.sleepBase != null ? `Ø30d ${sleep(r.sleepBase)}` : null, r?.sleepFlag],
    ['HRV Nacht', m?.hrv != null ? String(Math.round(m.hrv)) : '–', r?.hrvBase != null ? `Basis ${Math.round(r.hrvBase)}` : null, r?.hrvFlag],
    ['Ruhepuls', m?.rhr != null ? String(m.rhr) : '–', r?.rhrBase != null ? `Basis ${Math.round(r.rhrBase)}` : null, r?.rhrFlag],
    ['Gewicht', m?.bodyKg != null ? `${fmt.num(m.bodyKg)} kg` : '–', null, false],
    ['Energie', m?.kcal != null ? `${fmt.int(m.kcal)} kcal` : '–', m?.kcal == null ? 'nicht geloggt' : null, false],
    ['Protein', m?.proteinGkg != null ? `${fmt.num(m.proteinGkg)} g/kg` : '–', m?.proteinG != null ? `${Math.round(m.proteinG)} g` : null, false],
    ['Kohlenhydrate', m?.carbsG != null ? `${Math.round(m.carbsG)} g` : '–', null, false],
  ];
  return (
    <>
      {r && (
        <div className="flex flex-wrap items-center gap-2">
          <Chip tone={verdictTone(r.verdict)}><Dot tone={verdictTone(r.verdict)} /> Readiness {r.verdict ?? '–'}</Chip>
          {!r.frozen && <span className="text-[11px] text-tx3">vorläufig (live)</span>}
          {r.reasons.map(x => <span key={x} className="text-xs text-y">{x}</span>)}
          {r.notes.map(x => <span key={x} className="text-xs text-tx3">{x}</span>)}
        </div>
      )}
      <table className="w-full text-[13px]">
        <tbody>
          {rows.map(([l, v, usual, flag]) => (
            <tr key={l} className="border-t border-ln">
              <td className="py-1 text-tx2">{l}</td>
              <td className={`py-1 num text-right ${flag ? 'text-y' : 'text-tx'}`}>{v}</td>
              <td className="py-1 pl-2 num text-right text-[11px] text-tx3 w-24">{usual ?? ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function FeedbackBlock({ f }: { f: PlanFeedback }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex flex-col gap-1.5 border-t border-ln pt-2 first:border-0 first:pt-0">
      <div className="flex flex-wrap items-center gap-2">
        {f.rating && <span className="num text-2xl text-g leading-none">{f.rating}</span>}
        <span className="text-[13px] font-semibold text-tx">{f.title}</span>
      </div>
      {f.summary && <p className="text-[13px] text-tx2 leading-relaxed">{f.summary}</p>}
      <button type="button" className="btn2 self-start min-h-7! text-xs!" onClick={() => setOpen(o => !o)}>
        {open ? '– Ganzes Feedback ausblenden' : '+ Ganzes Feedback anzeigen'}
      </button>
      {open && <Md text={f.content} className="text-[13px]! border-t border-ln pt-2" />}
    </div>
  );
}

/** Panels for one day (children of a Row/Board). */
export default function DayDetail({ day, zones, vars }: { day: PlanDay; zones: ZoneInfo[]; vars: string }) {
  const planned = day.einheiten.filter(e => e.kind !== 'rest');
  const main = planned.find(e => !e.cancelled);
  const label = fmt.day(day.date);
  const hasRun = day.activities.length > 0;
  const c = COMPLIANCE[day.compliance];
  return (
    <>
      <Panel w={7} title={<span className="inline-flex items-center gap-2">Geplant <span className="text-tx3 font-normal">{label}{day.isToday ? ' · heute' : ''}</span></span>}
        info="trainings/week-WW-YYYY.md · Zonenbalken aus den Bullet-Zeilen (plan.py parse_segments) · linker Rand = Compliance"
        tools={
          <span className="flex gap-1.5">
            {hasRun && day.feedback.length === 0 && (
              <button type="button" className="btn min-h-7! text-xs!" onClick={() => ask(`/feedback ${day.date}`)}>Feedback für {fmt.short(day.date)}</button>
            )}
            <button type="button" className="btn2 min-h-7! text-xs!" onClick={() => ask(`Zu ${label}${main ? ` (${main.title})` : ''}: `, false)}>Frag den Coach</button>
          </span>
        }>
        {planned.length === 0 && (
          <div className="border-l-[3px] border-ln2 pl-3 py-1 text-[13px] text-tx2">
            <SportLabel kind="rest" />
            <div>{day.note || 'Ruhetag'}</div>
          </div>
        )}
        {planned.map((e, i) => <EinheitBlock key={i} e={e} zones={zones} />)}
      </Panel>

      <Panel w={5} title="Ist" info="Aufgezeichnete Aktivitäten (.fit → DuckDB). Compliance = aufgezeichnete vs. geplante Minuten Lauf/Rad/Kraft (training/compliance.py)."
        tools={<span className="inline-flex items-center gap-1 text-[11px] num" style={{ color: c.color }}>
          <span className="w-2 h-2 rounded-[2px]" style={{ background: c.color }} />{c.label.split(' (')[0]}{day.compliancePct != null && day.compliance !== 'planned' ? ` · ${day.compliancePct} %` : ''}
        </span>}>
        <div className="flex gap-6">
          <div><div className="lbl">Geplant</div><div className="num text-2xl">{day.plannedMin ? fmt.dur(day.plannedMin) : '–'}</div></div>
          <div><div className="lbl">Aufgezeichnet</div><div className="num text-2xl" style={{ color: day.doneMin ? c.color : undefined }}>{day.doneMin ? fmt.dur(day.doneMin) : '–'}</div></div>
          {day.extras > 0 && <div><div className="lbl">Ungeplant</div><div className="num text-2xl" style={{ color: COMPLIANCE.unplanned.color }}>{day.extras}</div></div>}
        </div>
        {day.activities.length === 0
          ? <Empty>{day.isPast || day.isToday ? 'Keine Aktivität aufgezeichnet (.fit).' : 'Noch nicht.'}</Empty>
          : <ActivityRows acts={day.activities} vars={vars} />}
      </Panel>

      <Panel w={7} title="Feedback · Fazit" info="feedback/feedback-WW-YYYY.md (Bewertung + Fazit)">
        {day.feedback.length > 0
          ? day.feedback.map((f, i) => <FeedbackBlock key={i} f={f} />)
          : <Empty>{hasRun ? 'Noch kein Feedback für diesen Tag.' : 'Kein Feedback.'}</Empty>}
      </Panel>

      <Panel w={5} title="Erholung & Ernährung" info="Readiness: Flags vs. eigene letzte 30 Tage. Ernährung = Tag gegessen (nutrition_daily; kein Eintrag = nicht geloggt).">
        <Recovery day={day} />
      </Panel>
    </>
  );
}
