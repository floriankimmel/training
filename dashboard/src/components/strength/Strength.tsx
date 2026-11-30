// Kraft board: Stat row, program position, this week, week template (columns per Tag), planned vs. done
// per week (global ?range=), recent sessions. Payload: training/views/strength.py. Pure rendering.
import { Row, Panel, Stat } from '../kit/Panel';
import { TimeChart } from '../kit/TimeSeries';
import { Chip, Empty, Md, fmt, type Tone } from '../ui';

interface Item { name: string; page: string | null; }
interface GridDay { tag: string; label: string; method: string | null; slots: { slot: string; items: Item[] }[]; }
interface Block { lo: number; hi: number; title: string; page: string | null; }
interface Planned {
  date: string; kind: 'strength' | 'footwork'; title: string; minutes: number | null; tag: string | null; pageRefs: string[];
  done: boolean | null; doneMin: number | null; past: boolean; md: string;
}
interface WeekRow {
  year: number; week: number; start: string; current: boolean; done: number; doneMin: number; planned: number; plannedMin: number;
  footworkPlanned: number; mobility: number; mobilityMin: number;
}
interface Session { day: string; time: string; min: number; avgHr: number | null; maxHr: number | null; kcal: number | null; sport: string; subSport: string | null; }
export interface StrengthData {
  today: string;
  pointer: { program: string; programName: string; week: number; calendarWeek: number; file: string } | null;
  pointerCheck: string[];
  lastUpdated: string | null; lastUpdatedNote: string;
  currentText: string; advanceRule: string;
  blocks: Block[];
  current: (Block & { heading: string; md: string; grid: { days: GridDay[]; methods: Record<string, string> } }) | null;
  next: (Block & { heading: string; week: number }) | null;
  weekly: WeekRow[];
  sessions: Session[];
  thisWeek: Planned[];
  lastByTag: { tag: string; title: string; date: string; daysAgo: number; min: number; avgHr: number | null }[];
  totals: { weeks: number; done: number; planned: number; min: number; avgPerWeek: number; yearN: number | null; yearMin: number | null; lastSession: string | null; daysSinceLast: number | null };
  range: { key: string; days: number; weeks: number };
  dbOk: boolean;
}

const ask = (message: string) => document.dispatchEvent(new CustomEvent('coach-ask', { detail: { message, autoSend: true } }));

