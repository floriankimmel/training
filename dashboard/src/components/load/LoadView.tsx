// Fitness & Belastung (/load): PMC, ACWR, this week vs usual, weekly load history, plan gate, long-run progression.
// Payload: `python -m training view load --range … --sport …` (training/views/load.py). Presentation only.
import { Row, Panel, Stat, Gauge } from '../kit/Panel';
import { TimeChart } from '../kit/TimeSeries';
import { Chip, Empty, fmt, sportStyle, toneText, toneVar, type Tone } from '../ui';
import { AskButton, BarChart, LineChart, UsualMeter } from './charts';

type K3 = 'run' | 'bike' | 'other';
type K4 = 'run' | 'bike' | 'strength' | 'other';

export interface LoadWeek {
  monday: string; week: number; year: number; current: boolean;
  trimp: Record<K3, number>; minutes: Record<K4, number>;
  km: number; hm: number; longRunMin: number | null;
  monotony: number | null; strain: number | null; acwr: number | null;
  zones: Record<string, number>; polar: Polar; noRun: boolean; injuries: string[];
}
export interface Polar { easy: number | null; mid: number | null; hard: number | null; secs: number; }
export interface WeekMetric { key: 'time' | 'trimp' | 'km' | 'hm'; label: string; unit: string; value: number; usual: number; usualByToday: number; pct: number | null; }
export interface SportNow { kind: K4; n: number; min: number; km: number; usualN: number; usualMin: number; }
export interface GateCheck { level: 'PASS' | 'WARN' | 'FAIL'; text: string; }
export interface PlanGate {
  year: number; week: number; plannedRun: number; plannedBike: number; verdict: 'PASS' | 'WARN' | 'FAIL' | null;
  checks: GateCheck[]; baselineRun: number | null; capRun: number | null; acwr: number | null; projectedTrimp: number | null;
  chronic: number | null; acwrCap: number; current: boolean;
}
export interface ProgRow {
  week: number; year: number; phase: string; targetMin: number | null; targetVert: number | null;
  actualMin: number | null; actualKm: number | null; actualHm: number | null; actualVert: number | null; past: boolean;
}
export interface Pmc { day: string; trimp: number; ctl: number; atl: number; form: number; }
export interface LoadData {
  today: string; weeks: number;
  range: { key: string | null; days: number; start: string; end: string };
  sport: 'all' | K4;
  pmc: Pmc[];
  fitness: { ctl: number | null; atl: number | null; form: number | null; ctlDelta7: number | null };
  headline: {
    acwr: number | null; acute: number; chronic: number; monotony: number | null; strain: number | null;
    monotonyHigh: number; sweet: [number, number]; spike: number; restHr: number; hrMax: number | null;
    state: { key: string; label: string; tone: Tone; text: string };
  };
  weekVsUsual: { days: number; usualWeeks: number; metrics: WeekMetric[]; perSport: SportNow[] };
  history: LoadWeek[];
  zones: { name: string; label: string; lo: number; hi: number }[];
  zoneNames: string[];
  polarisation: { range: Polar; last4: Polar; targetEasy: number; bands: Record<'easy' | 'mid' | 'hard', string[]> };
  plangate: PlanGate[];
  progression: { source: string; rows: ProgRow[] } | null;
  activeInjuries: string[];
}

