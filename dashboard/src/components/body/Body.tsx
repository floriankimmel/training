// Körper & Ernährung board: Stat row · Gewicht · Ernährung (Erfassung, Makros, g/kg) · Fueling & Profil.
// Payload: `python -m training view body --range 7d|30d|90d|6m|1y|2y` (training/views/body.py).
import { Fragment } from 'react';
import { Row, Panel, Stat } from '../kit/Panel';
import { TimeChart, dayLabel } from '../kit/TimeSeries';
import { Chip, Empty, fmt, type Tone } from '../ui';

export interface WeightPoint { day: string; kg: number; avg7: number | null; }
export interface WeightData {
  day: string; latest_kg: number | null; latest_day: string | null; avg_7d: number | null; n_7d: number;
  delta_7d: number | null; delta_28d: number | null; warning: 'loss' | 'gain' | null; limit_kg: number;
  series: WeightPoint[]; trendLine: { day: string; kg: number }[] | null; slopePerWeek: number | null;
  first: { day: string; kg: number } | null; n: number;
}
export interface NutritionDay {
  day: string; logged: boolean; partial: boolean;
  kcal: number | null; protein: number | null; carbs: number | null; fat: number | null;
  fiber: number | null; sugar: number | null; water: number | null; kg: number | null;
  proteinPerKg: number | null; carbsPerKg: number | null; activityKcal: number; runMin: number;
  longRun: boolean; longestRun: number | null;
}
export interface Nutrition {
  days: NutritionDay[]; firstLogged: string | null; columns: string[];
  windowDays: number; loggedDays: number; partialDays: number;
  avg: Record<'kcal' | 'protein' | 'carbs' | 'fat' | 'fiber' | 'sugar' | 'water' | 'proteinPerKg' | 'carbsPerKg' | 'activityKcal', number | null>;
  macroPct: { protein: number; carbs: number; fat: number } | null;
  longRuns: { day: string; minutes: number; logged: boolean; carbs: number | null; carbsPerKg: number | null; sessionTargetG: number | null }[];
  longRunGph: number | null;
}
export interface BodyData {
  day: string; range: number; dbOk: boolean;
  weight: WeightData | null; nutrition: Nutrition | null;
  fueling: { targets: { session: string; target: string; gph: number | null; note: string }[]; dosing: { target: string; powder: string; note: string }[]; product: string | null; updated: string | null };
  profile: { items: { key: string; value: string }[]; goal: string | null; updated: string | null };
  refs: { proteinGkg: [number, number]; carbsGkg: [number, number]; longRunMin: number };
}

const C = { kg: 'var(--b)', protein: 'var(--v)', carbs: 'var(--y)', fat: 'var(--o)', kcal: 'var(--g)', act: 'var(--r)', fiber: 'var(--c)', sugar: 'var(--o)' };

