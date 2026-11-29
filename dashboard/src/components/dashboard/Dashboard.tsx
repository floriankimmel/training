// Home board: rows of panels — Heute · Fitness · Woche · Erholung & Körper · Status.
// Payload: training/views/dashboard.py (today view + PMC + daily series over ?range=).
import { Board, Row, Panel, Stat, Gauge, BarGauge } from '../kit/Panel';
import { TimeChart } from '../kit/TimeSeries';
import { Chip, Empty, Md, fmt, sportStyle, verdictTone, type Tone } from '../ui';
import type { TodayData } from '../today/Today';
import { COMPLIANCE, ComplianceLegend } from '../kit/compliance';

interface Pmc { day: string; trimp: number; ctl: number; atl: number; form: number; }
interface Series { day: string; hrv: number | null; rhr: number | null; sleep: number | null; kg: number | null; kcal: number | null; protein: number | null; }
type Day = TodayData['days'][number] & { plannedMin: number | null; doneMin: number; compliance: keyof typeof COMPLIANCE; compliancePct: number | null };
export interface DashboardData extends Omit<TodayData, 'days'> {
  days: Day[];
  range: { key: string; days: number; start: string; end: string };
  pmc: Pmc[];
  fitness: { ctl: number | null; atl: number | null; form: number | null; ctlDelta7: number | null };
  series: Series[];
  verdicts: Record<string, 'GREEN' | 'AMBER' | 'RED' | null>;
}

const CALL: Record<TodayData['call'], { word: string; tone: Tone }> = {
  TRAINIEREN: { word: 'Trainieren', tone: 'g' }, ANPASSEN: { word: 'Anpassen', tone: 'y' }, ERHOLEN: { word: 'Erholen', tone: 'r' },
  RUHETAG: { word: 'Ruhetag', tone: 'v' }, ERLEDIGT: { word: 'Erledigt', tone: 'b' },
};
const ask = (message: string) => document.dispatchEvent(new CustomEvent('coach-ask', { detail: { message, autoSend: true } }));
const rolling = (xs: (number | null)[], n: number) => xs.map((_, i) => {
  const w = xs.slice(Math.max(0, i - n + 1), i + 1).filter((v): v is number => v != null);
  return w.length >= Math.min(3, n) ? w.reduce((a, b) => a + b, 0) / w.length : null;
});
const formTone = (f: number | null): Tone => (f == null ? 'n' : f > 5 ? 'g' : f < -20 ? 'r' : f < -10 ? 'y' : 'b');

