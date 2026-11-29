// Fortschritt (/progress): is the athlete getting fitter? Rows of panels over the global ?range=.
// Payload: `python -m training view progress --range …` (training/views/progress.py). Presentation only.
import { Row, Panel, Stat } from '../kit/Panel';
import { TimeChart, type TSeries } from '../kit/TimeSeries';
import { Chip, Empty, Md, fmt, toneText, type Tone } from '../ui';
import { AskButton, LineChart } from '../load/charts';

interface MonthVal { month: string; value: number | null; n?: number; }
interface PaceMonth { month: string; pace: number; secs: number; runs: number; }
interface Block { period: string; pace: number; secs: number; runs: number; noisy?: boolean; }
interface Table { headers: string[]; rows: string[][]; }
interface Decoupling { activityId: number; day: string; minutes: number; flat: boolean; ef1: number; ef2: number; pct: number; verdict: 'gekoppelt' | 'grenzwertig' | 'Drift'; }
interface Prediction { file: string; year: number; week: number; race: string | null; raceDate: string | null; title: string; text: string | null; }

export interface ProgressData {
  today: string; months: number; since: string; range: { key: string | null; days: number };
  zones: { name: string; label: string; lo: number; hi: number }[];
  aerobicZone: string;
  insights: {
    efficiency: MonthVal[]; ef: MonthVal[]; rhr: MonthVal[]; hrv: MonthVal[];
    verdict: { level: 'up' | 'flat' | 'down'; effDeltaPct: number | null; text: string };
  } | null;
  blocks: Block[];
  zoneTrend: Record<string, PaceMonth[]>;
  zoneCompare: { zone: string; lo: number; hi: number; recent: Block | null; past: Block | null; deltaSec: number | null }[];
  schwelle: { label: string; rows: { period: string; value: string; month: string | null }[]; note: string; staleMonths: number } | null;
  benchmarks: Record<string, Table[]>;
  decoupling: { runs: Decoupling[]; goodPct: number; highPct: number; minMinutes: number; days: number; error?: string };
  feldtest: { year: number; week: number; inWindow: boolean; met: number | null; checks: { name: string; ok: boolean | null; detail: string }[]; error?: string } | null;
  predictions: Prediction[];
}

const MONTHS = ['Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez'];
const VERDICT_TONE: Record<string, Tone> = { up: 'g', flat: 'b', down: 'y' };
const DEC_TONE: Record<string, Tone> = { gekoppelt: 'g', grenzwertig: 'y', Drift: 'r' };
const zoneColor = (z: string) => `var(--${z.toLowerCase()})`;
const monthLabel = (ym: string) => { const [y, m] = ym.split('-'); return `${MONTHS[+m - 1]} ${y.slice(2)}`; };
const pace = (p: number | null | undefined) => fmt.pace(p);
const parsePace = (s: string) => { const m = s.match(/(\d+):(\d{2})/); return m ? +m[1] + +m[2] / 60 : null; };
const blockLabel = (period: string) => { const [a, b] = period.split('..'); return `${fmt.short(a)}–${fmt.short(b)}`; };

/** Monthly lines have gaps (months without data): add a dot per value so isolated months stay visible. */
const withDots = (ss: TSeries[]): TSeries[] => [
  ...ss,
  ...ss.filter(x => !x.kind || x.kind === 'line').map(x => ({ ...x, key: `${x.key}-dot`, kind: 'dots' as const, opacity: 1, hideInLegend: true, hideInTooltip: true })),
];

/** "YYYY-MM" for each month from (today − months) to today. */
function monthAxis(today: string, months: number): string[] {
  const [y, m] = today.split('-').map(Number);
  const out: string[] = [];
  for (let k = months; k >= 0; k--) {
    const t = y * 12 + (m - 1) - k;
    out.push(`${Math.floor(t / 12)}-${String((t % 12) + 1).padStart(2, '0')}`);
  }
  return out;
}

function Delta({ sec }: { sec: number | null }) {
  if (sec == null) return <span className="text-tx3">–</span>;
  const tone: Tone = sec < -3 ? 'g' : sec > 3 ? 'y' : 'n';
  return <span className={`num ${toneText(tone)}`}>{sec < 0 ? '−' : '+'}{Math.abs(Math.round(sec))} s/km</span>;
}