function ProgramPanel({ d }: { d: StrengthData }) {
  const p = d.pointer;
  const maxW = Math.max(10, ...d.blocks.map(b => b.hi));
  return (
    <Panel w={7} title={`Programm · Woche ${p?.week ?? '–'} von ${maxW}`}
      info={`strength-plan.md Marker strength-pointer${p ? ` · ${p.programName} · Pointer KW ${p.calendarWeek} · ${p.file}` : ' fehlt (kein digitalisiertes Programm)'}`}
      tools={d.pointerCheck.length ? <Chip tone="r">Pointer prüfen</Chip> : p ? <Chip tone="g">Pointer ✓</Chip> : null}>
      <div className="flex gap-0.5">
        {Array.from({ length: maxW }, (_, i) => i + 1).map(n => (
          <div key={n} className="h-2 flex-1 rounded-[1px]" title={`Woche ${n}`}
            style={{ background: p && n < p.week ? 'var(--tx3)' : p && n === p.week ? 'var(--strength)' : 'var(--s3)' }} />
        ))}
      </div>
      <table className="w-full text-[13px]">
        <tbody>
          {d.blocks.map(b => {
            const cur = p && b.lo <= p.week && p.week <= b.hi;
            const past = p && b.hi < p.week;
            return (
              <tr key={b.lo} className={`border-t border-ln ${past ? 'opacity-60' : ''}`}>
                <td className="py-1 pr-2 w-1"><span className="block w-1 h-4 rounded-sm" style={{ background: cur ? 'var(--strength)' : 'transparent' }} /></td>
                <td className={`py-1 pr-3 num whitespace-nowrap ${cur ? 'text-tx font-semibold' : 'text-tx2'}`}>Wo {b.lo}{b.hi !== b.lo ? `/${b.hi}` : ''}</td>
                <td className={`py-1 pr-3 ${cur ? 'text-tx' : 'text-tx2'}`}>{b.title}</td>
                <td className="py-1 num text-[11px] text-tx3 text-right">{b.page ? `S.${b.page}` : ''}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className="grid sm:grid-cols-2 gap-3 text-[13px]">
        <div>
          <div className="lbl">Nächste Woche</div>
          {d.next ? <div><b className="text-tx">Woche {d.next.week}</b> · {d.next.title}{d.next.page && <span className="text-tx3"> · S.{d.next.page}</span>}</div>
            : <div className="text-tx3">Programmende — nächstes Programm wählen</div>}
        </div>
        <div>
          <div className="lbl">Regel</div>
          <Md text={d.advanceRule || 'eine Programmwoche pro Kalenderwoche'} className="text-xs! [&_p]:m-0" />
        </div>
      </div>
      {d.pointerCheck.map((m, i) => <div key={i} className="num text-[11px] text-r">{m}</div>)}
      {d.currentText && <div className="border-t border-ln pt-2"><Md text={d.currentText} className="text-xs! [&_p]:m-0" /></div>}
    </Panel>
  );
}

function ThisWeekPanel({ items, today }: { items: Planned[]; today: string }) {
  const kraft = items.filter(i => i.kind === 'strength');
  const done = kraft.filter(i => i.done).length;
  return (
    <Panel w={5} title="Diese Woche" info="Kraft/Fußarbeit aus trainings/week-*.md vs. Kraft-Einheiten in der DB (≥ 5 min)"
      tools={<Chip tone={done >= kraft.length && kraft.length ? 'g' : 'n'}>{done}/{kraft.length} Kraft</Chip>}>
      {!items.length && <Empty>Keine Kraft-Einheiten geplant.</Empty>}
      <div className="flex flex-col">
        {items.map((p, i) => {
          const isToday = p.date === today;
          const tone: Tone = p.kind === 'footwork' ? 'v' : p.done ? 'g' : p.past ? 'r' : isToday ? 'o' : 'n';
          const state = p.kind === 'footwork' ? 'Fußarbeit' : p.done ? `✓ ${p.doneMin}′` : p.past ? '✗ fehlt' : isToday ? 'heute' : 'geplant';
          return (
            <details key={i} className="border-t border-ln first:border-0 py-1.5 pl-2 border-l-[3px]" style={{ borderLeftColor: p.kind === 'footwork' ? 'var(--foot)' : 'var(--strength)' }}>
              <summary className="cursor-pointer grid grid-cols-[64px_1fr_auto] gap-2 items-center text-[13px]">
                <span className="num text-[11px] text-tx3">{fmt.day(p.date)}</span>
                <span className="text-tx truncate">{p.title.replace(/^Abends:\s*/, '')}{p.minutes ? <span className="text-tx3"> · {p.minutes}′</span> : null}</span>
                <Chip tone={tone}>{state}</Chip>
              </summary>
              <Md text={p.md} className="mt-1 text-xs!" />
            </details>
          );
        })}
      </div>
    </Panel>
  );
}

function TemplatePanel({ d }: { d: StrengthData }) {
  const c = d.current;
  const tools = c ? <button type="button" className="btn2 min-h-6! text-xs!" onClick={() => ask(`Erklär mir die Kraft-Woche: ${d.pointer?.programName} Woche ${d.pointer?.week} (${c.title}). Worauf soll ich achten?`)}>Frag den Coach</button> : undefined;
  if (!c) return <Panel w={12} title="Wochen-Template"><Empty>Kein Programmabschnitt für den Pointer gefunden.</Empty></Panel>;
  const planByTag = new Map(d.thisWeek.filter(p => p.kind === 'strength' && p.tag).map(p => [p.tag!, p]));
  return (
    <Panel w={12} title={<span>Wochen-Template <span className="text-tx3 font-normal">{c.heading}</span></span>} tools={tools}
      info="Übungsraster des aktuellen Programmabschnitts · Spalte = Tag · zuletzt = letzte erledigte Einheit dieses Tags (Zahl zum Schlagen)">
      {c.grid.days.length ? (
        <div className="grid gap-2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(min(220px, 100%), 1fr))' }}>
          {c.grid.days.map(day => {
            const p = planByTag.get(day.tag);
            const last = d.lastByTag.find(l => l.tag === day.tag);
            const open = p && !p.done && !p.past;
            return (
              <div key={day.tag} className={`rounded-[3px] bg-s2 p-2 flex flex-col gap-1.5 border-t-[3px] ${open ? 'ring-1 ring-[var(--strength)]' : ''}`} style={{ borderTopColor: 'var(--strength)' }}>
                <div className="flex items-baseline justify-between gap-2 text-[11px]">
                  <span className="font-semibold" style={{ color: 'var(--strength)' }}>Tag {day.tag}</span>
                  <span className="num text-tx3">{p ? fmt.day(p.date) : 'nicht geplant'}</span>
                </div>
                <div className="text-[15px] font-semibold text-tx leading-tight">{day.label}</div>
                {day.method && <div className="text-[11px] text-tx3">{day.method}</div>}
                <table className="w-full text-[13px]">
                  <tbody>
                    {day.slots.map(s => (
                      <tr key={s.slot} className="border-t border-ln align-top">
                        <td className="py-1 pr-2 num text-tx3 w-3">{s.slot}</td>
                        <td className="py-1">
                          {s.items.map((it, i) => (
                            <div key={i} className="text-tx2 leading-snug">{it.name}{it.page && <span className="num text-[10px] text-tx3"> S.{it.page}</span>}</div>
                          ))}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className="mt-auto pt-1.5 border-t border-ln flex flex-wrap gap-1.5 items-center text-[11px]">
                  {p?.done && <Chip tone="g">✓ {p.doneMin}′</Chip>}
                  {p && !p.done && p.past && <Chip tone="r">✗ fehlt</Chip>}
                  {last ? <span className="text-tx3">zuletzt vor {last.daysAgo} T · {last.min}′{last.avgHr ? ` · Ø${last.avgHr}` : ''}</span> : <span className="text-tx3">noch nie erfasst</span>}
                </div>
              </div>
            );
          })}
        </div>
      ) : <Md text={c.md} />}
    </Panel>
  );
}

function WeeklyPanel({ rows, weeks }: { rows: WeekRow[]; weeks: number }) {
  const mob = rows.reduce((s, r) => s + r.mobility, 0);
  const cur = rows.find(r => r.current);
  return (
    <Panel w={7} title={`${weeks} Wochen · geplant vs. erledigt`}
      info="Kraft-Einheiten pro Woche: geplant (trainings/week-*.md) vs. erledigt (DB) · Linie = erledigte Minuten (rechte Achse) · Zeitraum = globaler Bereich">
      <TimeChart days={rows.map(r => r.start)} height={200} markDay={cur?.start} zeroLeft zeroRight
        series={[
          { key: 'planned', label: 'geplant', color: 'var(--tx3)', values: rows.map(r => r.planned || null), kind: 'bar', opacity: 0.35, fmt: v => `${v}×` },
          { key: 'done', label: 'erledigt', color: 'var(--strength)', values: rows.map(r => r.done || null), kind: 'bar', fmt: v => `${v}×` },
          { key: 'min', label: 'Minuten', color: 'var(--tx2)', values: rows.map(r => r.doneMin || null), axis: 'right', width: 1.5, fmt: v => fmt.dur(v) },
          { key: 'pmin', label: 'geplante Min', color: 'var(--tx3)', values: rows.map(r => r.plannedMin || null), axis: 'right', dashed: true, width: 1, fmt: v => fmt.dur(v) },
          { key: 'foot', label: 'Fußarbeit geplant', color: 'var(--foot)', values: rows.map(r => r.footworkPlanned || null), kind: 'dots', opacity: 0, hideInLegend: true, fmt: v => `${v}×` },
          { key: 'mob', label: 'Mobility', color: 'var(--v)', values: rows.map(r => r.mobility || null), kind: 'dots', opacity: 0, hideInLegend: true, fmt: v => `${v}×` },
        ]} />
      {mob > 0 && <div className="text-xs text-tx3">Mobility (Yoga/Pilates): {mob} Einheiten · {fmt.dur(rows.reduce((s, r) => s + r.mobilityMin, 0))} in {weeks} Wochen</div>}
    </Panel>
  );
}

function SessionsPanel({ s, dbOk, vars }: { s: Session[]; dbOk: boolean; vars: string }) {
  const avg = s.length ? s.reduce((a, x) => a + x.min, 0) / s.length : null;
  return (
    <Panel w={5} title="Letzte Einheiten" info={`DB · Kraft ≥ 5 min · letzte 20 · Ø ${fmt.num(avg, 0)}′`} href={`/workouts${vars}`}>
      {!dbOk && <Empty>DB nicht verfügbar.</Empty>}
      {dbOk && !s.length && <Empty>Keine Kraft-Einheiten erfasst.</Empty>}
      {s.length > 0 && (
        <div className="overflow-auto max-h-[260px] -mx-1">
          <table className="w-full text-[13px]">
            <thead><tr className="text-[11px] text-tx3 text-left"><th className="font-normal px-1 py-1">Tag</th><th className="font-normal px-1 text-right">Dauer</th><th className="font-normal px-1 text-right">ø / max HF</th><th className="font-normal px-1 text-right">kcal</th></tr></thead>
            <tbody>
              {s.map((x, i) => (
                <tr key={i} className="border-t border-ln">
                  <td className="py-1 px-1 num text-tx2 whitespace-nowrap">{fmt.day(x.day)} <span className="text-tx3">{x.time}</span></td>
                  <td className="py-1 px-1 num text-right">{fmt.dur(x.min)}</td>
                  <td className="py-1 px-1 num text-right text-tx2 whitespace-nowrap">{x.avgHr ?? '–'} / {x.maxHr ?? '–'}</td>
                  <td className="py-1 px-1 num text-right text-tx3">{x.kcal ?? ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

export default function Strength({ d, vars = '' }: { d: StrengthData; vars?: string }) {
  const p = d.pointer, t = d.totals;
  const q = vars ? `?${vars}` : '';
  const rate = t.planned ? Math.round((t.done / t.planned) * 100) : null;
  return (
    <div className="flex flex-col gap-3">
      <Row id="strength-kpi" title={p ? `${p.programName} · Woche ${p.week}` : 'Kein Kraft-Pointer'}
        hint={[d.current ? `${d.current.title}${d.current.page ? ` · S.${d.current.page}` : ''}` : null, d.lastUpdated ? `Stand ${fmt.day(d.lastUpdated)}` : null, d.lastUpdatedNote || null].filter(Boolean).join(' · ')}>
        <Stat title={`${t.weeks} Wochen`} value={`${t.done}/${t.planned}`} tone={rate != null && rate >= 90 ? 'g' : rate != null && rate < 60 ? 'y' : 'n'}
          spark={d.weekly.map(w => w.done)} sub={rate != null ? `${rate} % vom Plan · ${fmt.dur(t.min)}` : '–'} info="erledigte / geplante Kraft-Einheiten im Zeitraum (globaler Bereich, ganze Wochen)" />
        <Stat title="Ø pro Woche" value={fmt.num(t.avgPerWeek)} unit="×" sub="Ziel 4 Tage" tone={t.avgPerWeek >= 3.5 ? 'g' : 'n'} />
        <Stat title="Letzte Einheit" value={t.daysSinceLast ?? '–'} unit="T" sub={t.lastSession ? fmt.day(t.lastSession) : 'nie'} tone={t.daysSinceLast != null && t.daysSinceLast > 4 ? 'y' : 'n'} href={`/workouts${q}`} />
        <Stat title={`Jahr ${d.today.slice(0, 4)}`} value={t.yearN ?? '–'} unit="×" sub={t.yearMin ? `${fmt.dur(t.yearMin)} h` : ''} />
      </Row>
      <Row id="strength-program" title="Programm" hint="Position · diese Woche · Template">
        <ProgramPanel d={d} />
        <ThisWeekPanel items={d.thisWeek} today={d.today} />
        <TemplatePanel d={d} />
      </Row>
      <Row id="strength-history" title="Verlauf" hint={`${t.weeks} Wochen (Zeitraum ${d.range?.key ?? '90d'})`}>
        <WeeklyPanel rows={d.weekly} weeks={t.weeks} />
        <SessionsPanel s={d.sessions} dbOk={d.dbOk} vars={q} />
      </Row>
    </div>
  );
}