export default function Dashboard({ d }: { d: DashboardData }) {
  const r = d.readiness;
  const call = CALL[d.call];
  const days = d.series.map(s => s.day);
  const hrv = d.series.map(s => s.hrv), rhr = d.series.map(s => s.rhr), sleep = d.series.map(s => s.sleep);
  const kg = d.series.map(s => s.kg), kcal = d.series.map(s => s.kcal);
  const pmcDays = d.pmc.map(p => p.day);
  const l = d.load;
  const acwrTone: Tone = l?.acwr == null ? 'n' : l.acwr > 1.5 ? 'r' : l.acwr > 1.3 || l.acwr < 0.8 ? 'y' : 'g';
  const wt = d.weekTotals;

  return (
    <div className="flex flex-col gap-3">
      <Row id="dash-today" title="Heute" hint={`${fmt.day(d.today)} · KW ${d.week}`}>
        <Panel title="Entscheidung" w={5} info="Readiness (HRV/Ruhepuls/Schlaf-Flags) × Wochenplan" href="/plan">
          <div className="flex items-baseline gap-3">
            <span className={`num text-5xl font-bold text-${call.tone}`}>{call.word}</span>
            {r?.verdict && <Chip tone={verdictTone(r.verdict)}>{r.verdict}</Chip>}
          </div>
          <p className="text-sm text-tx2">{d.callText}</p>
          {d.todayEinheiten.length ? (
            <table className="w-full text-[13px]">
              <tbody>
                {d.todayEinheiten.map((e, i) => {
                  const s = sportStyle(e.kind);
                  const done = d.todayActual.find(a => a.kind === e.kind);
                  return (
                    <tr key={i} className="border-t border-ln">
                      <td className="py-1.5 w-1"><span className="block w-1 h-5 rounded-sm" style={{ background: s.color }} /></td>
                      <td className="py-1.5 pl-2 text-tx3 w-20">{s.label}</td>
                      <td className="py-1.5 text-tx truncate">{e.title}</td>
                      <td className="py-1.5 text-right num text-tx2">{e.duration}</td>
                      <td className="py-1.5 pl-2 w-14 text-right">{done ? <a href={`/workouts/${done.id}`} className="text-g">✓ {fmt.dur(done.min)}</a> : <span className="text-tx3">offen</span>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          ) : <Empty>{d.hasPlan ? 'Heute nichts geplant.' : `Kein Plan für KW ${d.week}.`}</Empty>}
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn2" onClick={() => ask(`Erkläre meine heutige Einheit (${d.todayEinheiten.map(e => e.title).join(', ') || 'keine'}) bei Readiness ${r?.verdict ?? '?'}. Kurz.`)}>Frag warum</button>
            {d.todayBody && <details className="w-full"><summary className="cursor-pointer text-xs text-tx3">Plantext</summary><Md text={d.todayBody} className="mt-2 text-[13px]!" /></details>}
          </div>
        </Panel>

        <div className="col-span-12 md:col-span-7">
          <Board>
            <Stat w={4} sm={4} title="Readiness" bg tone={verdictTone(r?.verdict)} value={r?.verdict ?? '–'}
              sub={r ? (r.reasons.length ? r.reasons.join(' · ') : 'keine Flags') : 'keine Daten'} href="/recovery" info="0 Flags GREEN · 1 AMBER · 2+ RED (ADR 0002)" />
            <Stat w={4} sm={4} title="HRV 3 Tage" value={r?.hrv_3d == null ? '–' : Math.round(r.hrv_3d)} unit="ms" tone={r?.hrv_flag ? 'y' : 'g'}
              spark={hrv} delta={r?.hrv_z == null ? undefined : `z ${fmt.signed(r.hrv_z)}`} sub={`Basis ${r?.hrv_base == null ? '–' : Math.round(r.hrv_base)} ms`} href="/recovery" />
            <Stat w={4} sm={4} title="Ruhepuls 7 Tage" value={r?.rhr_7d == null ? '–' : Math.round(r.rhr_7d)} unit="bpm" tone={r?.rhr_flag ? 'y' : 'g'}
              spark={rhr} delta={r?.rhr_7d != null && r.rhr_base != null ? fmt.signed(r.rhr_7d - r.rhr_base) : undefined} sub={`Basis ${r?.rhr_base == null ? '–' : Math.round(r.rhr_base)} bpm`} href="/recovery" />
            <Stat w={4} sm={4} title="Schlaf 7 Tage" value={fmt.dur(r?.sleep_7d)} tone={r?.sleep_flag ? 'y' : 'g'} spark={sleep}
              sub={`30 Tage ${fmt.dur(r?.sleep_30d)} · letzte Nacht ${fmt.dur(d.lastNight?.sleepMin)}`} href="/recovery" />
            <Stat w={4} sm={4} title="Fitness (CTL)" value={fmt.num(d.fitness.ctl)} tone="b" spark={d.pmc.map(p => p.ctl)}
              delta={d.fitness.ctlDelta7 == null ? undefined : `${fmt.signed(d.fitness.ctlDelta7)} /7T`} sub="42-Tage-Last (TRIMP)" href="/load" info="Fitness = 42-Tage exponentiell gewichtete TRIMP (GLOSSARY: PMC)" />
            <Stat w={4} sm={4} title="Form (TSB)" value={fmt.signed(d.fitness.form)} tone={formTone(d.fitness.form)} spark={d.pmc.map(p => p.form)}
              sub={`Ermüdung ${fmt.num(d.fitness.atl)} · > 0 frisch`} href="/load" info="Form = Fitness − Ermüdung (7 Tage)" />
          </Board>
        </div>
      </Row>

      <Row id="dash-fitness" title="Fitness & Belastung" hint={`${d.range.days} Tage`}>
        <Panel title="Performance Management" w={9} info="Fitness (CTL, 42 T) · Ermüdung (ATL, 7 T) · Form (TSB) · TRIMP pro Tag" href="/load">
          <TimeChart days={pmcDays} height={240} yFmt={v => String(Math.round(v))} markDay={d.today}
            series={[
              { key: 'trimp', label: 'TRIMP', color: 'var(--tx3)', values: d.pmc.map(p => p.trimp || null), kind: 'bar', axis: 'right', opacity: 0.45 },
              { key: 'form', label: 'Form', color: 'var(--form)', values: d.pmc.map(p => p.form), kind: 'bar', opacity: 0.55 },
              { key: 'ctl', label: 'Fitness', color: 'var(--ctl)', values: d.pmc.map(p => p.ctl), width: 2.5 },
              { key: 'atl', label: 'Ermüdung', color: 'var(--atl)', values: d.pmc.map(p => p.atl), width: 1.5 },
            ]} />
        </Panel>
        <Panel title="ACWR" w={3} info="akut 7 T / chronisch 28 T · Sweet Spot 0,8–1,3 · > 1,5 Spike" href="/load">
          <Gauge value={l?.acwr ?? null} min={0} max={2} label={`akut ${fmt.int(l?.acute)} · chronisch ${fmt.int(l?.chronic)}/Wo`}
            bands={[{ to: 0.8, tone: 'y' }, { to: 1.3, tone: 'g' }, { to: 1.5, tone: 'y' }, { to: 2, tone: 'r' }]} />
          <div className="grid grid-cols-2 gap-2 text-center">
            <div><div className="lbl">Monotonie</div><div className={`num text-xl ${l?.monotony != null && l.monotony > l.monotonyHigh ? 'text-r' : ''}`}>{l?.monotony == null ? '–' : fmt.num(l.monotony, 2)}</div></div>
            <div><div className="lbl">Strain</div><div className="num text-xl">{fmt.int(l?.strain)}</div></div>
          </div>
          <span className={`text-xs text-center text-${acwrTone}`}>{acwrTone === 'g' ? 'im Sweet Spot' : acwrTone === 'r' ? 'Spike' : acwrTone === 'y' ? 'außerhalb Sweet Spot' : ''}</span>
        </Panel>
      </Row>

      <Row id="dash-week" title={`Woche KW ${d.week}`} hint={d.philosophy && !/^status\b/i.test(d.philosophy) ? d.philosophy.slice(0, 120) : undefined}>
        <Panel title="Plan vs. Ist" w={8} href="/calendar" tools={<ComplianceLegend />}>
          <div className="grid grid-cols-7 gap-1">
            {d.days.map(day => {
              const c = COMPLIANCE[day.compliance];
              const first = day.einheiten.find(e => e.kind !== 'rest');
              return (
                <a key={day.date} href={`/plan?year=${d.year}&week=${d.week}&day=${day.date}`}
                  className={`hv flex flex-col gap-0.5 rounded-[3px] border-l-[3px] bg-s2 p-1.5 min-w-0 ${day.date === d.today ? 'ring-1 ring-tx3' : ''}`}
                  style={{ borderLeftColor: c.color }} title={`${c.label}${day.compliancePct != null ? ` · ${day.compliancePct} %` : ''}`}>
                  <div className="flex justify-between text-[11px]"><span className="text-tx3">{fmt.day(day.date).split(' ')[0]}</span><span className="text-tx3">{day.date.slice(8)}</span></div>
                  <div className="text-[12px] text-tx leading-tight line-clamp-2 min-h-[2lh]">{first?.title ?? 'Ruhetag'}</div>
                  <div className="flex justify-between text-[11px] num">
                    <span className="text-tx3">{day.plannedMin ? `${day.plannedMin}′` : ''}</span>
                    <span style={{ color: c.color }}>{day.doneMin ? fmt.dur(day.doneMin) : c.short}</span>
                  </div>
                </a>
              );
            })}
          </div>
        </Panel>
        <Panel title="Wochensumme" w={4} href="/plan">
          <BarGauge rows={[
            { label: 'Lauf-Min', value: wt.doneRunMin, marker: wt.plannedRunMin, text: `${Math.round(wt.doneRunMin)} / ${wt.plannedRunMin}`, tone: 'b' },
            { label: 'Einheiten', value: wt.sessionsDone, marker: wt.sessionsPlanned, text: `${wt.sessionsDone} / ${wt.sessionsPlanned}`, tone: 'g' },
          ]} />
          <div className="grid grid-cols-2 gap-2">
            <div><div className="lbl">Lauf-km</div><div className="num text-2xl">{fmt.km(wt.doneKm)}</div></div>
            <div><div className="lbl">Höhenmeter</div><div className="num text-2xl">{Math.round(wt.doneVert)}</div></div>
          </div>
        </Panel>
      </Row>

      <Row id="dash-body" title="Erholung & Körper" hint={`${d.range.days} Tage`}>
        <Panel title="HRV & Ruhepuls" w={6} href="/recovery">
          <TimeChart days={days} height={190} markDay={d.today}
            series={[
              { key: 'hrv', label: 'HRV Nacht', color: 'var(--g)', values: hrv, kind: 'dots', opacity: 0.4 },
              { key: 'hrv7', label: 'HRV Ø7', color: 'var(--g)', values: rolling(hrv, 7) },
              { key: 'rhr7', label: 'Ruhepuls Ø7', color: 'var(--r)', values: rolling(rhr, 7), axis: 'right' },
            ]} />
        </Panel>
        <Panel title="Schlaf" w={6} href="/recovery">
          <TimeChart days={days} height={190} markDay={d.today} yFmt={v => fmt.dur(v)}
            series={[
              { key: 'sleep', label: 'Schlaf', color: 'var(--v)', values: sleep, kind: 'bar', opacity: 0.6, fmt: v => fmt.dur(v) },
              { key: 'sleep7', label: 'Ø7', color: 'var(--tx)', values: rolling(sleep, 7), fmt: v => fmt.dur(v) },
            ]} />
        </Panel>
        <Panel title="Körpergewicht" w={6} href="/body" info={d.weight?.warning ? `Warnung: ${d.weight.warning}` : '7-Tage-Ø, Warnung ab ±1,5 kg/Woche'}>
          <TimeChart days={days} height={170} markDay={d.today} yFmt={v => v.toFixed(1)}
            series={[
              { key: 'kg', label: 'Wiegung', color: 'var(--b)', values: kg, kind: 'dots', opacity: 0.6, fmt: v => `${v.toFixed(1)} kg` },
              { key: 'kg7', label: 'Ø7', color: 'var(--b)', values: rolling(kg, 7), fmt: v => `${v.toFixed(1)} kg` },
            ]} />
        </Panel>
        <Panel title="Energie (gegessen)" w={6} href="/body" info="nutrition_daily · kein Eintrag = nicht erfasst (≠ 0)">
          <TimeChart days={days} height={170} markDay={d.today} gaps={kcal.map(v => v == null)}
            series={[{ key: 'kcal', label: 'kcal', color: 'var(--o)', values: kcal, kind: 'bar', opacity: 0.75, fmt: v => `${Math.round(v)} kcal` }]} />
        </Panel>
      </Row>

      <Row id="dash-status" title="Status">
        <Panel title={`Wartet auf dich · ${d.waiting.length}`} w={4}>
          {d.waiting.length === 0 && <span className="text-sm text-tx3">Nichts offen.</span>}
          {d.waiting.map((w, i) => (
            <div key={i} className={`border-l-2 pl-2 py-0.5 flex flex-col gap-0.5`} style={{ borderColor: `var(--${w.tone})` }}>
              <div className="text-[13px] text-tx">{w.title}</div>
              <div className="text-xs text-tx3">{w.text}</div>
              {w.action && <button type="button" className="btn2 self-start min-h-7! text-xs! mt-0.5" onClick={() => ask(w.action!)}>{w.actionLabel ?? 'Los'}</button>}
            </div>
          ))}
        </Panel>
        <Panel title="Watch-Items" w={5} info={d.statusUpdated ? `STATUS.md · ${d.statusUpdated}` : undefined} href="/season">
          {d.watch.length ? <ul className="flex flex-col gap-1.5">{d.watch.map((w, i) => <li key={i}><Md text={w} className="text-[12px]! [&_p]:mb-0!" /></li>)}</ul> : <Empty>Keine Watch-Items.</Empty>}
        </Panel>
        <Panel title="Letzte Einheit · Saison" w={3}>
          {d.lastSession ? (
            <a href={`/workouts/${d.lastSession.id}`} className="hv rounded-[3px] -mx-1 px-1 py-1 block">
              <div className="text-xs" style={{ color: sportStyle(d.lastSession.kind).color }}>{sportStyle(d.lastSession.kind).label} · {fmt.day(d.lastSession.day)}</div>
              <div className="num text-2xl">{fmt.dur(d.lastSession.min)}{d.lastSession.km ? <span className="text-sm text-tx3"> · {fmt.km(d.lastSession.km)} km</span> : null}</div>
              <div className="text-xs text-tx3">{d.lastSession.rating ? `Feedback ${d.lastSession.rating}` : 'kein Feedback'}{d.lastSession.avgHr ? ` · Ø ${d.lastSession.avgHr} bpm` : ''}</div>
            </a>
          ) : <Empty>Keine Aktivität.</Empty>}
          <div className="border-t border-ln pt-2 text-[13px]">
            {d.race ? <><span className="num text-xl">{d.race.daysToGo} T</span> bis {d.race.name}</> : <span className="text-tx2">Kein aktives Zielrennen</span>}
            {d.phase && <div className="text-xs text-tx3">{d.phase.phase} · LR {d.phase.longRun}</div>}
            {d.injuries.map(i => <Chip key={i.title} tone="r" className="mt-1">{i.title}</Chip>)}
          </div>
        </Panel>
      </Row>
    </div>
  );
}