function addDays(iso: string, n: number) {
  const d = new Date(iso + 'T12:00:00'); d.setDate(d.getDate() + n);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
function daysBetween(a: string, b: string): string[] {
  const out: string[] = [];
  for (let d = a; d <= b; d = addDays(d, 1)) out.push(d);
  return out;
}

function WeightPanel({ w, range }: { w: WeightData; range: number }) {
  const end = w.day;
  const start = addDays(end, -(range - 1));
  const days = daysBetween(start, end);
  const by = new Map(w.series.map(p => [p.day, p]));
  const trend = (() => {
    if (!w.trendLine) return days.map(() => null);
    const [a, b] = w.trendLine;
    const ia = days.indexOf(a.day), ib = days.indexOf(b.day);
    return days.map((_, i) => (ia >= 0 && ib > ia && i >= ia && i <= ib ? a.kg + ((b.kg - a.kg) * (i - ia)) / (ib - ia) : null));
  })();
  // carry the 7d avg across days without weigh-in so the line doesn't break
  // (at most 6 days, i.e. inside the 7-day window; longer gaps stay gaps)
  const avg = days.reduce<{ out: (number | null)[]; last: number | null; age: number }>((acc, d) => {
    const p = by.get(d);
    if (p && p.avg7 != null) return { out: [...acc.out, p.avg7], last: p.avg7, age: 0 };
    const age = acc.age + 1;
    return { out: [...acc.out, age <= 6 ? acc.last : null], last: acc.last, age };
  }, { out: [], last: null, age: 99 }).out;
  return (
    <Panel title="Körpergewicht" w={12}
      info={`Punkte = Wiegung · Linie = Ø 7 T · gestrichelt = linearer Trend · Warnung ab ±${fmt.num(w.limit_kg, 1)} kg/Woche (training/weight.py)`}
      tools={w.warning ? <Chip tone="r">{w.warning === 'loss' ? 'Schneller Verlust' : 'Schnelle Zunahme'}</Chip> : <Chip tone="g">stabil</Chip>}>
      {w.n === 0 ? <Empty>Keine Wiegungen im Zeitraum.</Empty> : (
        <TimeChart days={days} height={240} yFmt={v => fmt.num(v, 1)}
          series={[
            { key: 'kg', label: 'Wiegung', color: C.kg, values: days.map(d => by.get(d)?.kg ?? null), kind: 'dots', opacity: 0.8, fmt: v => `${fmt.num(v, 1)} kg` },
            { key: 'avg7', label: 'Ø 7 T', color: C.kg, values: avg, width: 2.5, fmt: v => `${fmt.num(v, 1)} kg` },
            { key: 'trend', label: 'Trend', color: 'var(--tx2)', values: trend, dashed: true, width: 1.5, fmt: v => `${fmt.num(v, 1)} kg` },
          ]} />
      )}
      <div className={`text-xs ${w.warning ? 'text-r' : 'text-tx3'}`}>
        {w.warning === 'loss' && 'Ungewollt? Energieverfügbarkeit prüfen (fueling.md). '}
        {w.warning === 'gain' && 'Aufnahme / Wassereinlagerung / Krankheit prüfen. '}
        {w.n} Wiegungen{w.first ? ` seit ${fmt.day(w.first.day, false)}` : ''} · einzelne Wiegungen schwanken ±1 kg (Wasser, Glykogen), bewertet wird nur der Ø.
      </div>
    </Panel>
  );
}

/** Coverage heatmap: one cell per day, weeks as rows (Mo–So), state = erfasst / unvollständig / nicht erfasst. */
function Coverage({ days }: { days: NutritionDay[] }) {
  const lead = (new Date(days[0].day + 'T12:00:00').getDay() + 6) % 7;   // Monday-first offset
  const cells: (NutritionDay | null)[] = [...Array(lead).fill(null), ...days];
  return (
    <div className="flex flex-col gap-2">
      <div className="grid grid-cols-7 gap-1 text-[10px] text-tx3 text-center">
        {['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'].map(w => <span key={w}>{w}</span>)}
        {cells.map((p, i) => p ? (
          <div key={p.day} title={`${dayLabel(p.day)} · ${p.logged ? (p.partial ? 'unvollständig?' : 'erfasst') : 'nicht erfasst'}${p.kcal != null ? ` · ${Math.round(p.kcal)} kcal` : ''}${p.longRun ? ' · langer Lauf' : ''}`}
            className="h-7 rounded-[3px] border border-ln relative flex items-start justify-end pr-1 pt-0.5 num text-[10px] text-tx3"
            style={{ background: p.logged ? `color-mix(in srgb, var(--${p.partial ? 'y' : 'g'}) 40%, transparent)` : 'transparent' }}>
            {new Date(p.day + 'T12:00:00').getDate()}
            {p.longRun && <span className="absolute left-1 bottom-1 w-1.5 h-1.5 rounded-full" style={{ background: 'var(--run)' }} />}
          </div>
        ) : <div key={'e' + i} />)}
      </div>
      <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-tx3">
        <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-[2px]" style={{ background: 'color-mix(in srgb, var(--g) 40%, transparent)' }} />erfasst</span>
        <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-[2px]" style={{ background: 'color-mix(in srgb, var(--y) 40%, transparent)' }} />wohl unvollständig (&lt; 50 % des üblichen Tages)</span>
        <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-[2px] border border-ln" />nicht erfasst (≠ 0)</span>
        <span className="inline-flex items-center gap-1.5"><span className="w-1.5 h-1.5 rounded-full" style={{ background: 'var(--run)' }} />Lauf ≥ 60 min</span>
      </div>
    </div>
  );
}

function RefMeter({ label, value, lo, hi, unit }: { label: string; value: number | null; lo: number; hi: number; unit: string }) {
  const max = hi * 1.35;
  const pct = (v: number) => `${Math.max(0, Math.min(100, (v / max) * 100))}%`;
  const tone: Tone = value == null ? 'n' : value < lo ? 'y' : value > hi ? 'b' : 'g';
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between">
        <span className="text-[13px] text-tx2">{label}</span>
        <span className="num text-xl">{fmt.num(value, 1)} <span className="text-xs text-tx3">{unit}</span></span>
      </div>
      <div className="relative h-2.5 rounded-[2px] bg-s3">
        <div className="absolute inset-y-0 rounded-[2px] opacity-35" style={{ left: pct(lo), width: `calc(${pct(hi)} - ${pct(lo)})`, background: 'var(--g)' }} />
        {value != null && <div className="absolute -top-1 -bottom-1 w-1 rounded bg-tx" style={{ left: pct(value) }} />}
      </div>
      <div className="text-[11px] text-tx3 font-mono">Richtwert {fmt.num(lo, 1)}–{fmt.num(hi, 1)} {unit} · {tone === 'y' ? 'darunter' : tone === 'b' ? 'darüber' : value == null ? 'keine Daten' : 'im Bereich'}</div>
    </div>
  );
}