const KIND_TRIMP = [
  { key: 'run', label: 'Lauf', color: 'var(--run)' },
  { key: 'bike', label: 'Rad', color: 'var(--bike)' },
  { key: 'other', label: 'Sonstiges', color: 'var(--v)' },
];
const KIND_MIN = [
  { key: 'run', label: 'Lauf', color: 'var(--run)' },
  { key: 'bike', label: 'Rad', color: 'var(--bike)' },
  { key: 'strength', label: 'Kraft', color: 'var(--strength)' },
  { key: 'other', label: 'Sonstiges', color: 'var(--v)' },
];
// ?sport= → TRIMP kind (mirrors training/views/load.py SPORT_TRIMP: Kraft has TRIMP only as "Sonstiges")
const SPORT_TRIMP: Record<string, string> = { run: 'run', bike: 'bike', strength: 'other', other: 'other' };
const SPORT_LABEL: Record<string, string> = { run: 'Lauf', bike: 'Rad', strength: 'Kraft', other: 'Sonstige' };
const GATE_TONE: Record<string, Tone> = { PASS: 'g', WARN: 'y', FAIL: 'r' };
const n1 = (v: number | null | undefined) => fmt.num(v, 1);
const n2 = (v: number | null | undefined) => fmt.num(v, 2);
const formTone = (f: number | null): Tone => (f == null ? 'n' : f > 5 ? 'g' : f < -20 ? 'r' : f < -10 ? 'y' : 'b');

function metricValue(m: WeekMetric, v: number): string {
  if (m.key === 'time') return fmt.dur(v);
  if (m.key === 'km') return fmt.km(v);
  return fmt.int(v);
}

function paceVerdict(m: WeekMetric): { tone: Tone; text: string } {
  if (m.usualByToday < 0.5) return { tone: 'n', text: 'keine übliche Basis' };
  const p = m.pct ?? 0;
  const by = metricValue(m, m.usualByToday);
  if (p > 30) return { tone: 'o', text: `deutlich über üblichem Tempo (+${Math.round(p)} %, üblich bis heute: ${by})` };
  if (p > 10) return { tone: 'b', text: `vor üblichem Tempo (+${Math.round(p)} %, üblich bis heute: ${by})` };
  if (p < -10) return { tone: 'y', text: `hinter üblichem Tempo (${Math.round(p)} %, üblich bis heute: ${by})` };
  return { tone: 'g', text: `im üblichen Tempo (üblich bis heute: ${by})` };
}

