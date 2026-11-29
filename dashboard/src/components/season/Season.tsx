// Saison: Annual Training Plan board (weekly plan vs. Ist, phases, races, injuries, TODAY) + PMC,
// focus/next weeks, repo status, races, injuries. Payload: training/views/season.py. Pure rendering.
import { useMemo, useState } from 'react';
import { Row, Panel, Stat, BarGauge } from '../kit/Panel';
import { TimeChart } from '../kit/TimeSeries';
import { Chip, Empty, Md, fmt, type Tone } from '../ui';
import { AnnualPlan, type AtpMetric, type Timeline } from './SeasonTimeline';

interface Race {
  file: string; name: string; date: string | null; rawDate: string; distanceKm: number | null; vertHm: number | null;
  status: string; result: string | null; outcome: string; daysToGo: number | null; goal?: string | null; source?: string;
}
interface Block { week: number; year: number; start: string; end: string; phase: string; longRun: string; vert: string; focus: string; plan: string; }
interface Ev { start: string; end: string; type: string; location: string; running: string; strength: string; notes: string; }
interface WeekPlan {
  year: number; week: number; start: string; end: string; title: string; legacy: boolean; runMin: number; runs: number;
  longRunMin: number | null; counts: Record<string, number>; minutes: Record<string, number>; problems: string[];
}
interface Upcoming {
  year: number; week: number; start: string; end: string; current: boolean; block: Block | null; events: Ev[];
  plan: WeekPlan | null; mentions: { source: string; text: string }[];
}
interface Doc { file: string; date: string | null; ageDays: number | null; stale: boolean | null; note: string; scheduled: boolean; }
interface Check { group: string; name: string; status: 'ok' | 'warn' | 'err' | 'skip'; messages: string[]; }
interface Injury {
  title: string; onset: string | null; end: string | null; active: boolean; around: string | null; status: string;
  returnMd: string; md: string; days: number | null;
}
export interface SeasonData {
  today: string; isoWeek: number;
  race: Race | null; nextRace: Race | null; mode: string[]; next: string[]; phase: Block | null;
  candidates: { deadline: string | null; items: { name: string; date: string; demand: string; weeks: string; note: string }[] };
  races: Race[];
  raceResults: { date: string; race: string; distance: string; time: string; notes: string }[];
  racePredictions: { file: string; title: string; race: string; week: number | null; year: number | null; prediction: string | null }[];
  timeline: Timeline;
  upcoming: Upcoming[];
  calendarNote: string;
  status: { md: string; lastUpdated: string | null; note: string; ageDays: number | null; stale: boolean | null; log: { date: string; time: string | null; text: string }[] };
  docs: Doc[];
  lint: Check[];
  counts: {
    plans: number; feedback: number; metrics: number; racePredictions: number; races: number; adr: number;
    activities: number | null; runs: number | null; rides: number | null; firstActivity: string | null; lastActivity: string | null;
    metricDays: number | null; lastMetricDay: string | null; records: number | null;
  };
  planProblems: { week: number; year: number; problems: string[] }[];
  injuries: Injury[];
  injuryPatterns: string;
}

const ask = (message: string) => document.dispatchEvent(new CustomEvent('coach-ask', { detail: { message, autoSend: true } }));
const daysUntil = (iso: string, today: string) => Math.round((Date.parse(iso) - Date.parse(today)) / 86400000);
const DAY_MS = 86400000;
const addDays = (iso: string, n: number) => new Date(Date.parse(iso + 'T12:00:00Z') + n * DAY_MS).toISOString().slice(0, 10);
const monthYear = (iso: string) => new Date(iso + 'T12:00:00').toLocaleDateString('de-AT', { month: 'short', year: 'numeric' });

const OUTCOME: Record<string, { tone: Tone; label: string }> = {
  dns: { tone: 'r', label: 'DNS' }, 'kein Start': { tone: 'r', label: 'kein Start' }, finished: { tone: 'g', label: 'gefinisht' },
  geplant: { tone: 'b', label: 'geplant' }, offen: { tone: 'n', label: 'Datum offen' }, vorbei: { tone: 'n', label: 'vorbei' },
};
const CHECK: Record<Check['status'], { tone: Tone; glyph: string }> = {
  ok: { tone: 'g', glyph: '✓' }, warn: { tone: 'y', glyph: '!' }, err: { tone: 'r', glyph: '✗' }, skip: { tone: 'n', glyph: '–' },
};

