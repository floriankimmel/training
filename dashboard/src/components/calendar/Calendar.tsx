// Kalender: TrainingPeaks-style month grid — day cells with workout cards, week summary column,
// event/injury bars, race flags, day drawer. Phone: agenda list. Payload: training/views/calendar.py.
// Keys: h/l day, j/k week, Enter drawer, t today, Esc close ([ / ] month via data-nav, global).
import { useEffect, useMemo, useRef, useState } from 'react';
import { navigate } from 'astro:transitions/client';
import { Board, Panel, Stat } from '../kit/Panel';
import { COMPLIANCE, ComplianceLegend } from '../kit/compliance';
import { fmt, toneVar, type Tone } from '../ui';
import type { CalDay, CalendarData, CalOverlay, CalRace, CalSummary, CalWeek } from './types';
import { DayCards, link } from './Cards';
import DayDrawer from './DayDrawer';

const WEEKDAYS = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'];
const READY: { key: keyof CalSummary['readiness']; tone: Tone; label: string }[] = [
  { key: 'GREEN', tone: 'g', label: 'GREEN' }, { key: 'AMBER', tone: 'y', label: 'AMBER' },
  { key: 'RED', tone: 'r', label: 'RED' }, { key: 'none', tone: 'n', label: 'keine Daten' },
];