function NutritionRow({ n, refs }: { n: Nutrition; refs: BodyData['refs'] }) {
  const today = n.days[n.days.length - 1].day;
  const last28 = n.days.filter(p => p.day > addDays(today, -28));
  const chartStart = n.firstLogged ? [addDays(n.firstLogged, -3), n.days[0].day].sort()[1] : n.days[0].day;
  const cd = n.days.filter(p => p.day >= chartStart);
  const days = cd.map(p => p.day);
  const v = (k: keyof NutritionDay) => cd.map(p => (p.logged ? (p[k] as number | null) : null));
  const gaps = cd.map(p => !p.logged);
  const kcalOf = (k: 'protein' | 'carbs' | 'fat') => cd.map(p => (p.logged && p[k] != null ? (p[k] as number) * (k === 'fat' ? 9 : 4) : null));
  const a = n.avg;
  const balance = a.kcal != null && a.activityKcal != null ? a.kcal - a.activityKcal : null;
  const hasFS = n.columns.some(c => c === 'fiber' || c === 'sugar');
  const avgRows: { label: string; v: number | null; unit: string; sub?: string; color: string }[] = [
    { label: 'Energie', v: a.kcal, unit: 'kcal', color: C.kcal },
    { label: 'Aktivität', v: a.activityKcal, unit: 'kcal', sub: 'Uhr', color: C.act },
    { label: 'Protein', v: a.protein, unit: 'g', sub: `${fmt.num(a.proteinPerKg, 1)} g/kg`, color: C.protein },
    { label: 'Kohlenhydrate', v: a.carbs, unit: 'g', sub: `${fmt.num(a.carbsPerKg, 1)} g/kg`, color: C.carbs },
    { label: 'Fett', v: a.fat, unit: 'g', color: C.fat },
    ...(a.fiber != null ? [{ label: 'Ballaststoffe', v: a.fiber, unit: 'g', color: C.fiber }] : []),
    ...(a.sugar != null ? [{ label: 'Zucker', v: a.sugar, unit: 'g', color: C.sugar }] : []),
  ];

  return (
    <Row id="body-nutrition" title="Ernährung" hint="Vita Fit → Apple Health · Schlüssel = Tag des Essens · Ø nur über vollständige Tage">
      <Panel title="Erfassung · letzte 28 Tage" w={5} info="nutrition_daily · kein Eintrag = nicht erfasst (nie 0) · gelb = wohl unvollständig (< 50 % des Median-Tages)"
        tools={<span className="num text-xs text-tx2">{n.loggedDays}/{n.windowDays}</span>}>
        <Coverage days={last28} />
      </Panel>
      <Panel title="Ø pro Tag · 28 T" w={3} info="Mittel über vollständig erfasste Tage der letzten 28 Tage">
        <table className="w-full text-[13px]">
          <tbody>
            {avgRows.map(r => (
              <tr key={r.label} className="border-t border-ln first:border-t-0">
                <td className="py-1"><span className="inline-block w-2 h-2 rounded-full mr-1.5" style={{ background: r.color }} />{r.label}</td>
                <td className="py-1 text-right num">{fmt.int(r.v)} <span className="text-tx3 text-[11px]">{r.unit}</span></td>
                <td className="py-1 pl-2 text-right text-[11px] text-tx3 num">{r.sub ?? ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>
      <Panel title="Protein & KH pro kg" w={4} info="Ø vollständige Tage vs. allgemeine Richtwerte (ISSN/ACSM, nicht aus dem Repo)">
        <RefMeter label="Protein" value={a.proteinPerKg} lo={refs.proteinGkg[0]} hi={refs.proteinGkg[1]} unit="g/kg" />
        <RefMeter label="Kohlenhydrate" value={a.carbsPerKg} lo={refs.carbsGkg[0]} hi={refs.carbsGkg[1]} unit="g/kg" />
      </Panel>

      <Panel title="Aufnahme vs. Aktivität" w={6} info="Balken = kcal gegessen · rot = Aktivitäts-kcal (Uhr) · Strich unten = nicht erfasst">
        <TimeChart days={days} gaps={gaps} height={220} zeroLeft
          series={[
            { key: 'kcal', label: 'Aufnahme', color: C.kcal, values: v('kcal'), kind: 'bar', opacity: 0.75, fmt: x => `${Math.round(x)} kcal` },
            { key: 'act', label: 'Aktivität', color: C.act, values: cd.map(p => p.activityKcal || null), kind: 'bar', opacity: 0.75, fmt: x => `${Math.round(x)} kcal` },
          ]}
          footer={<div className="text-[11px] text-tx3">Aufnahme − Aktivität Ø <span className="num text-tx">{fmt.signed(balance, 0)} kcal</span> · ohne Grundumsatz, also keine Energiebilanz, nur Vergleichswert.</div>} />
      </Panel>
      <Panel title="Makros pro Tag" w={6} info="kcal aus KH / Protein / Fett, gestapelt">
        <TimeChart days={days} gaps={gaps} height={220} zeroLeft
          series={[
            { key: 'c', label: 'KH', color: C.carbs, values: kcalOf('carbs'), kind: 'stack', fmt: x => `${Math.round(x)} kcal` },
            { key: 'p', label: 'Protein', color: C.protein, values: kcalOf('protein'), kind: 'stack', fmt: x => `${Math.round(x)} kcal` },
            { key: 'f', label: 'Fett', color: C.fat, values: kcalOf('fat'), kind: 'stack', fmt: x => `${Math.round(x)} kcal` },
          ]} />
      </Panel>

      <Panel title="Protein g/kg" w={6} info={`Band = Richtwert ${refs.proteinGkg[0]}–${refs.proteinGkg[1]} g/kg (ISSN/ACSM)`}>
        <TimeChart days={days} gaps={gaps} height={200} zeroLeft yFmt={x => fmt.num(x, 1)}
          band={{ lo: days.map(() => refs.proteinGkg[0]), hi: days.map(() => refs.proteinGkg[1]), color: 'var(--g)', label: 'Richtwert' }}
          series={[{ key: 'pk', label: 'Protein g/kg', color: C.protein, values: v('proteinPerKg'), kind: 'bar' }]} />
      </Panel>
      <Panel title="Kohlenhydrate g/kg" w={6} info={`Band = Richtwert ${refs.carbsGkg[0]}–${refs.carbsGkg[1]} g/kg · Lauf-Minuten rechts`}>
        <TimeChart days={days} gaps={gaps} height={200} zeroLeft yFmt={x => fmt.num(x, 1)} yFmtRight={x => `${Math.round(x)}′`}
          band={{ lo: days.map(() => refs.carbsGkg[0]), hi: days.map(() => refs.carbsGkg[1]), color: 'var(--g)', label: 'Richtwert' }}
          series={[
            { key: 'ck', label: 'KH g/kg', color: C.carbs, values: v('carbsPerKg'), kind: 'bar' },
            { key: 'run', label: 'Lauf min', color: 'var(--run)', values: cd.map(p => p.runMin || null), kind: 'dots', axis: 'right', opacity: 0.9 },
          ]} />
      </Panel>

      <Panel title="Makro-Verteilung" w={hasFS ? 4 : 12} info="Energieanteil (4/4/9 kcal pro g) · Ø vollständige Tage">
        {n.macroPct ? (
          <>
            <div className="flex h-3.5 rounded-[2px] overflow-hidden">
              <div style={{ width: `${n.macroPct.carbs * 100}%`, background: C.carbs }} />
              <div style={{ width: `${n.macroPct.protein * 100}%`, background: C.protein }} />
              <div style={{ width: `${n.macroPct.fat * 100}%`, background: C.fat }} />
            </div>
            <div className="flex flex-wrap gap-5 text-[13px]">
              <span><span className="num text-lg" style={{ color: C.carbs }}>{Math.round(n.macroPct.carbs * 100)} %</span> KH</span>
              <span><span className="num text-lg" style={{ color: C.protein }}>{Math.round(n.macroPct.protein * 100)} %</span> Protein</span>
              <span><span className="num text-lg" style={{ color: C.fat }}>{Math.round(n.macroPct.fat * 100)} %</span> Fett</span>
            </div>
          </>
        ) : <Empty>Keine Makros erfasst.</Empty>}
      </Panel>
      {hasFS && (
        <Panel title="Ballaststoffe & Zucker" w={8} info="g pro Tag">
          <TimeChart days={days} gaps={gaps} height={180} zeroLeft
            series={[
              ...(n.columns.includes('fiber') ? [{ key: 'fi', label: 'Ballaststoffe', color: C.fiber, values: v('fiber'), kind: 'bar' as const }] : []),
              ...(n.columns.includes('sugar') ? [{ key: 'su', label: 'Zucker', color: C.sugar, values: v('sugar'), kind: 'bar' as const }] : []),
            ]} />
        </Panel>
      )}
    </Row>
  );
}

function LongRunTable({ n, refs, range }: { n: Nutrition; refs: BodyData['refs']; range: number }) {
  return (
    <Panel title="Lange Läufe & Kohlenhydrate" w={6} info={`Läufe ≥ ${refs.longRunMin} min im Zeitraum (${range} T, max. 12) · Ziel in der Einheit = ${n.longRunGph ?? '–'} g/h (fueling.md) × Dauer`}>
      {n.longRuns.length === 0 ? <div className="text-[13px] text-tx3">Keine Läufe ≥ {refs.longRunMin} min im Zeitraum.</div> : (
        <div className="overflow-x-auto">
          <table className="w-full text-[13px] min-w-[420px]">
            <thead><tr className="text-[11px] text-tx3"><th className="text-left font-medium py-1">Tag</th><th className="text-right font-medium">Dauer</th>
              <th className="text-right font-medium">KH-Ziel Einheit</th><th className="text-right font-medium">KH Tag</th><th className="text-right font-medium">g/kg Tag</th></tr></thead>
            <tbody>
              {[...n.longRuns].reverse().map(r => (
                <tr key={r.day} className="border-t border-ln">
                  <td className="py-1">{fmt.day(r.day)}</td>
                  <td className="num text-right">{fmt.dur(r.minutes)}</td>
                  <td className="num text-right">{r.sessionTargetG != null ? `${r.sessionTargetG} g` : '–'}</td>
                  <td className="text-right">{r.logged ? <span className="num">{fmt.int(r.carbs)} g</span> : <span className="text-tx3 text-xs">nicht erfasst</span>}</td>
                  <td className="num text-right">{r.carbsPerKg != null ? fmt.num(r.carbsPerKg, 1) : '–'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

export default function Body({ d }: { d: BodyData }) {
  const w = d.weight;
  const n = d.nutrition;
  const hasNut = !!n && (n.loggedDays > 0 || !!n.firstLogged);
  const a = n?.avg;
  const wTone: Tone = w?.warning ? 'r' : 'n';
  return (
    <div className="flex flex-col gap-3">
      <Row id="body-now" title="Körper" hint={w ? `letzte Wiegung ${fmt.num(w.latest_kg, 1)} kg am ${fmt.day(w.latest_day, false)}` : 'Keine Gewichtsdaten.'}>
        <Stat w={2} title="Gewicht Ø 7 T" value={w?.avg_7d != null ? fmt.num(w.avg_7d, 1) : '–'} unit="kg" tone={wTone} bg={!!w?.warning}
          spark={w?.series.map(p => p.avg7)} sub={w ? `${w.n_7d} Wiegungen in 7 T` : 'keine Daten'}
          info="Ø der Wiegungen der letzten 7 Tage (training/weight.py)" />
        <Stat w={2} title="Δ 7 T" value={fmt.signed(w?.delta_7d, 1)} unit="kg" tone={wTone} sub="vs. Woche davor"
          info={w ? `Warnung ab ±${fmt.num(w.limit_kg, 1)} kg/Woche` : undefined} />
        <Stat w={2} title="Δ 28 T" value={fmt.signed(w?.delta_28d, 1)} unit="kg" sub="vs. 4 Wochen davor" />
        <Stat w={2} title="Trend" value={fmt.signed(w?.slopePerWeek, 2)} unit="kg/Wo" sub={`linear über ${d.range} Tage`}
          info="Steigung der Regressionsgeraden aller Wiegungen im Zeitraum" />
        <Stat w={2} title="Ernährung erfasst" value={n ? `${n.loggedDays}/${n.windowDays}` : '–'}
          tone={n && n.loggedDays < n.windowDays / 2 ? 'y' : 'n'}
          sub={n ? (n.partialDays ? `${n.partialDays} wohl unvollständig` : 'Tage · letzte 28') : 'keine Daten'}
          info="Tage mit nutrition_daily-Eintrag in den letzten 28 Tagen · kein Eintrag = nicht erfasst (≠ 0)" />
        <Stat w={2} title="Ø Energie · Protein" value={fmt.int(a?.kcal)} unit="kcal"
          sub={a ? `Protein ${fmt.int(a.protein)} g · ${fmt.num(a.proteinPerKg, 1)} g/kg` : undefined}
          info="Ø über vollständig erfasste Tage der letzten 28 Tage" />
      </Row>

      {!d.dbOk && <Empty>Datenbank nicht erreichbar — nur Profil und Fueling-Referenz.</Empty>}

      {w && (
        <Row id="body-weight" title="Gewicht" hint={`${d.range} Tage`}>
          <WeightPanel w={w} range={d.range} />
        </Row>
      )}

      {n && (hasNut ? <NutritionRow n={n} refs={d.refs} /> : (
        <Row id="body-nutrition" title="Ernährung"><Panel w={12}><Empty>Keine Ernährungsdaten erfasst (nutrition_daily leer).</Empty></Panel></Row>
      ))}

      <Row id="body-fuel" title="Fueling & Profil">
        {n && hasNut && <LongRunTable n={n} refs={d.refs} range={d.range} />}
        <Panel title="Fueling pro Einheit" w={n && hasNut ? 3 : 6} info={`fueling.md${d.fueling.updated ? ` · Stand ${d.fueling.updated}` : ''}`}>
          {d.fueling.product && <div className="text-[13px] text-tx2">{d.fueling.product}</div>}
          {d.fueling.targets.length === 0 ? <Empty>Keine Ziele in fueling.md gefunden.</Empty> : (
            <table className="w-full text-[13px]">
              <tbody>
                {d.fueling.targets.map(t => (
                  <tr key={t.session} className="border-t border-ln first:border-t-0 align-top">
                    <td className="py-1 pr-2 num text-xl w-12" style={{ color: (t.gph ?? 0) >= 90 ? 'var(--o)' : 'var(--y)' }}>{t.gph ?? '–'}</td>
                    <td className="py-1"><div className="font-semibold">{t.session}</div><div className="text-[11px] text-tx3">g/h · {t.note}</div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {d.fueling.dosing.length > 0 && (
            <div className="text-[11px] text-tx3 font-mono flex flex-col gap-0.5">
              {d.fueling.dosing.map(x => <span key={x.target}>{x.target} → {x.powder} Pulver · {x.note}</span>)}
            </div>
          )}
        </Panel>
        <Panel title="Profil" w={n && hasNut ? 3 : 6} info={`athlete.md${d.profile.updated ? ` · Stand ${d.profile.updated}` : ''}`}>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[13px]">
            {d.profile.items.map(i => (<Fragment key={i.key}><dt className="text-tx3">{i.key}</dt><dd className="text-tx">{i.value.replace(/`/g, '')}</dd></Fragment>))}
            {w?.avg_7d != null && <><dt className="text-tx3">Gewicht</dt><dd>{fmt.num(w.avg_7d, 1)} kg (Ø 7 T)</dd></>}
            {d.profile.goal && <><dt className="text-tx3">Ziel</dt><dd>{d.profile.goal}</dd></>}
          </dl>
        </Panel>
      </Row>
    </div>
  );
}