export default function ProgressView({ data, qs = '' }: { data: ProgressData; qs?: string }) {
  const ins = data.insights;
  const axis = monthAxis(data.today, data.months);
  const mdays = axis.map(a => `${a}-01`);            // monthly series on the day axis: month start
  const byMonth = (xs: MonthVal[] | undefined) => {
    const m = new Map((xs ?? []).map(x => [x.month.slice(0, 7), x.value]));
    return axis.map(a => m.get(a) ?? null);
  };
  const effSpeed = byMonth(ins?.efficiency);
  const effPace = effSpeed.map(v => (v ? 60 / v : null));
  const effN = (() => { const m = new Map((ins?.efficiency ?? []).map(x => [x.month.slice(0, 7), x.n ?? null])); return axis.map(a => m.get(a) ?? null); })();
  const lastBlock = data.blocks[data.blocks.length - 1];
  const lastOf = (xs: MonthVal[] | undefined) => [...(xs ?? [])].reverse().find(x => x.value != null);
  const rhr = lastOf(ins?.rhr), hrv = lastOf(ins?.hrv), ef = lastOf(ins?.ef);
  const sw = data.schwelle;
  const swLast = sw?.rows[sw.rows.length - 1];
  const v = ins?.verdict;
  const compareZones = data.zoneCompare.map(z => z.zone);
  const ml = (m: MonthVal | undefined) => (m ? monthLabel(m.month.slice(0, 7)) : undefined);

  return (
    <div className="flex flex-col gap-3">
      <Row id="prog-stats" title="Überblick" hint={`${data.months} Monate${v ? ` · ${v.text}` : ''}`}>
        <Stat w={2} sm={3} title="Trend" bg tone={v ? VERDICT_TONE[v.level] : 'n'}
          value={v ? (v.level === 'up' ? 'Fitter' : v.level === 'down' ? 'Unter Ø' : 'Stabil') : '–'}
          sub={v ? (v.effDeltaPct != null ? `Effizienz ${fmt.signed(v.effDeltaPct)} % vs. Ø Vormonate` : v.text) : 'Keine Datenbank.'}
          info={`training/insights.py: Aerobe Effizienz (Speed in ${data.aerobicZone}) letzter Monat vs. Ø der Vormonate`} />
        <Stat w={2} sm={3} title={`Pace in ${data.aerobicZone}`} value={pace(lastBlock?.pace)} unit="/km"
          spark={data.blocks.map(b => -b.pace)} tone="n" sub={lastBlock ? `28-T-Block bis ${fmt.short(lastBlock.period.split('..')[1])}` : 'letzter 28-T-Block'}
          info="Median-Pace flacher Läufe, solange die HF in der Zone liegt (training/pace.py) · Sparkline: höher = schneller" />
        <Stat w={2} sm={3} title="Schwelle" value={swLast ? swLast.value.replace(' /km', '') : '–'} unit="/km" sub={swLast?.period}
          tone={sw && sw.staleMonths > 2 ? 'y' : 'n'} info="Letzter Schwellen-Wert aus benchmarks.md (gelb = älter als 2 Monate)" />
        <Stat w={2} sm={3} title="Ruhepuls" value={rhr?.value != null ? fmt.num(rhr.value, 0) : '–'} unit="bpm" sub={ml(rhr)}
          spark={byMonth(ins?.rhr)} tone="n" info="Monatsmittel daily_metrics · tiefer = besser erholt / fitter" />
        <Stat w={2} sm={3} title="HRV" value={hrv?.value != null ? fmt.num(hrv.value, 0) : '–'} unit="ms" sub={ml(hrv)}
          spark={byMonth(ins?.hrv)} tone="n" info="Nacht-Mittel, Monat · höher = besser" />
        <Stat w={2} sm={3} title="Efficiency Factor" value={ef?.value != null ? fmt.num(ef.value, 2) : '–'} sub={ml(ef)}
          spark={byMonth(ins?.ef)} tone="n" info="Speed/HF lockerer flacher Läufe (Z1–Z2), Monatsmittel · höher = besser" />
      </Row>

      <Row id="prog-eff" title="Aerobe Effizienz" hint={`Pace in Zone ${data.aerobicZone}, flache Läufe · schneller = fitter`}>
        <Panel w={8} title={`Pace in ${data.aerobicZone} · Monat`} info={`Pace in Zone ${data.aerobicZone} (zones.md), flache Läufe, Monatsmedian · Achse invertiert: oben = schneller`}
          tools={<AskButton message={`Form & Fortschritt: ${v?.text ?? ''} Pace in Z1 zuletzt ${pace(lastBlock?.pace)} /km. Was heißt das für die nächsten Wochen?`} />}>
          <TimeChart days={mdays} height={230} invertLeft yFmt={pace}
            series={withDots([
              { key: 'pace', label: `Pace ${data.aerobicZone} (/km)`, color: zoneColor(data.aerobicZone), values: effPace, width: 2.5 },
              { key: 'speed', label: 'Speed (km/h)', color: zoneColor(data.aerobicZone), values: effSpeed, kind: 'dots', opacity: 0, hideInLegend: true, fmt: x => fmt.num(x, 2), axis: 'right' },
              { key: 'n', label: 'Sekunden in Zone', color: 'var(--tx3)', values: effN, kind: 'dots', opacity: 0, hideInLegend: true, fmt: x => fmt.int(x), axis: 'right' },
            ])} yFmtRight={() => ''} />
        </Panel>
        <Panel w={4} title="28-Tage-Blöcke" info="wie Report Abschnitt 3 · Blöcke vergleichen, nicht Einzelläufe · ⚠ = weniger als 3 Läufe">
          {data.blocks.length === 0 ? <Empty>Keine flachen Läufe mit Zeit in {data.aerobicZone}.</Empty> : (
            <div className="overflow-x-auto">
              <table className="w-full text-[13px]">
                <thead><tr className="lbl text-left"><th className="py-1 font-medium">Block</th><th className="text-right font-medium">Pace</th><th className="text-right font-medium">Δ Vorblock</th><th className="text-right font-medium">Läufe</th></tr></thead>
                <tbody>
                  {[...data.blocks].reverse().map((b, i, arr) => {
                    const prev = arr[i + 1];
                    return (
                      <tr key={b.period} className="border-t border-ln">
                        <td className="py-1 num text-tx2 whitespace-nowrap">{blockLabel(b.period)}</td>
                        <td className="text-right num text-tx">{pace(b.pace)}</td>
                        <td className="text-right"><Delta sec={prev ? (b.pace - prev.pace) * 60 : null} /></td>
                        <td className={`text-right num ${b.noisy ? 'text-y' : 'text-tx2'}`} title={b.noisy ? '< 3 Läufe: verrauscht' : `${fmt.int(b.secs)} s in Zone`}>{b.runs}{b.noisy ? ' ⚠' : ''}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      </Row>

      <Row id="prog-zones" title="Pace in Zone" hint="Median-Pace flacher Läufe, solange die HF in der Zone liegt · tiefer = schneller">
        <Panel w={8} title="Pace je Zone · Monat" info="Monatsmedian je Zone (zones.md), flache Läufe, ≥ 300 s in Zone · Achse invertiert: oben = schneller">
          <TimeChart days={mdays} height={240} invertLeft yFmt={pace}
            series={withDots(compareZones.map(z => {
              const m = new Map((data.zoneTrend[z] ?? []).map(p => [p.month, p.pace]));
              const zz = data.zones.find(x => x.name === z);
              return { key: z, label: `${z}${zz ? ` ${zz.lo}–${zz.hi}` : ''}`, color: zoneColor(z), values: axis.map(a => m.get(a) ?? null), fmt: (x: number) => `${pace(x)} /km` };
            }))} />
        </Panel>
        <Panel w={4} title="Letzte 28 T vs. vor ~6 Monaten" info="28-Tage-Blöcke · ⚠ = weniger als 3 Läufe im Block · Δ negativ = schneller bei gleicher HF">
          <div className="overflow-x-auto">
            <table className="w-full text-[13px]">
              <thead><tr className="lbl text-left"><th className="py-1 pr-2 font-medium">Zone</th><th className="pr-2 text-right font-medium">Letzte 28 T</th><th className="pr-2 text-right font-medium">vor ~6 M</th><th className="text-right font-medium">Δ</th></tr></thead>
              <tbody>
                {data.zoneCompare.map(z => (
                  <tr key={z.zone} className="border-t border-ln">
                    <td className="py-1 pr-2 whitespace-nowrap"><span className="inline-flex items-center gap-1.5"><span className="w-1 h-4 rounded-sm" style={{ background: zoneColor(z.zone) }} />{z.zone} <span className="text-tx3 num text-[11px]">{z.lo}–{z.hi}</span></span></td>
                    <td className="pr-2 text-right num whitespace-nowrap" title={z.recent ? `${z.recent.runs} Läufe, ${fmt.int(z.recent.secs)} s` : ''}>{z.recent ? pace(z.recent.pace) : '–'}{z.recent && z.recent.runs < 3 ? <span className="text-y"> ⚠</span> : null}</td>
                    <td className="pr-2 text-right num text-tx2" title={z.past ? `${blockLabel(z.past.period)} · ${z.past.runs} Läufe` : ''}>{z.past ? pace(z.past.pace) : '–'}</td>
                    <td className="text-right whitespace-nowrap"><Delta sec={z.deltaSec} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      </Row>

      <Row id="prog-health" title="Effizienz & Erholung" hint="Monatsmittel">
        <Panel w={4} title="Efficiency Factor" info="Speed/HF lockerer flacher Läufe (Z1–Z2) · höher = besser">
          <TimeChart days={mdays} height={170} yFmt={x => fmt.num(x, 1)} legend={false}
            series={withDots([{ key: 'ef', label: 'EF', color: 'var(--c)', values: byMonth(ins?.ef), fmt: x => fmt.num(x, 2) }])} />
        </Panel>
        <Panel w={4} title="Ruhepuls" info="Monatsmittel · tiefer = besser erholt / fitter">
          <TimeChart days={mdays} height={170} legend={false}
            series={withDots([{ key: 'rhr', label: 'Ruhepuls', color: 'var(--r)', values: byMonth(ins?.rhr), fmt: x => `${fmt.num(x, 1)} bpm` }])} />
        </Panel>
        <Panel w={4} title="HRV" info="Nacht-Mittel, Monat · höher = besser">
          <TimeChart days={mdays} height={170} legend={false}
            series={withDots([{ key: 'hrv', label: 'HRV', color: 'var(--v)', values: byMonth(ins?.hrv), fmt: x => `${fmt.num(x, 1)} ms` }])} />
        </Panel>
      </Row>

      <Row id="prog-threshold" title="Schwelle & Feldtest">
        <SchwellePanel sw={data.schwelle} />
        <FeldtestPanel ft={data.feldtest} />
      </Row>

      <DecouplingRow dec={data.decoupling} today={data.today} qs={qs} />

      <Row id="prog-bench" title="Benchmarks & Prognosen" hint="benchmarks.md · race-predictions/">
        {Object.entries(data.benchmarks).map(([h, tables]) => tables.length > 0 && (
          <Panel key={h} w={12} title={h} info="aus benchmarks.md">
            {tables.map((t, k) => <MdTable key={k} t={t} />)}
          </Panel>
        ))}
        {Object.values(data.benchmarks).every(t => t.length === 0) && <Panel w={12} title="Benchmarks"><Empty>benchmarks.md fehlt oder hat keine Tabellen.</Empty></Panel>}
        <PredictionsPanel preds={data.predictions} />
      </Row>
    </div>
  );
}

function MdTable({ t }: { t: Table }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[13px]">
        <thead><tr className="lbl text-left">{t.headers.map((h, i) => <th key={i} className="py-1 pr-3 whitespace-nowrap font-medium">{h}</th>)}</tr></thead>
        <tbody>
          {t.rows.map((r, i) => (
            <tr key={i} className="border-t border-ln align-top">
              {r.map((c, j) => <td key={j} className={`py-1 pr-3 ${j === 0 ? 'num whitespace-nowrap text-tx2' : ''}`}><Md text={c} className="text-[13px]! [&_p]:m-0" /></td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SchwellePanel({ sw }: { sw: ProgressData['schwelle'] }) {
  if (!sw) return <Panel w={6} title="Schwelle"><Empty>Kein Schwellen-Trend in benchmarks.md.</Empty></Panel>;
  const vals = sw.rows.map(r => parsePace(r.value));
  return (
    <Panel w={6} title="Schwelle" info={`${sw.label} · aus benchmarks.md · Achse invertiert: oben = schneller`}
      tools={sw.staleMonths > 2 ? <Chip tone="y">vor {sw.staleMonths} Monaten</Chip> : undefined}>
      <LineChart labels={sw.rows.map(r => r.period)} invert height={180} yFmt={pace} legend={false}
        series={[{ label: 'Schwellen-Pace', color: 'var(--z3)', values: vals }]} />
      {sw.note && <div className="text-[13px] text-tx2">{sw.note}</div>}
      {sw.staleMonths > 2 && <div className="text-xs text-y">letzter Wert vor {sw.staleMonths} Monaten — Feldtest steht an</div>}
    </Panel>
  );
}

function FeldtestPanel({ ft }: { ft: ProgressData['feldtest'] }) {
  const icon = (ok: boolean | null) => (ok === true ? '✅' : ok === false ? '❌' : '⏳');
  if (!ft) return <Panel w={6} title="Feldtest-Gate"><Empty>Kein Feldtest geplant (zones.md).</Empty></Panel>;
  const tone: Tone = ft.met === ft.checks.length ? 'g' : ft.checks.some(c => c.ok === false) ? 'r' : 'y';
  return (
    <Panel w={6} title={`Feldtest-Gate · KW ${ft.week}`} info="Voraussetzungen laut zones.md (training/feldtest.py) · Gate prüft ab 2 Wochen vorher"
      tools={ft.inWindow ? <Chip tone={tone}>{ft.met}/{ft.checks.length} erfüllt</Chip> : <Chip>Gate ab 2 Wochen vorher</Chip>}>
      {ft.checks.length ? (
        <table className="w-full text-[13px]">
          <tbody>
            {ft.checks.map(c => (
              <tr key={c.name} className="border-t border-ln first:border-0 align-top">
                <td className="py-1 pr-2 w-6">{icon(c.ok)}</td>
                <td className="py-1 pr-3 text-tx whitespace-nowrap">{c.name}</td>
                <td className="py-1 text-tx3">{c.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : <div className="text-[13px] text-tx3">Feldtest KW {ft.week} {ft.year} · noch nicht im Prüffenster.</div>}
      {ft.error && <div className="text-xs text-r">{ft.error}</div>}
      <div><AskButton message={`Feldtest-Gate KW ${ft.week}: ${ft.checks.map(c => `${c.name} ${icon(c.ok)} (${c.detail})`).join('; ')}. Wie plane ich die Woche davor?`} /></div>
    </Panel>
  );
}

/** ISO days from `today − n + 1` to `today`. */
function dayAxis(today: string, n: number): string[] {
  const end = new Date(today + 'T12:00:00');
  const out: string[] = [];
  for (let k = n - 1; k >= 0; k--) {
    const d = new Date(end);
    d.setDate(end.getDate() - k);
    out.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`);
  }
  return out;
}

function DecouplingRow({ dec, today, qs }: { dec: ProgressData['decoupling']; today: string; qs: string }) {
  const runs = dec.runs;
  const days = dayAxis(today, dec.days);
  const byDay = (verdict: Decoupling['verdict']) => {
    const m = new Map(runs.filter(r => r.verdict === verdict).map(r => [r.day.slice(0, 10), Math.max(0, r.pct)]));
    return days.map(d => m.get(d) ?? null);
  };
  const raw = new Map(runs.map(r => [r.day.slice(0, 10), r.pct]));
  const info = `Pa:HR-Drift (EF 2. vs. 1. Hälfte), Läufe ≥ ${dec.minMinutes} min · < ${dec.goodPct} % gekoppelt · ≥ ${dec.highPct} % Drift · hügelig = nur grob`;
  return (
    <Row id="prog-decoupling" title="Aerobe Entkopplung" hint={`Läufe ≥ ${dec.minMinutes} min · letzte ${dec.days} Tage`}>
      {runs.length === 0 ? <Panel w={12} title="Aerobe Entkopplung" info={info}>{dec.error ? <div className="text-xs text-r">{dec.error}</div> : <Empty>Keine Läufe ≥ {dec.minMinutes} min im Zeitraum.</Empty>}</Panel> : (
        <>
          <Panel w={7} title="Entkopplung je Lauf" info={info}>
            <TimeChart days={days} height={220} yFmt={x => `${Math.round(x)}%`} markDay={today}
              refs={[{ value: dec.highPct, label: `${dec.highPct} % Drift`, color: 'var(--r)' }, { value: dec.goodPct, label: `${dec.goodPct} %`, color: 'var(--g)' }]}
              series={[
                { key: 'g', label: 'gekoppelt', color: 'var(--g)', values: byDay('gekoppelt'), kind: 'stack', hideInTooltip: true },
                { key: 'y', label: 'grenzwertig', color: 'var(--y)', values: byDay('grenzwertig'), kind: 'stack', hideInTooltip: true },
                { key: 'r', label: 'Drift', color: 'var(--r)', values: byDay('Drift'), kind: 'stack', hideInTooltip: true },
                { key: 'pct', label: 'Entkopplung', color: 'var(--tx)', values: days.map(d => raw.get(d) ?? null), kind: 'dots', opacity: 0.8, hideInLegend: true, fmt: x => `${fmt.signed(x)} %` },
              ]} />
          </Panel>
          <Panel w={5} title="Läufe" info="EF in m/min pro bpm · Klick auf den Tag öffnet die Einheit" bodyClass="max-h-[300px] overflow-y-auto">
            <table className="w-full text-[13px]">
              <thead><tr className="lbl text-left"><th className="py-1 pr-2 font-medium">Tag</th><th className="pr-2 text-right font-medium">Dauer</th><th className="pr-2 font-medium">Gelände</th><th className="pr-2 text-right font-medium">EF 1.→2.</th><th className="pr-2 text-right font-medium">Entk.</th><th className="text-right font-medium">Urteil</th></tr></thead>
              <tbody>
                {[...runs].reverse().map(r => (
                  <tr key={r.activityId} className="border-t border-ln">
                    <td className="py-1 pr-2 num whitespace-nowrap"><a className="hover:text-b" href={`/workouts/${r.activityId}${qs}`}>{fmt.day(r.day)}</a></td>
                    <td className="pr-2 text-right num">{fmt.dur(r.minutes)}</td>
                    <td className="pr-2 text-tx2">{r.flat ? 'flach' : 'hügelig'}</td>
                    <td className="pr-2 text-right num text-tx2 whitespace-nowrap">{fmt.num(r.ef1, 2)}→{fmt.num(r.ef2, 2)}</td>
                    <td className={`pr-2 text-right num whitespace-nowrap ${toneText(DEC_TONE[r.verdict])}`}>{fmt.signed(r.pct)} %</td>
                    <td className="text-right"><Chip tone={DEC_TONE[r.verdict]}>{r.verdict}</Chip></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>
        </>
      )}
    </Row>
  );
}

function PredictionsPanel({ preds }: { preds: Prediction[] }) {
  if (!preds.length) return <Panel w={12} title="Rennprognosen"><Empty>Keine Dateien in race-predictions/.</Empty></Panel>;
  const latest = preds[0];
  return (
    <Panel w={12} title="Rennprognosen" info="race-predictions/ · neueste zuerst">
      <table className="w-full text-[13px]">
        <tbody>
          {preds.map(p => (
            <tr key={p.file} className="border-t border-ln first:border-0">
              <td className="py-1 pr-3 text-tx">{p.race ?? p.title}</td>
              <td className="py-1 text-right text-tx3 num whitespace-nowrap">KW {p.week} {p.year}{p.raceDate ? ` · Rennen ${p.raceDate}` : ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {latest.text && (
        <details className="rounded-[4px] border border-ln bg-s2 px-3 py-2">
          <summary className="cursor-pointer text-[13px] text-tx">Neueste Prognose lesen · {latest.race ?? latest.title}</summary>
          <Md text={latest.text} className="mt-3 text-[13px]!" />
        </details>
      )}
    </Panel>
  );
}