export default function LoadView({ data }: { data: LoadData }) {
  const h = data.headline;
  const hist = data.history;
  const labels = hist.map(w => (w.current ? 'diese' : fmt.short(w.monday)));
  const cur = hist.findIndex(w => w.current);
  const markers = hist.map(w => (w.noRun && w.injuries.length ? '✚' : null));
  const avg = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0);
  const full = hist.filter(w => !w.current);
  const minTotal = (w: LoadWeek) => w.minutes.run + w.minutes.bike + w.minutes.strength + w.minutes.other;
  const weekTitle = (w: LoadWeek) => `KW ${w.week} · ab ${fmt.day(w.monday, false)}`;
  const sport = data.sport ?? 'all';
  const filtered = sport !== 'all';
  const trimpSeries = filtered ? KIND_TRIMP.filter(k => k.key === SPORT_TRIMP[sport]) : KIND_TRIMP;
  const minSeries = filtered ? KIND_MIN.filter(k => k.key === sport) : KIND_MIN;
  const trimpOf = (w: LoadWeek) => trimpSeries.reduce((a, k) => a + w.trimp[k.key as K3], 0);
  const minOf = (w: LoadWeek) => minSeries.reduce((a, k) => a + w.minutes[k.key as K4], 0);
  const avgMin = avg(full.map(filtered ? minOf : minTotal));
  const sportHint = filtered ? ` · nur ${SPORT_LABEL[sport]}` : '';
  const pmcDays = data.pmc.map(p => p.day);
  const acwrMax = Math.max(h.spike + 0.3, ...hist.map(w => w.acwr ?? 0));

  const injuryLine = (w: LoadWeek) => w.noRun
    ? <div className="mt-1 text-r">{w.injuries.length ? `kein Lauf: ${w.injuries.join('; ')}` : 'kein Lauf (kein Grund in injuries.md)'}</div>
    : null;

  return (
    <div className="flex flex-col gap-3">
      <Row id="load-pmc" title="Fitness & Form" hint={`${data.range.days} Tage${sportHint} · ${h.state.label}`}>
        <Panel w={12} title={`Performance Management${sportHint}`}
          info="Fitness (CTL) = 42-Tage exponentiell gewichtete TRIMP · Ermüdung (ATL) = 7 Tage · Form (TSB) = Fitness − Ermüdung vom Vortag · Balken rechts = TRIMP pro Tag (Banister, HF-Sekunden)"
          tools={<>
            {data.activeInjuries.map(t => <Chip key={t} tone="r">✚ {t}</Chip>)}
            <AskButton message={`Belastung: ACWR ${h.acwr == null ? 'n/a' : h.acwr.toFixed(2)}, akut ${Math.round(h.acute)}, chronisch ${Math.round(h.chronic)}/Wo, Monotonie ${h.monotony?.toFixed(2) ?? 'n/a'}, Fitness ${data.fitness.ctl ?? 'n/a'}, Form ${data.fitness.form ?? 'n/a'}. Wie soll ich die nächste Woche dosieren?`} />
          </>}>
          {data.pmc.length ? (
            <TimeChart days={pmcDays} height={280} markDay={data.today}
              series={[
                { key: 'trimp', label: 'TRIMP', color: 'var(--tx3)', values: data.pmc.map(p => p.trimp || null), kind: 'bar', axis: 'right', opacity: 0.45 },
                { key: 'form', label: 'Form', color: 'var(--form)', values: data.pmc.map(p => p.form), kind: 'bar', opacity: 0.55 },
                { key: 'ctl', label: 'Fitness', color: 'var(--ctl)', values: data.pmc.map(p => p.ctl), width: 2.5 },
                { key: 'atl', label: 'Ermüdung', color: 'var(--atl)', values: data.pmc.map(p => p.atl), width: 1.5 },
              ]} />
          ) : <Empty>Keine TRIMP-Daten (Datenbank oder zones.md fehlt).</Empty>}
        </Panel>

        <Stat w={2} sm={3} title="Fitness (CTL)" value={fmt.num(data.fitness.ctl)} tone="b" spark={data.pmc.map(p => p.ctl)}
          delta={data.fitness.ctlDelta7 == null ? undefined : `${fmt.signed(data.fitness.ctlDelta7)} /7T`} sub={`42-Tage-Last${sportHint}`}
          info="Fitness = 42 Tage exponentiell gewichtete TRIMP (GLOSSARY: PMC)" />
        <Stat w={2} sm={3} title="Ermüdung (ATL)" value={fmt.num(data.fitness.atl)} tone="n" spark={data.pmc.map(p => p.atl)}
          sub="7-Tage-Last" info="Ermüdung = 7 Tage exponentiell gewichtete TRIMP" />
        <Stat w={2} sm={3} title="Form (TSB)" value={fmt.signed(data.fitness.form)} tone={formTone(data.fitness.form)} spark={data.pmc.map(p => p.form)}
          sub="> 0 frisch · < −20 sehr müde" info="Form = Fitness − Ermüdung" />
        <Panel w={2} sm={3} title="ACWR" info={`akut 7 T / chronisch 28 T (Ø/Wo) · Sweet Spot ${n1(h.sweet[0])}–${n1(h.sweet[1])} · > ${n1(h.spike)} Spike · immer alle Sportarten`}>
          <Gauge value={h.acwr} min={0} max={2} label={`akut ${fmt.int(h.acute)} · chronisch ${fmt.int(h.chronic)}/Wo`}
            bands={[{ to: h.sweet[0], tone: 'b' }, { to: h.sweet[1], tone: 'g' }, { to: h.spike, tone: 'y' }, { to: 2, tone: 'r' }]} />
          <div className="flex justify-center"><Chip tone={h.state.tone}>{h.state.label}</Chip></div>
        </Panel>
        <Stat w={2} sm={3} title="Monotonie" value={n2(h.monotony)} tone={h.monotony != null && h.monotony > h.monotonyHigh ? 'r' : 'n'}
          spark={hist.map(w => w.monotony)} sub={`> ${n1(h.monotonyHigh)} = alle Tage gleich`}
          info="Foster: Ø Tages-TRIMP / SD über 7 Tage (Ruhetage = 0) · alle Sportarten" />
        <Stat w={2} sm={3} title="Strain" value={fmt.int(h.strain)} tone="n" spark={hist.map(w => w.strain)} sub="Woche × Monotonie"
          info="Foster: Wochen-TRIMP × Monotonie · alle Sportarten" />
        <Panel w={12} title="Zustand" info="ACWR-Schwellen aus training/report.py">
          <div className={`text-[13px] ${toneText(h.state.tone)}`}>{h.state.text}</div>
        </Panel>
      </Row>

      <Row id="load-week" title="Diese Woche vs. üblich" hint={`${data.weekVsUsual.days} von 7 Tagen · üblich = Ø der ${data.weekVsUsual.usualWeeks} Wochen davor`}>
        <Panel w={8} title="Woche bis heute" info="Balken = diese Woche · Strich = übliche ganze Woche · gestrichelt = üblich bis heute (gleicher Wochentag in den Vorwochen)">
          <div className="overflow-x-auto">
            <table className="w-full text-[13px]">
              <thead><tr className="lbl text-left"><th className="py-1 pr-3 font-medium">Metrik</th><th className="pr-3 text-right font-medium">Woche</th><th className="pr-3 w-[38%] font-medium" /><th className="pr-3 text-right font-medium">üblich</th><th className="font-medium">Tempo</th></tr></thead>
              <tbody>
                {data.weekVsUsual.metrics.map(m => {
                  const v = paceVerdict(m);
                  return (
                    <tr key={m.key} className="border-t border-ln">
                      <td className="py-1.5 pr-3 text-tx2 whitespace-nowrap">{m.label}</td>
                      <td className="pr-3 text-right num text-tx whitespace-nowrap">{metricValue(m, m.value)}{m.unit && m.key !== 'time' ? <span className="text-tx3 text-[11px]"> {m.unit}</span> : null}</td>
                      <td className="pr-3 min-w-[120px]"><UsualMeter value={m.value} usual={m.usual} byToday={m.usualByToday} tone={toneVar(v.tone === 'n' ? 'b' : v.tone)} /></td>
                      <td className="pr-3 text-right num text-tx2 whitespace-nowrap">{metricValue(m, m.usual)}</td>
                      <td className={`text-xs ${toneText(v.tone)} min-w-[180px]`}>{v.text}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Panel>
        <Panel w={4} title={`Nach Sportart${sportHint}`} info={`Einheiten und Zeit diese Woche · üblich = Ø der letzten ${data.weekVsUsual.usualWeeks} Wochen`}>
          {data.weekVsUsual.perSport.filter(s => !filtered || s.kind === sport).length === 0 ? <Empty>Keine Aktivität.</Empty> : (
            <table className="w-full text-[13px]">
              <thead><tr className="lbl text-left"><th className="py-1 font-medium">Sport</th><th className="text-right font-medium">Woche</th><th className="text-right font-medium">üblich</th></tr></thead>
              <tbody>
                {data.weekVsUsual.perSport.filter(s => !filtered || s.kind === sport).map(s => {
                  const st = sportStyle(s.kind === 'other' ? 'other' : s.kind);
                  return (
                    <tr key={s.kind} className="border-t border-ln">
                      <td className="py-1.5"><span className="inline-flex items-center gap-1.5"><span className="w-1 h-4 rounded-sm" style={{ background: s.kind === 'other' ? 'var(--v)' : st.color }} />{s.kind === 'other' ? 'Sonstiges' : st.label}</span></td>
                      <td className="text-right num text-tx">{s.n}× {fmt.dur(s.min)}{s.km ? <span className="text-tx3"> · {fmt.km(s.km)} km</span> : null}</td>
                      <td className="text-right num text-tx3">{n1(s.usualN)}× {fmt.dur(s.usualMin)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </Panel>
      </Row>

      <Row id="load-weekly" title="Wochenverlauf" hint={`${data.weeks} Wochen${sportHint} · ✚ = Woche ohne Lauf (injuries.md)`}>
        <Panel w={6} title={`Last nach Sportart · TRIMP${sportHint}`} info="Banister-TRIMP aus HF-Sekunden pro Woche · Linie = chronische Last (Ø/Wo der letzten 28 Tage, alle Sportarten) · ✚ = Woche ohne Lauf mit Grund in injuries.md">
          <BarChart labels={labels} series={trimpSeries} data={hist.map(w => w.trimp)} highlight={cur} markers={markers}
            refLine={{ value: h.chronic, label: `chronisch ${fmt.int(h.chronic)}/Wo` }}
            tooltip={i => {
              const w = hist[i];
              return (<>
                <div className="font-semibold text-tx">{weekTitle(w)}</div>
                {trimpSeries.map(s => <div key={s.key} className="flex justify-between"><span>{s.label}</span><span className="num text-tx">{fmt.int(w.trimp[s.key as K3])}</span></div>)}
                {trimpSeries.length > 1 && <div className="flex justify-between border-t border-ln mt-1 pt-1"><span>Summe</span><span className="num text-tx">{fmt.int(trimpOf(w))}</span></div>}
                <div className="flex justify-between"><span>ACWR (Wochenende)</span><span className="num">{n2(w.acwr)}</span></div>
                <div className="flex justify-between"><span>Monotonie / Strain</span><span className="num">{n1(w.monotony)} / {fmt.int(w.strain)}</span></div>
                {injuryLine(w)}
              </>);
            }} />
        </Panel>
        <Panel w={6} title={`Trainingszeit nach Art${sportHint}`} info={`alle Aktivitäten (auch ohne HF) · Ø ${fmt.dur(avgMin)} pro Woche (volle Wochen)`}>
          <BarChart labels={labels} series={minSeries} data={hist.map(w => w.minutes)} highlight={cur} markers={markers} yFmt={fmt.dur}
            refLine={{ value: avgMin, label: `Ø ${fmt.dur(avgMin)}` }} />
        </Panel>
        <Panel w={6} title="Lauf-Kilometer" info={`Ø ${fmt.km(avg(full.map(w => w.km)))} km/Wo (volle Wochen) · Tooltip: längster Lauf`}>
          <BarChart labels={labels} series={[{ key: 'km', label: 'km', color: 'var(--run)' }]} data={hist.map(w => ({ km: w.km }))}
            highlight={cur} height={190} yFmt={v => fmt.km(v, 0)} refLine={{ value: avg(full.map(w => w.km)), label: 'Ø' }}
            tooltip={i => (<>
              <div className="font-semibold text-tx">{weekTitle(hist[i])}</div>
              <div className="flex justify-between"><span>Distanz</span><span className="num text-tx">{fmt.km(hist[i].km)} km</span></div>
              <div className="flex justify-between"><span>Längster Lauf</span><span className="num">{fmt.dur(hist[i].longRunMin)}</span></div>
              {injuryLine(hist[i])}
            </>)} />
        </Panel>
        <Panel w={6} title="Lauf-Höhenmeter" info={`Ø ${fmt.int(avg(full.map(w => w.hm)))} hm/Wo (volle Wochen)`}>
          <BarChart labels={labels} series={[{ key: 'hm', label: 'hm', color: 'var(--g)' }]} data={hist.map(w => ({ hm: w.hm }))}
            highlight={cur} height={190} refLine={{ value: avg(full.map(w => w.hm)), label: 'Ø' }} />
        </Panel>
        <Panel w={6} title="ACWR-Verlauf" info={`ACWR am Wochenende (bzw. heute) · akut 7 T / chronisch 28 T · Sweet Spot ${n1(h.sweet[0])}–${n1(h.sweet[1])}, > ${n1(h.spike)} Spike · alle Sportarten`}>
          <LineChart labels={labels} highlight={cur} height={200} yFmt={n2} yMin={0} yMax={acwrMax}
            bands={[{ from: h.sweet[0], to: h.sweet[1], color: 'var(--gt)', label: 'Sweet Spot' }, { from: h.spike, to: acwrMax, color: 'var(--rt)' }]}
            refLines={[{ value: h.spike, label: 'Spike', color: 'var(--r)' }]}
            series={[{ label: 'ACWR', color: 'var(--tx)', values: hist.map(w => w.acwr) }]} />
        </Panel>
        <Panel w={6} title="Monotonie & Strain" info={`Foster · Monotonie > ${n1(h.monotonyHigh)} = lockere Tage zu hart / kein Ruhetag · Strain = Wochen-TRIMP × Monotonie`}>
          <LineChart labels={labels} highlight={cur} height={120} yFmt={n1} yMin={0} legend={false}
            refLines={[{ value: h.monotonyHigh, label: `${n1(h.monotonyHigh)} hoch`, color: 'var(--r)' }]}
            series={[{ label: 'Monotonie', color: 'var(--v)', values: hist.map(w => w.monotony) }]} />
          <BarChart labels={labels} highlight={cur} height={100} series={[{ key: 'strain', label: 'Strain', color: 'var(--o)' }]}
            data={hist.map(w => ({ strain: w.strain ?? 0 }))} />
        </Panel>
      </Row>

      <ZoneRow data={data} labels={labels} cur={cur} />

      <Row id="load-plan" title="Plan-Gate & Progression" hint="geplante Laufminuten ≤ +10 % vs. letzte normale Woche · projiziertes ACWR ≤ Cap">
        <PlanGatePanels gates={data.plangate} w={data.plangate.length === 1 && data.progression ? 4 : 6} />
        {data.progression && <ProgressionPanels prog={data.progression} w={data.plangate.length === 1 ? 4 : 6} />}
      </Row>
    </div>
  );
}

function ZoneRow({ data, labels, cur }: { data: LoadData; labels: string[]; cur: number }) {
  const hist = data.history;
  const zs = data.zones.map(z => ({ key: z.name, label: `${z.name === 'Z0' ? 'Erholung' : z.name} ${z.lo ? z.lo : '<'}${z.hi < 250 ? `–${z.hi}` : '+'}`, color: `var(--${z.name.toLowerCase()})` }));
  const p = data.polarisation;
  const bandRow = (label: string, pol: Polar) => (
    <div className="flex flex-col gap-1">
      <div className="flex justify-between text-xs text-tx2"><span>{label}</span><span className="num">{fmt.dur(pol.secs / 60)} Lauf mit HF</span></div>
      <div className="flex h-3.5 rounded-[2px] overflow-hidden bg-s3">
        {(['easy', 'mid', 'hard'] as const).map(b => pol[b] ? (
          <div key={b} style={{ width: `${pol[b]}%`, background: b === 'easy' ? 'var(--z1)' : b === 'mid' ? 'var(--z3)' : 'var(--z5)' }}
            title={`${b === 'easy' ? 'locker' : b === 'mid' ? 'mittel' : 'hart'} ${n1(pol[b])} %`} />
        ) : null)}
      </div>
      <div className="flex gap-4 text-xs">
        <span className="text-z1">locker <b className="num">{pol.easy == null ? '–' : `${Math.round(pol.easy)} %`}</b></span>
        <span className="text-z3">mittel <b className="num">{pol.mid == null ? '–' : `${Math.round(pol.mid)} %`}</b></span>
        <span className="text-z5">hart <b className="num">{pol.hard == null ? '–' : `${Math.round(pol.hard)} %`}</b></span>
      </div>
    </div>
  );
  const easyOk = p.last4.easy != null && p.last4.easy >= p.targetEasy;
  return (
    <Row id="load-zones" title="Intensität · Lauf" hint={`${data.weeks} Wochen · Zonen aus zones.md`}>
      <Panel w={7} title="Zeit in Zonen · Lauf" info="Anteil HF-Sekunden je Zone (zones.md) pro Woche, nur Läufe">
        {zs.length ? (
          <BarChart labels={labels} highlight={cur} percent height={220} yFmt={v => `${Math.round(v)}%`} series={zs}
            data={hist.map(w => w.zones)}
            tooltip={i => {
              const w = hist[i];
              const tot = Object.values(w.zones).reduce((a, b) => a + b, 0);
              return (<>
                <div className="font-semibold text-tx">KW {w.week}</div>
                {zs.map(z => (
                  <div key={z.key} className="flex justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5"><span className="w-2 h-2 rounded-sm" style={{ background: z.color }} />{z.label}</span>
                    <span className="num text-tx">{fmt.dur((w.zones[z.key] ?? 0) / 60)} · {tot ? Math.round(((w.zones[z.key] ?? 0) / tot) * 100) : 0}%</span>
                  </div>
                ))}
                {!tot && <div>kein Lauf mit HF</div>}
              </>);
            }} />
        ) : <Empty>zones.md fehlt.</Empty>}
      </Panel>
      <Panel w={5} title="Polarisation" info={`locker ≤ Z1 · mittel Z2–Z3 · hart ≥ Z4 · Ziel ≥ ${p.targetEasy} % locker (80/20)`}>
        {bandRow('Letzte 4 Wochen', p.last4)}
        {bandRow(`${data.weeks} Wochen`, p.range)}
        <div className={`text-[13px] ${p.last4.easy == null ? 'text-tx3' : easyOk ? 'text-g' : 'text-y'}`}>
          {p.last4.easy == null ? 'Keine Lauf-HF-Daten.' : easyOk
            ? `${Math.round(p.last4.easy)} % locker — Basis sauber polarisiert.`
            : `Nur ${Math.round(p.last4.easy)} % locker — lockere Läufe zu oft in Z2+ (Ziel ≥ ${p.targetEasy} %).`}
        </div>
        <LineChart labels={labels} highlight={cur} height={120} yMin={0} yMax={100} yFmt={v => `${Math.round(v)}%`} legend={false}
          refLines={[{ value: p.targetEasy, label: `${p.targetEasy} %`, color: 'var(--g)' }]}
          series={[{ label: 'locker %', color: 'var(--z1)', values: hist.map(w => w.polar.easy) }]} />
      </Panel>
    </Row>
  );
}

function PlanGatePanels({ gates, w }: { gates: PlanGate[]; w: number }) {
  if (gates.length === 0) {
    return <Panel w={12} title="Plan-Gate"><Empty>Kein Plan für diese oder nächste Woche (trainings/week-*.md).</Empty></Panel>;
  }
  return (
    <>
      {gates.map(g => (
        <Panel key={`${g.year}-${g.week}`} w={w} title={`Plan-Gate · KW ${g.week} ${g.current ? '· diese Woche' : '· nächste Woche'}`}
          info="training/plangate.py: geplante Laufminuten ≤ Basis (letzte normale Woche) + 10 % · projiziertes ACWR ≤ Cap · exit FAIL blockiert den Plan"
          tools={g.verdict ? <Chip tone={GATE_TONE[g.verdict]}>{g.verdict}</Chip> : undefined}>
          <div>
            <div className="flex justify-between text-xs text-tx2 mb-1">
              <span>Lauf geplant <b className="num text-tx text-sm">{fmt.dur(g.plannedRun)}</b></span>
              <span>Cap {fmt.dur(g.capRun)} · Basis {fmt.dur(g.baselineRun)}</span>
            </div>
            {g.capRun != null && <UsualMeter value={g.plannedRun} usual={g.capRun} byToday={g.baselineRun}
              tone={g.plannedRun > g.capRun + 0.5 ? 'var(--r)' : 'var(--g)'} />}
          </div>
          <div>
            <div className="flex justify-between text-xs text-tx2 mb-1">
              <span>ACWR projiziert <b className="num text-tx text-sm">{n2(g.acwr)}</b></span>
              <span>Cap {n1(g.acwrCap)} · ~{fmt.int(g.projectedTrimp)} TRIMP{g.chronic != null ? ` · chronisch ${fmt.int(g.chronic)}` : ''}</span>
            </div>
            {g.acwr != null && <UsualMeter value={g.acwr} usual={g.acwrCap} tone={g.acwr > g.acwrCap ? 'var(--r)' : 'var(--g)'} />}
          </div>
          {g.plannedBike > 0 && <div className="text-xs text-tx3">Rad geplant {fmt.dur(g.plannedBike)}</div>}
          <ul className="flex flex-col gap-1 text-xs">
            {g.checks.map((c, i) => <li key={i} className={toneText(GATE_TONE[c.level])}><b>{c.level}</b> <span className="text-tx2">{c.text}</span></li>)}
          </ul>
        </Panel>
      ))}
    </>
  );
}

function ProgressionPanels({ prog, w }: { prog: { source: string; rows: ProgRow[] }; w: number }) {
  const r = prog.rows;
  const labels = r.map(x => `W${x.week}`);
  return (
    <>
      <Panel w={w} title="Long-Run-Progression" info={`Ziel aus ${prog.source} vs. längster Lauf der Woche`}>
        <LineChart labels={labels} height={200} yMin={0} yFmt={fmt.dur}
          series={[
            { label: 'Ziel Long Run', color: 'var(--tx3)', dashed: true, values: r.map(x => x.targetMin) },
            { label: 'Längster Lauf', color: 'var(--run)', values: r.map(x => (x.past ? x.actualMin ?? 0 : null)) },
          ]} />
      </Panel>
      <Panel w={w} title="Wochen-Höhenmeter-Progression" info={`Ziel aus ${prog.source} vs. Lauf-hm der Woche`}>
        <LineChart labels={labels} height={200} yMin={0}
          series={[
            { label: 'Ziel Wochen-hm', color: 'var(--tx3)', dashed: true, values: r.map(x => x.targetVert) },
            { label: 'Lauf-hm Woche', color: 'var(--g)', values: r.map(x => (x.past ? x.actualVert ?? 0 : null)) },
          ]} />
      </Panel>
      <Panel w={12} title="Progression · Tabelle" info="Ist grün ab 90 % des Long-Run-Ziels">
        <div className="overflow-x-auto">
          <table className="w-full text-[13px]">
            <thead><tr className="text-left lbl"><th className="py-1 pr-3 font-medium">Woche</th><th className="pr-3 font-medium">Phase</th><th className="pr-3 text-right font-medium">Ziel</th><th className="pr-3 text-right font-medium">Ist</th><th className="pr-3 text-right font-medium">km / hm</th><th className="text-right font-medium">Wochen-hm Ziel / Ist</th></tr></thead>
            <tbody>
              {r.map(x => {
                const hit = x.actualMin != null && x.targetMin != null && x.actualMin >= x.targetMin * 0.9;
                return (
                  <tr key={x.week} className="border-t border-ln">
                    <td className="py-1 pr-3 num">W{x.week}</td>
                    <td className="pr-3 text-tx2">{x.phase}</td>
                    <td className="pr-3 text-right num">{fmt.dur(x.targetMin)}</td>
                    <td className={`pr-3 text-right num ${!x.past ? 'text-tx3' : hit ? 'text-g' : 'text-y'}`}>{x.past ? fmt.dur(x.actualMin) : '–'}</td>
                    <td className="pr-3 text-right num text-tx2">{x.actualKm != null ? `${fmt.km(x.actualKm)} / ${fmt.int(x.actualHm)}` : '–'}</td>
                    <td className="text-right num text-tx2">{fmt.int(x.targetVert)} / {x.past ? fmt.int(x.actualVert ?? 0) : '–'}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>
    </>
  );
}