function addDays(iso: string, n: number): string {
  const d = new Date(iso + 'T12:00:00Z');
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

function monthHref(month: string, vars: string, day?: string) {
  return link(`/calendar?month=${month}${day ? `&day=${day}` : ''}`, vars);
}

function verdictDot(v: string | null | undefined) {
  return v === 'GREEN' ? 'var(--g)' : v === 'AMBER' ? 'var(--y)' : v === 'RED' ? 'var(--r)' : null;
}

function pctTone(s: CalSummary): string {
  return s.compliancePct == null ? 'var(--tx3)' : COMPLIANCE[s.complianceKey].color;
}

function ReadinessBar({ r }: { r: CalSummary['readiness'] }) {
  const n = r.GREEN + r.AMBER + r.RED + r.none || 1;
  return (
    <div className="flex h-1.5 rounded-[2px] overflow-hidden bg-s3" title={READY.map(x => `${x.label} ${r[x.key]}`).join(' · ')}>
      {READY.map(x => r[x.key] ? <span key={x.key} style={{ width: `${(r[x.key] / n) * 100}%`, background: x.key === 'none' ? 'var(--ln2)' : toneVar(x.tone) }} /> : null)}
    </div>
  );
}

function WeekSummary({ w, vars }: { w: CalWeek; vars: string }) {
  const s = w.summary;
  const ratio = s.plannedMin ? Math.min(1, s.doneMin / s.plannedMin) : 0;
  return (
    <a href={link(`/plan?year=${w.year}&week=${w.week}`, vars)} onClick={e => e.stopPropagation()}
      className="flex flex-col gap-1 p-2 h-full text-[11px] text-tx2 bg-s2/60 hv border-s border-ln" title={`KW ${w.week} im Wochenplan öffnen`}>
      <div className="flex items-baseline justify-between">
        <span className="text-[12px] font-semibold text-tx">KW {w.week}</span>
        <span className="num text-[13px]" style={{ color: pctTone(s) }} title="Compliance (erfasst/geplant, Einheiten bis heute)">
          {s.compliancePct != null ? `${s.compliancePct} %` : '–'}
        </span>
      </div>
      <div className="flex items-baseline justify-between gap-1">
        <span className="text-tx3">Dauer</span>
        <span className="num text-tx">{fmt.dur(s.doneMin)}<span className="text-tx3 font-normal"> / {s.plannedMin ? fmt.dur(s.plannedMin) : '–'}</span></span>
      </div>
      {s.plannedMin > 0 && <div className="h-1 bg-s3 rounded-[2px]"><div className="h-full rounded-[2px] bg-b" style={{ width: `${ratio * 100}%` }} /></div>}
      <div className="grid grid-cols-2 gap-x-2 gap-y-0.5">
        <span className="text-tx3">Lauf</span><span className="num text-right text-tx">{fmt.km(s.runKm)} km</span>
        <span className="text-tx3">hm</span><span className="num text-right text-tx">{fmt.int(s.runHm)}</span>
        <span className="text-tx3">TRIMP</span><span className="num text-right text-tx">{fmt.int(s.trimp)}</span>
        <span className="text-tx3">Einheiten</span><span className="num text-right text-tx">{s.sessions}<span className="text-tx3 font-normal"> · {s.sessionsDone}/{s.sessionsPlanned}</span></span>
      </div>
      <ReadinessBar r={s.readiness} />
      {!w.hasPlan && <span className="text-tx3 italic">kein Plan</span>}
    </a>
  );
}

/** Thin event/injury bars spanning the days of one week row. */
function WeekBars({ w, overlays }: { w: CalWeek; overlays: CalOverlay[] }) {
  const sun = w.days[6].date;
  const segs = overlays.filter(o => o.start <= sun && o.end >= w.monday);
  if (!segs.length) return null;
  return (
    <div className="grid grid-cols-7 gap-px px-px pt-1">
      {segs.map((o, i) => {
        const from = w.days.findIndex(d => d.date >= o.start);
        const to = 6 - [...w.days].reverse().findIndex(d => d.date <= o.end);
        const color = o.kind === 'injury' ? 'var(--r)' : 'var(--v)';
        return (
          <div key={i} title={`${o.label}${o.notes ? ' — ' + o.notes : ''}`}
            className="h-4 rounded-[2px] px-1.5 text-[10px] leading-4 truncate text-tx"
            style={{ gridColumn: `${from + 1} / ${to + 2}`, background: `color-mix(in srgb, ${color} 28%, transparent)`, borderLeft: o.start >= w.monday ? `2px solid ${color}` : undefined }}>
            {o.kind === 'injury' ? '✚ ' : '✈ '}{o.label}
          </div>
        );
      })}
    </div>
  );
}

function DayCell({ d, race, selected, onOpen, vars }: { d: CalDay; race?: CalRace; selected: boolean; onOpen: () => void; vars: string }) {
  const dot = verdictDot(d.readiness?.verdict);
  const num = Number(d.date.slice(8));
  return (
    <div role="button" tabIndex={-1} onClick={onOpen} data-day={d.date}
      className={`relative flex flex-col gap-1 p-1 min-h-[118px] min-w-0 cursor-pointer hv ${d.inMonth ? 'bg-s1' : 'bg-bg opacity-55'} ${selected ? 'outline-2 outline-o -outline-offset-2' : ''}`}>
      <div className="flex items-center gap-1 h-5 text-[11px]">
        <span className={`num grid place-items-center min-w-5 h-5 px-1 rounded-[3px] text-[12px] ${d.isToday ? 'bg-o text-on' : d.inMonth ? 'text-tx' : 'text-tx3'}`}>
          {num === 1 ? `${num}. ${fmt.day(d.date, false).split(' ')[1] ?? ''}` : num}
        </span>
        {dot && <span className="w-1.5 h-1.5 rounded-full" style={{ background: dot }} title={`Readiness ${d.readiness?.verdict}${d.readiness?.reasons.length ? ': ' + d.readiness.reasons.join(', ') : ''}`} />}
        {race && <span className="chip px-1! py-0! text-[10px]! bg-ot text-o truncate" title={`${race.name} (${race.outcome})`}>🏁 {race.name.split(' ')[0]}</span>}
        <span className="flex-1" />
        {d.trimp != null && <span className="num text-[10px] text-tx3" title="TRIMP">{d.trimp}</span>}
      </div>
      <DayCards d={d} vars={vars} compact />
    </div>
  );
}

function initialSel(data: CalendarData, days: CalDay[]): string {
  if (typeof window !== 'undefined') {
    const p = new URLSearchParams(window.location.search).get('day');
    if (p && days.some(d => d.date === p)) return p;
  }
  return days.find(d => d.isToday)?.date ?? days.find(d => d.inMonth)?.date ?? data.start;
}

export default function Calendar({ data, vars }: { data: CalendarData; vars: string }) {
  const days = useMemo(() => data.weeks.flatMap(w => w.days), [data.weeks]);
  const races = useMemo(() => Object.fromEntries(data.races.map(r => [r.date, r])), [data.races]);
  const [sel, setSel] = useState<string>(() => days.find(d => d.isToday)?.date ?? days.find(d => d.inMonth)?.date ?? data.start);
  const [open, setOpen] = useState(false);
  const { today, current } = data;
  // ?day= (cursor wrapped into this month) wins over today, ?drawer=1 opens it; read after mount (no window during SSR).
  useEffect(() => {
    /* eslint-disable react-hooks/set-state-in-effect */
    setSel(initialSel(data, days));
    if (new URLSearchParams(window.location.search).get('drawer') === '1') setOpen(true);   // deep link to a day's drawer
    /* eslint-enable react-hooks/set-state-in-effect */
  }, [data, days]);

  useEffect(() => {
    function move(n: number) {
      const target = addDays(sel, n);
      if (days.some(d => d.date === target)) setSel(target);
      else void navigate(monthHref(target.slice(0, 7), vars, target));
    }
    function onKey(e: KeyboardEvent) {
      const t = e.target as HTMLElement;
      if (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const k = e.key;
      if (open) {
        if (k === 'Escape' || k === 'q') { e.preventDefault(); setOpen(false); }
        else if (k === 'h' || k === 'l' || k === 'j' || k === 'k') { e.preventDefault(); move(k === 'h' ? -1 : k === 'l' ? 1 : k === 'j' ? 7 : -7); }
        return;
      }
      if (document.querySelector('[data-modal-open]')) return;
      if (k === 'h' || k === 'ArrowLeft') { e.preventDefault(); move(-1); }
      else if (k === 'l' || k === 'ArrowRight') { e.preventDefault(); move(1); }
      else if (k === 'j' || k === 'ArrowDown') { e.preventDefault(); move(7); }
      else if (k === 'k' || k === 'ArrowUp') { e.preventDefault(); move(-7); }
      else if (k === 'Enter' || k === 'o') { e.preventDefault(); setOpen(true); }
      else if (k === 't') {
        e.preventDefault();
        if (days.some(d => d.date === today)) setSel(today);
        else void navigate(monthHref(current, vars, today));
      }
    }
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [sel, open, days, today, current, vars]);

  // keep the key cursor in view (not on first render: the page opens at the top)
  const moved = useRef(false);
  useEffect(() => {
    if (!moved.current) { moved.current = true; return; }
    const el = [...document.querySelectorAll<HTMLElement>(`[data-day="${sel}"]`)].find(x => x.offsetParent !== null);   // grid or agenda, whichever shows
    el?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [sel]);

  const t = data.totals;
  const selDay = days.find(d => d.date === sel) ?? null;
  const selWeek = data.weeks.find(w => w.days.some(d => d.date === sel)) ?? null;
  const openDay = (iso: string) => { setSel(iso); setOpen(true); };
  const hours = t.doneMin / 60;

  return (
    <div className="flex flex-col gap-2">
      <Board>
        <Panel w={12} bodyClass="flex-row! flex-wrap items-center gap-2! py-2!">
          <a href={monthHref(data.prev, vars)} data-nav="prev" className="btn2 min-h-8! px-2.5!" title="Vormonat ([)">‹</a>
          <span className="text-[15px] font-semibold text-tx min-w-[130px] text-center">{data.label}</span>
          <a href={monthHref(data.next, vars)} data-nav="next" className="btn2 min-h-8! px-2.5!" title="Folgemonat (])">›</a>
          <a href={monthHref(data.current, vars, data.today)} className={`btn2 min-h-8! text-xs! ${data.isCurrentMonth ? 'opacity-60' : ''}`} title="Heute (t)">Heute</a>
          {data.sport !== 'all' && <span className="chip bg-bt text-b">Filter: {data.sport}</span>}
          <span className="flex-1" />
          <span className="hidden lg:flex items-center gap-2.5 text-[11px] text-tx3">
            <span className="inline-flex items-center gap-1"><span className="w-3 h-2 rounded-[2px]" style={{ background: 'color-mix(in srgb, var(--v) 40%, transparent)' }} />Termin</span>
            <span className="inline-flex items-center gap-1"><span className="w-3 h-2 rounded-[2px]" style={{ background: 'color-mix(in srgb, var(--r) 40%, transparent)' }} />Verletzung</span>
            <span>🏁 Rennen</span>
          </span>
          <ComplianceLegend />
          <span className="hidden md:inline text-[11px] text-tx3 font-mono">h/l Tag · j/k Woche · ⏎ Details · t heute</span>
        </Panel>
        <Stat w={2} sm={3} title="Einheiten" value={t.sessions} sub={`${t.sessionsDone}/${t.sessionsPlanned} geplante erfüllt`} info="Erfasste Aktivitäten im Monat (alle Sportarten, GPS-Fragmente gefiltert)" />
        <Stat w={2} sm={3} title="Stunden" value={fmt.num(hours, 1)} unit="h" sub={`Plan ${fmt.dur(t.plannedMin)}`} info="Erfasste Dauer vs. geplante Minuten (Lauf/Rad/Kraft-Einheiten)" />
        <Stat w={2} sm={3} title="Lauf" value={fmt.km(t.runKm)} unit="km" info="Summe Laufdistanz im Monat" />
        <Stat w={2} sm={3} title="Höhenmeter" value={fmt.int(t.runHm)} unit="hm" info="Laufhöhenmeter im Monat" />
        <Stat w={2} sm={3} title="TRIMP" value={fmt.int(t.trimp)} info="Banister-TRIMP aus Sekunden-HF (training/load.py)" />
        <Stat w={2} sm={3} title="Compliance" value={t.compliancePct ?? '–'} unit={t.compliancePct != null ? '%' : undefined}
          tone={t.compliancePct == null ? 'n' : t.complianceKey === 'green' ? 'g' : t.complianceKey === 'yellow' ? 'y' : t.complianceKey === 'orange' ? 'o' : t.complianceKey === 'red' ? 'r' : 'n'}
          sub="erfasst / geplant bis heute" info="Minuten der gematchten Aktivitäten / geplante Minuten der Lauf-, Rad- und Kraft-Einheiten bis heute (training/compliance.py)" />

        {/* desktop month grid */}
        <Panel w={12} title={`${data.label} · Plan vs. Ist`} className="hidden! md:flex!" bodyClass="p-0! gap-0!"
          info="Geplante Einheiten (trainings/week-*.md) + erfasste Aktivitäten. Farbe = Compliance je Einheit; + = ungeplant. Rechts: Wochensumme → Wochenplan.">
          <div className="grid grid-cols-[repeat(7,minmax(0,1fr))_150px] xl:grid-cols-[repeat(7,minmax(0,1fr))_170px] border-t border-ln text-[11px] text-tx3">
            {WEEKDAYS.map(w => <div key={w} className="px-2 py-1">{w}</div>)}
            <div className="px-2 py-1 border-s border-ln">Woche</div>
          </div>
          {data.weeks.map(w => (
            <div key={w.monday} className="border-t border-ln">
              <WeekBars w={w} overlays={data.overlays} />
              <div className="grid grid-cols-[repeat(7,minmax(0,1fr))_150px] xl:grid-cols-[repeat(7,minmax(0,1fr))_170px] gap-px bg-ln">
                {w.days.map(d => <DayCell key={d.date} d={d} race={races[d.date]} selected={d.date === sel} onOpen={() => openDay(d.date)} vars={vars} />)}
                <WeekSummary w={w} vars={vars} />
              </div>
            </div>
          ))}
        </Panel>

        {/* phone agenda */}
        <Panel w={12} title={`${data.label} · Agenda`} className="md:hidden!" bodyClass="p-0! gap-0!">
          {data.weeks.map(w => {
            const inMonth = w.days.filter(d => d.inMonth);
            if (!inMonth.length) return null;
            const s = w.summary;
            return (
              <div key={w.monday} className="border-t border-ln">
                <a href={link(`/plan?year=${w.year}&week=${w.week}`, vars)} className="flex items-center gap-2 px-2.5 py-1.5 bg-s2 text-[11px] text-tx2">
                  <span className="font-semibold text-tx">KW {w.week}</span>
                  <span className="num">{fmt.dur(s.doneMin)} / {s.plannedMin ? fmt.dur(s.plannedMin) : '–'}</span>
                  <span className="num">{fmt.km(s.runKm)} km</span>
                  <span className="num">{fmt.int(s.runHm)} hm</span>
                  <span className="flex-1" />
                  <span className="num" style={{ color: pctTone(s) }}>{s.compliancePct != null ? `${s.compliancePct} %` : '–'}</span>
                </a>
                {inMonth.map(d => {
                  const race = races[d.date];
                  // overlay label on its first day, and again at each week/month start it still spans
                  const ovs = data.overlays.filter(o => o.start <= d.date && o.end >= d.date
                    && (o.start === d.date || d.weekday === 'Mo' || d.date.endsWith('-01')));
                  const dot = verdictDot(d.readiness?.verdict);
                  return (
                    <div key={d.date} data-day={d.date} onClick={() => openDay(d.date)}
                      className={`grid grid-cols-[46px_1fr] gap-2 px-2.5 py-2 border-t border-ln cursor-pointer ${d.date === sel ? 'bg-s2' : ''}`}>
                      <div className="flex flex-col items-center">
                        <span className="text-[10px] text-tx3">{d.weekday}</span>
                        <span className={`num text-[15px] grid place-items-center w-7 h-7 rounded-[3px] ${d.isToday ? 'bg-o text-on' : 'text-tx'}`}>{Number(d.date.slice(8))}</span>
                        {dot && <span className="w-1.5 h-1.5 rounded-full mt-0.5" style={{ background: dot }} />}
                      </div>
                      <div className="flex flex-col gap-1 min-w-0">
                        {race && <span className="chip bg-ot text-o text-[11px]!">🏁 {race.name}</span>}
                        {ovs.map((o, i) => <span key={i} className={`text-[10px] truncate ${o.kind === 'injury' ? 'text-r' : 'text-v'}`}>{o.kind === 'injury' ? '✚' : '✈'} {o.label}</span>)}
                        <DayCards d={d} vars={vars} />
                        {!d.einheiten.length && !d.activities.length && <span className="text-[12px] text-tx3">Ruhetag</span>}
                      </div>
                    </div>
                  );
                })}
              </div>
            );
          })}
        </Panel>
      </Board>

      <DayDrawer day={open ? selDay : null} onClose={() => setOpen(false)} vars={vars} week={selWeek}
        race={selDay ? races[selDay.date] : undefined}
        overlays={selDay ? data.overlays.filter(o => o.start <= selDay.date && o.end >= selDay.date) : []} />
    </div>
  );
}