function demand(r: { distanceKm: number | null; vertHm: number | null }) {
  return [r.distanceKm != null ? `${fmt.km(r.distanceKm)} km` : null, r.vertHm != null ? `${fmt.int(r.vertHm)} hm` : null].filter(Boolean).join(' · ');
}

function Seg<T extends string>({ value, options, onChange }: { value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return (
    <span className="inline-flex rounded-[3px] border border-ln2 p-px text-[11px]">
      {options.map(([k, l]) => (
        <button key={k} type="button" onClick={() => onChange(k)}
          className={`px-2 py-0.5 rounded-[2px] font-semibold ${value === k ? 'bg-tx text-on' : 'text-tx2 hover:text-tx'}`}>{l}</button>
      ))}
    </span>
  );
}

// ---------------------------------------------------------------- panels

function UpcomingTable({ weeks, note, vars }: { weeks: Upcoming[]; note: string; vars: string }) {
  return (
    <div className="overflow-x-auto -mx-1">
      <table className="w-full text-[13px] min-w-[560px]">
        <tbody>
          {weeks.map(w => (
            <tr key={w.start} className="border-t border-ln first:border-0 align-top">
              <td className="py-1.5 px-1 w-20">
                <a href={`/plan?year=${w.year}&week=${w.week}${vars ? `&${vars}` : ''}`} className={`num font-semibold ${w.current ? 'text-b' : 'text-tx'} hover:underline`}>KW {w.week}</a>
                <div className="num text-[10px] text-tx3">{fmt.short(w.start)}–{fmt.short(w.end)}</div>
              </td>
              <td className="py-1.5 px-1">
                <div className="flex flex-wrap items-center gap-1.5">
                  {w.current && <Chip tone="b">diese Woche</Chip>}
                  {w.block && <Chip tone="v">{w.block.phase} · LR {w.block.longRun} · {w.block.vert} hm</Chip>}
                  {w.plan ? <span className="text-tx">{w.plan.title}</span> : <span className="text-tx3">noch kein Wochenplan</span>}
                </div>
                {w.events.map((e, i) => (
                  <div key={i} className="text-xs mt-0.5"><span className="text-o">{e.type || 'Event'}</span> <span className="text-tx2">{e.location} · Lauf: {e.running || '–'} · Kraft: {e.strength || '–'}</span></div>
                ))}
                {w.mentions.map((m, i) => (
                  <div key={i} className="text-xs text-tx2 flex gap-2 mt-0.5"><span className="num text-tx3 shrink-0">{m.source.replace('.md', '')}</span><span className="min-w-0">{m.text}</span></div>
                ))}
              </td>
              <td className="py-1.5 px-1 num text-[11px] text-tx3 text-right whitespace-nowrap">
                {w.plan && <>
                  <div>{w.plan.runs} Läufe · {fmt.dur(w.plan.runMin)}</div>
                  {w.plan.longRunMin && <div>LR {w.plan.longRunMin}′</div>}
                  {[w.plan.counts.strength && `Kraft ${w.plan.counts.strength}×`, w.plan.counts.bike && `Rad ${w.plan.counts.bike}×`, w.plan.counts.footwork && `Fußarbeit ${w.plan.counts.footwork}×`].filter(Boolean).map(s => <div key={String(s)}>{s}</div>)}
                </>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {note && <div className="pt-2 text-xs text-tx3">calendar.md: {note}</div>}
    </div>
  );
}

function CountsGrid({ c }: { c: SeasonData['counts'] }) {
  const items: [string, string, string?][] = [
    ['Wochenpläne', fmt.int(c.plans), 'trainings/'],
    ['Feedbacks', fmt.int(c.feedback), 'feedback/'],
    ['Metrik-Wochen', fmt.int(c.metrics), 'metrics/'],
    ['Rennen', fmt.int(c.races), `${c.racePredictions} Prognosen`],
    ['Aktivitäten', fmt.int(c.activities), c.firstActivity ? `seit ${c.firstActivity.slice(0, 4)}` : 'DB'],
    ['Läufe', fmt.int(c.runs), `${fmt.int(c.rides)} Rad`],
    ['Sekunden', c.records != null ? `${fmt.num(c.records / 1e6, 1)} M` : '–', 'records'],
    ['Metrik-Tage', fmt.int(c.metricDays), c.lastMetricDay ? `bis ${fmt.short(c.lastMetricDay)}` : ''],
    ['ADRs', fmt.int(c.adr), 'docs/adr/'],
  ];
  return (
    <div className="grid grid-cols-3 sm:grid-cols-5 lg:grid-cols-9 gap-x-4 gap-y-2">
      {items.map(([l, v, s]) => (
        <div key={l} className="min-w-0">
          <div className="lbl truncate">{l}</div>
          <div className="num text-2xl leading-tight">{v}</div>
          {s && <div className="num text-[10px] text-tx3 truncate">{s}</div>}
        </div>
      ))}
    </div>
  );
}

function LogList({ log }: { log: SeasonData['status']['log'] }) {
  const [open, setOpen] = useState<number | null>(0);
  if (!log.length) return <Empty>Keine Log-Einträge.</Empty>;
  return (
    <ol className="flex flex-col">
      {log.map((e, i) => (
        <li key={i} className="border-t border-ln first:border-0">
          <button type="button" className="text-left w-full py-1.5 flex gap-3" onClick={() => setOpen(open === i ? null : i)}>
            <span className={`num text-[11px] whitespace-nowrap w-24 shrink-0 ${i === 0 ? 'text-b' : 'text-tx3'}`}>{fmt.day(e.date)}{e.time ? ` ${e.time}` : ''}</span>
            <div className={`text-[13px] text-tx2 min-w-0 ${open === i ? '' : 'line-clamp-2'}`}><Md text={e.text} className="[&_p]:m-0 text-[13px]!" /></div>
          </button>
        </li>
      ))}
    </ol>
  );
}

function LintTable({ checks }: { checks: Check[] }) {
  return (
    <table className="w-full text-[13px]">
      <tbody>
        {checks.map(c => (
          <tr key={c.group + c.name} className="border-t border-ln first:border-0 align-top">
            <td className="py-1 pr-2 w-5"><span className={`font-bold ${CHECK[c.status].tone === 'n' ? 'text-tx3' : `text-${CHECK[c.status].tone}`}`}>{CHECK[c.status].glyph}</span></td>
            <td className="py-1 pr-2 text-[11px] text-tx3 w-12">{c.group}</td>
            <td className="py-1">
              <div className="text-tx">{c.name}</div>
              {c.messages.map((m, i) => <div key={i} className="num text-[11px] text-tx3 break-words">{m}</div>)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function RacesTable({ d }: { d: SeasonData }) {
  return (
    <div className="flex flex-col">
      {d.races.map(r => {
        const o = OUTCOME[r.outcome] ?? OUTCOME.vorbei;
        return (
          <details key={r.file} className="border-t border-ln first:border-0 py-1.5">
            <summary className="cursor-pointer grid grid-cols-[72px_1fr_auto] gap-3 items-baseline text-[13px]">
              <span className="num text-[11px] text-tx3">{r.date ? fmt.short(r.date) + r.date.slice(2, 4) : r.rawDate.slice(0, 10) || '–'}</span>
              <span className="min-w-0"><span className="text-tx">{r.name}</span> <span className="text-xs text-tx3">{demand(r)}</span></span>
              <Chip tone={o.tone}>{o.label}</Chip>
            </summary>
            <div className="pl-[84px] pt-1 text-xs text-tx2 flex flex-col gap-1">
              {r.result && <div><b className="text-tx">Ergebnis:</b> {r.result}</div>}
              {r.status && <div>{r.status}</div>}
              <div className="num text-[10px] text-tx3">races/{r.file}</div>
            </div>
          </details>
        );
      })}
      {!d.races.length && <Empty>Keine Rennen in races/.</Empty>}
      {d.raceResults.length > 0 && (
        <div className="overflow-x-auto mt-2">
          <div className="lbl mb-1">Ergebnisse · benchmarks.md</div>
          <table className="w-full text-[13px]">
            <tbody>
              {d.raceResults.map((r, i) => (
                <tr key={i} className="border-t border-ln">
                  <td className="py-1 pr-3 num text-[11px] text-tx3 whitespace-nowrap">{r.date}</td>
                  <td className="py-1 pr-3">{r.race}<div className="text-[11px] text-tx3">{r.distance}</div></td>
                  <td className="py-1 pr-3 num text-base whitespace-nowrap">{r.time}</td>
                  <td className="py-1 text-xs text-tx3 hidden md:table-cell">{r.notes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function InjuryList({ list, patterns }: { list: Injury[]; patterns: string }) {
  return (
    <>
      <div className="flex flex-col">
        {list.map(i => (
          <details key={i.title} className={`border-t border-ln first:border-0 py-1.5 ${i.active ? 'border-l-2 border-l-[var(--r)] pl-2' : ''}`} open={i.active}>
            <summary className="cursor-pointer flex flex-wrap items-baseline justify-between gap-2 text-[13px]">
              <span className="text-tx font-semibold">{i.title.replace(/^\d{4}\s*—\s*/, '')}</span>
              <span className="num text-[11px] text-tx3">
                {i.onset ? `${fmt.short(i.onset)}${i.onset.slice(2, 4)} → ${i.end ? fmt.short(i.end) + i.end.slice(2, 4) : 'offen'}` : i.around ?? i.title.slice(0, 4)}
                {i.days != null && ` · ${i.days} T`}
              </span>
            </summary>
            <div className="mt-1.5 flex flex-col gap-1.5">
              {i.status && <div className="text-xs text-tx2"><b className="text-tx">Status:</b> {i.status}</div>}
              {i.returnMd && <Md text={i.returnMd} className="text-xs!" />}
              <details>
                <summary className="cursor-pointer text-[11px] text-tx3">ganzer Eintrag</summary>
                <Md text={i.md} className="mt-1 text-xs!" />
              </details>
            </div>
          </details>
        ))}
        {!list.length && <Empty>Keine Einträge.</Empty>}
      </div>
      {patterns && (
        <details>
          <summary className="cursor-pointer lbl">Muster & Notizen</summary>
          <Md text={patterns} className="mt-1 text-xs!" />
        </details>
      )}
    </>
  );
}

// ---------------------------------------------------------------- page

export default function Season({ d, vars = '' }: { d: SeasonData; vars?: string }) {
  const [metric, setMetric] = useState<AtpMetric>('min');
  const q = vars ? `?${vars}` : '';
  const tl = d.timeline;
  const r = d.race ?? d.nextRace;
  const dl = d.candidates.deadline;
  const finished = d.races.filter(x => x.outcome === 'finished').length;
  const dns = d.races.filter(x => x.outcome === 'dns' || x.outcome === 'kein Start').length;
  const lintBad = d.lint.filter(c => c.status === 'err' || c.status === 'warn').length;
  const lintErr = d.lint.some(c => c.status === 'err');
  const stale = d.docs.filter(x => x.stale).length;
  const active = d.injuries.filter(i => i.active);
  const problems = d.planProblems.reduce((s, w) => s + w.problems.length, 0);
  const window = `${monthYear(tl.start)} – ${monthYear(tl.end)}`;

  // PMC on every day of the window (future days empty) so the crosshair lines up with the ATP weeks
  const pmc = useMemo(() => {
    const by = new Map(tl.pmc.map(p => [p.day, p]));
    const days: string[] = [];
    for (let x = tl.start; x <= tl.end; x = addDays(x, 1)) days.push(x);
    const get = (k: 'ctl' | 'atl' | 'form' | 'trimp') => days.map(x => { const p = by.get(x); return p ? (k === 'trimp' ? p.trimp || null : p[k]) : null; });
    return { days, ctl: get('ctl'), atl: get('atl'), form: get('form'), trimp: get('trimp') };
  }, [tl]);
  const last = tl.pmc[tl.pmc.length - 1];
  const done = tl.bars.filter(b => !b.future && b.hasPlan);
  const planSum = done.reduce((s, b) => s + b.plannedMin, 0), actSum = done.reduce((s, b) => s + b.actualMin, 0);
  const rates = Object.entries(tl.trimpRates).map(([k, v]) => `${k === 'run' ? 'Lauf' : 'Rad'} ${fmt.num(v, 2)}/min`).join(' · ');
  const rangeInfo = tl.range.widened
    ? `Zeitraum ${tl.range.key} ist kürzer als 6 Monate — Saison zeigt trotzdem ${tl.range.backDays} Tage zurück + ${tl.range.aheadWeeks} Wochen voraus.`
    : `Zeitraum ${tl.range.key} zurück + ${tl.range.aheadWeeks} Wochen voraus.`;

  return (
    <div className="flex flex-col gap-3">
      <Row id="season-kpi" title={r ? `${r.name}` : 'Base/Aufbau · kein Zielrennen'} hint={`KW ${d.isoWeek} · ${d.mode[0] && !d.race ? d.mode[0] : window}`}>
        {r ? (
          <Stat w={3} title={d.race ? 'Zielrennen' : 'Nächstes Rennen'} value={r.daysToGo ?? '–'} unit="Tage" tone="b"
            sub={<>{fmt.day(r.date)} · {demand(r) || '–'}{r.goal ? ` · Ziel ${r.goal}` : ''}</>} info={r.source ? `Quelle ${r.source}` : `races/${r.file}`} />
        ) : (
          <Stat w={3} title="Zielrennen" value="–" sub={d.mode[0] ?? 'Kein races/current-race-*.md Symlink.'} info="kein races/current-race-*.md Symlink = nichts aktiv" />
        )}
        {dl && !d.race ? (
          <Stat w={2} title="Entscheidungsfrist 2027" value={daysUntil(dl, d.today)} unit="Tage" tone={daysUntil(dl, d.today) <= 7 ? 'y' : 'n'}
            sub={`${fmt.day(dl)} · ${d.candidates.items.length} Kandidaten · bis dahin Base-Modus`} info="races/candidates-2027.md · Entscheidungsfrist" />
        ) : (
          <Stat w={2} title="Phase" value={d.phase ? d.phase.phase : 'Base'} tone="v" sub={d.phase ? `W${d.phase.week} · LR ${d.phase.longRun} · ${d.phase.vert} hm` : 'keine Build-Plan-Targets'} />
        )}
        <Stat w={2} title="Fitness (CTL)" value={fmt.num(last?.ctl)} tone="b" spark={tl.pmc.map(p => p.ctl)} href={`/load${q}`}
          sub={`Form ${fmt.signed(last ? last.ctl - last.atl : null)} · Ermüdung ${fmt.num(last?.atl)}`} info="42-Tage exponentiell gewichtete TRIMP (training/load.py pmc)" />
        <Stat w={2} title="Rennen" value={d.races.length} sub={`${finished} gefinisht · ${dns} DNS`} />
        <Stat w={1} sm={3} title="Lint" value={lintBad || '✓'} tone={lintErr ? 'r' : lintBad ? 'y' : 'g'} sub={lintBad ? 'Hinweise' : 'grün'} />
        <Stat w={2} title="Doku · Verletzung" value={stale || '✓'} tone={stale ? 'r' : 'g'}
          sub={`${stale ? `${stale} veraltet` : 'Doku frisch'} · ${active.length ? `${active.length} Verletzung aktiv` : 'nichts aktiv'}`} />
      </Row>

      <Row id="season-atp" title="Saisonplan" hint={`${window} · ${tl.bars.length} Wochen`}>
        <Panel w={12} title="Annual Training Plan"
          info={`Pro Woche: geplant (gestrichelt, trainings/week-*.md) vs. aufgezeichnet (DB). TRIMP geplant = geplante Lauf/Rad-Minuten × TRIMP/min der letzten 42 Tage (${rates || 'keine Rate'}). ${rangeInfo} Klick = Woche öffnen.`}
          tools={<>
            <span className="hidden md:inline text-[11px] text-tx3">{done.length ? `Plan-Wochen bisher: ${fmt.dur(actSum)} / ${fmt.dur(planSum)}` : ''}</span>
            <Seg value={metric} onChange={setMetric} options={[['min', 'Minuten'], ['trimp', 'TRIMP']]} />
          </>}>
          {tl.range.widened && <div className="text-[11px] text-tx3 -mt-1">{rangeInfo}</div>}
          <AnnualPlan t={tl} today={d.today} metric={metric} vars={vars} />
        </Panel>
        <Panel w={12} title="Performance Management" href={`/load${q}`} info="Fitness (CTL, 42 T) · Ermüdung (ATL, 7 T) · Form (TSB) · TRIMP pro Tag — gleiches Fenster wie der Saisonplan">
          {tl.pmc.length ? (
            <TimeChart days={pmc.days} height={200} markDay={d.today} yFmt={v => String(Math.round(v))}
              series={[
                { key: 'trimp', label: 'TRIMP', color: 'var(--tx3)', values: pmc.trimp, kind: 'bar', axis: 'right', opacity: 0.45 },
                { key: 'form', label: 'Form', color: 'var(--form)', values: pmc.form, kind: 'bar', opacity: 0.55 },
                { key: 'ctl', label: 'Fitness', color: 'var(--ctl)', values: pmc.ctl, width: 2.5 },
                { key: 'atl', label: 'Ermüdung', color: 'var(--atl)', values: pmc.atl, width: 1.5 },
              ]} />
          ) : <Empty>Keine Belastungsdaten (DB nicht verfügbar).</Empty>}
        </Panel>
      </Row>

      <Row id="season-focus" title="Fokus" hint="Was heute zählt · nächste 8 Wochen">
        <Panel w={4} title="Was heute dafür zählt" info="Build-Plan-Block der Woche · STATUS.md **Next** · Current Target"
          tools={<button type="button" className="btn2 min-h-6! text-xs!" onClick={() => ask('Wo stehe ich in der Saison? Fasse STATUS.md, Rennen und die nächsten 8 Wochen zusammen.')}>Frag den Coach</button>}>
          {d.phase ? (
            <div className="border-l-2 pl-2 text-[13px]" style={{ borderColor: 'var(--v)' }}>
              <b className="text-tx">{d.phase.phase}</b> · W{d.phase.week} · LR {d.phase.longRun} · {d.phase.vert} hm
              <div className="text-tx3 text-xs">{d.phase.focus}</div>
            </div>
          ) : (
            <div className="border-l-2 pl-2 text-[13px]" style={{ borderColor: 'var(--o)' }}>
              <b className="text-tx">Base/Aufbau.</b> <span className="text-tx2">Keine Build-Plan-Targets — Umfang vor Intensität.</span>
            </div>
          )}
          <table className="w-full text-[13px]">
            <tbody>
              {d.next.map((n, i) => (
                <tr key={i} className="border-t border-ln align-top"><td className="py-1 pr-2 num text-tx3 w-4">{i + 1}</td><td className="py-1 text-tx2">{n}</td></tr>
              ))}
            </tbody>
          </table>
          {d.mode.map((m, i) => <div key={i} className="text-xs text-tx3">{m}</div>)}
        </Panel>
        <Panel w={8} title="Nächste 8 Wochen" info="Build-Plan-Block, calendar.md-Events, Wochenplan und Erwähnungen (W50/KW50) in STATUS/zones/calendar/Kandidaten">
          <UpcomingTable weeks={d.upcoming} note={d.calendarNote} vars={vars} />
        </Panel>
      </Row>

      <Row id="season-repo" title="Repo-Stand" hint="STATUS.md · Log · Doku · Lint">
        <Panel w={12} title="Bestand" info="Dateien im Repo + DuckDB-Zeilen">
          <CountsGrid c={d.counts} />
        </Panel>
        <Panel w={7} title="Stand · STATUS.md" info={d.status.note || 'Snapshot (<60 Zeilen)'}
          tools={d.status.lastUpdated ? <Chip tone={d.status.stale ? 'r' : d.status.ageDays! > 7 ? 'y' : 'g'}>{fmt.day(d.status.lastUpdated)} · {d.status.ageDays} T</Chip> : undefined}
          bodyClass="max-h-[520px] overflow-y-auto">
          {d.status.md ? <Md text={d.status.md} className="text-[13px]!" /> : <Empty>STATUS.md fehlt.</Empty>}
        </Panel>
        <Panel w={5} title="Verlauf · STATUS-log.md" info="neueste zuerst · Klick klappt auf" bodyClass="max-h-[520px] overflow-y-auto">
          <LogList log={d.status.log} />
        </Panel>
        <Panel w={4} title="Doku-Frische" info="Last updated · > 30 T = veraltet · „frei“ = ändert sich nur bei Anlass (zones.md nach Test), kein Frische-Flag">
          <BarGauge max={60} rows={d.docs.map(doc => {
            const tone: Tone = doc.date == null ? 'r' : doc.stale ? 'r' : !doc.scheduled ? 'n' : (doc.ageDays ?? 0) > 14 ? 'y' : 'g';
            return {
              label: <span className="num" title={doc.note}>{doc.file}</span>, value: Math.min(doc.ageDays ?? 60, 60), marker: 30, tone,
              text: doc.ageDays != null ? `${doc.ageDays} T${doc.scheduled ? '' : ' · frei'}` : 'kein Datum',
            };
          })} />
        </Panel>
        <Panel w={5} title="Lint" info="scripts/lint.sh · in-process (Apple-Reminders-Check nur im Skript)"
          tools={<span className="flex gap-1"><Chip tone="g">{d.lint.filter(c => c.status === 'ok').length} ok</Chip>
            {d.lint.some(c => c.status === 'warn') && <Chip tone="y">{d.lint.filter(c => c.status === 'warn').length}</Chip>}
            {lintErr && <Chip tone="r">{d.lint.filter(c => c.status === 'err').length}</Chip>}</span>}>
          <LintTable checks={d.lint} />
        </Panel>
        <Panel w={3} title="Plan-Parser" info="training/plan.py · Formatprobleme je Wochenplan"
          tools={<Chip tone={problems ? 'y' : 'g'}>{problems ? `${problems} in ${d.planProblems.length} Wo` : 'sauber'}</Chip>}>
          {!d.planProblems.length && <Empty>Alle Wochenpläne parsen sauber.</Empty>}
          {[...d.planProblems].reverse().map(w => (
            <details key={`${w.year}-${w.week}`} className="border-t border-ln first:border-0 py-1">
              <summary className="cursor-pointer text-[13px] flex justify-between gap-2">
                <span className="num">week-{String(w.week).padStart(2, '0')}-{w.year}.md</span>
                <span className="text-tx3 text-xs">{w.problems.length}</span>
              </summary>
              <ul className="mt-1 flex flex-col gap-0.5">{w.problems.map((m, i) => <li key={i} className="num text-[11px] text-tx3 break-words">{m}</li>)}</ul>
            </details>
          ))}
        </Panel>
      </Row>

      <Row id="season-races" title="Rennen & Gesundheit" hint="races/ · benchmarks.md · race-predictions/ · injuries.md">
        <Panel w={6} title={`Rennen · ${d.races.length}`} info="races/*.md (Archiv) + Race Results aus benchmarks.md">
          <RacesTable d={d} />
        </Panel>
        <Panel w={6} title="Verletzungen & Krankheit" info="injuries.md"
          tools={<Chip tone={active.length ? 'r' : 'g'}>{active.length ? `${active.length} aktiv` : 'nichts aktiv'}</Chip>}>
          <InjuryList list={d.injuries} patterns={d.injuryPatterns} />
        </Panel>
        <Panel w={7} title="Kandidaten 2027" info="races/candidates-2027.md"
          tools={<>
            {dl && <Chip tone="y">Frist {fmt.day(dl)}</Chip>}
            {dl && !d.race && <button type="button" className="btn2 min-h-6! text-xs!" onClick={() => ask('Hilf mir, das Zielrennen 2027 aus races/candidates-2027.md festzulegen. Was passt zu meinem aktuellen Stand?')}>Besprechen</button>}
          </>}>
          {d.candidates.items.length ? (
            <div className="overflow-x-auto -mx-1">
              <table className="w-full text-[13px] min-w-[480px]">
                <thead><tr className="text-[11px] text-tx3 text-left"><th className="font-normal px-1 py-1">Rennen</th><th className="font-normal px-1">Datum · Anspruch</th><th className="font-normal px-1 text-right">Wochen</th></tr></thead>
                <tbody>
                  {d.candidates.items.map(x => (
                    <tr key={x.name} className="border-t border-ln align-top">
                      <td className="px-1 py-1.5"><div className="text-tx font-semibold">{x.name}</div><div className="text-xs text-tx2">{x.note}</div></td>
                      <td className="px-1 py-1.5 num text-[11px] text-tx3">{x.date}<br />{x.demand}</td>
                      <td className="px-1 py-1.5 num text-right text-base">{x.weeks}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <Empty>Keine Kandidaten.</Empty>}
        </Panel>
        <Panel w={5} title="Race-Prognosen" info="race-predictions/">
          {d.racePredictions.length ? (
            <table className="w-full text-[13px]">
              <tbody>
                {d.racePredictions.map(x => (
                  <tr key={x.file} className="border-t border-ln first:border-0">
                    <td className="py-1"><div className="text-tx capitalize">{x.race}</div><div className="num text-[10px] text-tx3">W{x.week} {x.year}</div></td>
                    <td className="py-1 num text-lg text-right whitespace-nowrap">{x.prediction ?? '–'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <Empty>Keine Prognosen.</Empty>}
        </Panel>
      </Row>
      <div className="text-[11px] text-tx3">Quellen: STATUS.md, STATUS-log.md, races/, calendar.md, plans/build-plan-*.md, injuries.md, benchmarks.md, trainings/, DuckDB.</div>
    </div>
  );
}
