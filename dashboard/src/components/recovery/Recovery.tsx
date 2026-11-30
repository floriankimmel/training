// Erholung & Schlaf board: Stat row · Readiness (strip, gate, injuries) · Metriken · Verlauf · Zusammenhänge · Erklärung.
// Payload: `python -m training view recovery --day YYYY-MM-DD --range 7d|30d|90d|6m|1y|2y` (training/views/recovery.py).
import { useEffect } from 'react';
import { Row, Panel, Stat } from '../kit/Panel';
import { Chip, Dot, Empty, fmt, verdictTone, toneText, type Tone } from '../ui';
import { TimeChart, Scatter, clockFmt, dayLabel } from '../kit/TimeSeries';

type Verdict = 'GREEN' | 'AMBER' | 'RED' | null;
type Flags = { hrv: boolean | null; rhr: boolean | null; sleep: boolean | null };

export interface Gate {
  verdict: Verdict; headline: string; meaning: string; flags: Flags; nFlags: number;
  reasons: string[]; notes: string[];
  hrv3d: number | null; hrvBase: number | null; hrvZ: number | null;
  rhr7d: number | null; rhrBase: number | null; rhrDelta: number | null; rhrMissing: string[];
  sleep7d: number | null; sleep30d: number | null; sleepDelta: number | null;
  thresholds: { hrvZ: number; hrvZHigh: number; rhrDelta: number; sleepDebt: number; baseDays: number };
}
export interface SeriesPoint {
  day: string; hrv: number | null; hrv3: number | null; hrv7: number | null; hrvBase: number | null; hrvSd: number | null;
  rhr: number | null; rhr7: number | null; rhrBase: number | null;
  sleep: number | null; sleep7: number | null; sleepBase: number | null;
  inBed: number | null; eff: number | null; deep: number | null; rem: number | null; core: number | null; awake: number | null;
  hrvDay: number | null; hrvMin: number | null; hrvMax: number | null;
  bedStart: string | null; bedEnd: string | null; bed: number | null; bed7: number | null; bedBase: number | null;
  trimp: number; trimpPrev: number; verdict: Verdict; flags: Flags | null; hasMetrics: boolean;
}
export interface StripDay { day: string; verdict: Verdict; trimp: number; trimpPrev: number; sleep: number | null; hrv: number | null; rhr: number | null; hasMetrics: boolean; }
export interface Tile {
  key: string; label: string; unit: string; value: number | null; usual: number | null; avg7: number | null; avgDays: number;
  delta: number | null; flag: boolean | null; status: string | null; decimals: number; higherGood: boolean; fmt: 'num' | 'dur' | 'clock';
}
export interface Correlation {
  key: string; title: string; xLabel: string; yLabel: string; r: number | null; n: number; text: string;
  points: { day: string; x: number; y: number }[];
  split?: { threshold: number; hard: number | null; nHard: number; easy: number | null; nEasy: number };
}
export interface WeekdayRow { wd: string; sleep: number | null; hrv: number | null; rhr: number | null; bed: number | null; trimp: number | null; n: number; }
export interface RecoveryData {
  day: string; latestDay: string | null; range: number; prevDay?: string; nextDay?: string | null;
  gate: Gate | null; strip: StripDay[]; series: SeriesPoint[]; tiles: Tile[]; correlations: Correlation[];
  weekday: WeekdayRow[]; hardDayTrimp: number | null;
  injuries: { title: string; onset: string; end: string | null; active: boolean }[]; dbOk: boolean;
}

const C = { hrv: 'var(--g)', rhr: 'var(--r)', sleep: 'var(--v)', deep: 'var(--b)', core: 'var(--c)', rem: 'var(--v)', awake: 'var(--o)', load: 'var(--o)', base: 'var(--tx3)', bed: 'var(--y)' };
const n0 = (v: number | null | undefined) => (v == null ? '–' : fmt.int(v));

function tileVal(t: Tile, v: number | null): string {
  if (v == null) return '–';
  if (t.fmt === 'dur') return fmt.dur(v);
  if (t.fmt === 'clock') return clockFmt(v);
  return t.decimals ? fmt.num(v, t.decimals) : fmt.int(v);
}
function tileTone(t: Tile): Tone {
  if (t.flag === true) return t.key === 'hrv' || t.key === 'rhr' ? 'r' : 'y';
  if (t.status === 'Ungewöhnlich hoch') return 'y';
  if (t.flag === false) return 'g';
  return 'n';
}
function deltaText(t: Tile): string | null {
  if (t.delta == null) return null;
  const d = t.delta;
  if (t.fmt === 'dur') return `${d >= 0 ? '+' : '−'}${Math.round(Math.abs(d))} min`;
  if (t.fmt === 'clock') return `${d >= 0 ? 'später' : 'früher'} ${Math.round(Math.abs(d))} min`;
  return fmt.signed(d, t.decimals || (Math.abs(d) < 10 ? 1 : 0)) + (t.unit ? ` ${t.unit}` : '');
}

/** Day link; `vars` = the global ?range=/?sport= query of the page (kept across day navigation). */
const dayHref = (day: string, vars: string) => `?day=${day}${vars ? `&${vars}` : ''}`;

function Strip({ d, vars }: { d: RecoveryData; vars: string }) {
  const maxT = Math.max(30, ...d.strip.map(s => s.trimp));
  return (
    <>
      <div className="flex items-center gap-1.5">
        <a data-nav="prev" href={dayHref(d.prevDay ?? d.day, vars)} className="btn2 px-2! shrink-0" aria-label="Vortag">‹</a>
        <div className="grid flex-1 min-w-0 gap-0.5 overflow-x-auto" style={{ gridTemplateColumns: `repeat(${d.strip.length}, minmax(30px, 1fr))` }}>
          {d.strip.map(s => {
            const dt = new Date(s.day + 'T12:00:00');
            const sel = s.day === d.day;
            const tone = verdictTone(s.verdict);
            return (
              <a key={s.day} href={dayHref(s.day, vars)}
                title={`${dayLabel(s.day)} · ${s.verdict ?? 'keine Daten'} · TRIMP ${Math.round(s.trimp)} · Schlaf ${fmt.dur(s.sleep)} · HRV ${n0(s.hrv)} · RHR ${n0(s.rhr)}`}
                className={`hv flex flex-col items-center gap-1 rounded-[3px] py-1 border-t-[3px] ${sel ? 'bg-s3 ring-1 ring-tx3' : 'bg-s2'}`}
                style={{ borderTopColor: s.hasMetrics && s.verdict ? `var(--${tone})` : 'var(--ln2)' }}>
                <span className="text-[10px] text-tx3">{dt.toLocaleDateString('de-AT', { weekday: 'short' }).replace('.', '')}</span>
                <span className="num text-[15px] leading-none">{dt.getDate()}</span>
                <Dot tone={tone} className={s.hasMetrics ? '' : 'opacity-30'} />
                <div className="h-6 w-2.5 flex items-end rounded-[2px] bg-s3" aria-hidden>
                  <div className="w-full rounded-[2px]" style={{ height: `${Math.min(100, (s.trimp / maxT) * 100)}%`, background: C.load }} />
                </div>
              </a>
            );
          })}
        </div>
        {d.nextDay
          ? <a data-nav="next" href={dayHref(d.nextDay, vars)} className="btn2 px-2! shrink-0" aria-label="Folgetag">›</a>
          : <span className="btn2 px-2! shrink-0 opacity-30">›</span>}
      </div>
      <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-tx3">
        <span className="inline-flex items-center gap-1.5"><Dot tone="g" />Bereit</span>
        <span className="inline-flex items-center gap-1.5"><Dot tone="y" />Vorsicht</span>
        <span className="inline-flex items-center gap-1.5"><Dot tone="r" />Erholen</span>
        <span className="inline-flex items-center gap-1.5"><span className="w-2 h-2 rounded-[2px]" style={{ background: C.load }} />TRIMP des Tages (Ursache für die Folgenacht)</span>
      </div>
    </>
  );
}

function GateRow({ label, flag, value, base, delta, limit, note }: {
  label: string; flag: boolean | null; value: string; base: string; delta: string; limit: string; note?: string;
}) {
  const tone: Tone = flag ? 'r' : flag === false ? 'g' : 'n';
  return (
    <tr className="border-t border-ln align-baseline">
      <td className="py-1.5 w-3"><Dot tone={tone} /></td>
      <td className="py-1.5 pr-2 font-semibold whitespace-nowrap">{label}</td>
      <td className="py-1.5 pr-2 num text-[15px] whitespace-nowrap">{value}</td>
      <td className="py-1.5 pr-2 text-tx3 whitespace-nowrap">Basis {base}</td>
      <td className={`py-1.5 pr-2 num whitespace-nowrap ${toneText(tone)}`}>{delta}</td>
      <td className="py-1.5 text-right text-[11px] text-tx3 font-mono whitespace-nowrap">{limit}{note && <div className="text-y font-sans text-left">{note}</div>}</td>
    </tr>
  );
}

function GatePanel({ g, day }: { g: Gate; day: string }) {
  const t = g.thresholds;
  const ask = () => document.dispatchEvent(new CustomEvent('coach-ask', {
    detail: { message: `Readiness ${day}: ${g.verdict} (${g.reasons.join('; ') || 'keine Flags'}). Was heißt das für mein Training heute?`, autoSend: true },
  }));
  return (
    <Panel title="Readiness-Gate" w={5} info={`Verdict = Anzahl Recovery-Flags (ADR 0002) · Basis = ${t.baseDays} Tage davor`}
      tools={<button type="button" className="btn2 min-h-6! text-xs!" onClick={ask}>Coach fragen</button>}>
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-1.5">
          {[0, 1, 2].map(i => <span key={i} className="w-3.5 h-3.5 rounded-full border border-ln2" style={{ background: i < g.nFlags ? `var(--${verdictTone(g.verdict)})` : 'transparent' }} />)}
          <span className="num text-xl ml-1">{g.nFlags}/3</span>
        </div>
        <div className="min-w-0">
          <div className={`text-[15px] font-semibold ${toneText(verdictTone(g.verdict))}`}>{g.headline}</div>
          <div className="text-xs text-tx2">{g.meaning}</div>
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-[13px]">
          <tbody>
            <GateRow label="HRV 3 T" flag={g.flags.hrv} value={`${n0(g.hrv3d)} ms`} base={`${n0(g.hrvBase)} ms`}
              delta={g.hrvZ == null ? '–' : `z ${fmt.signed(g.hrvZ, 1)}`} limit={`Flag bei z ≤ ${fmt.num(t.hrvZ, 1)}`} note={g.notes[0]} />
            <GateRow label="Ruhepuls 7 T" flag={g.flags.rhr} value={`${n0(g.rhr7d)} bpm`} base={`${n0(g.rhrBase)} bpm`}
              delta={g.rhrDelta == null ? '–' : `${fmt.signed(g.rhrDelta, 1)} bpm`} limit={`Flag bei ≥ +${t.rhrDelta} bpm`} />
            <GateRow label="Schlaf 7 T" flag={g.flags.sleep} value={fmt.dur(g.sleep7d)} base={fmt.dur(g.sleep30d)}
              delta={g.sleepDelta == null ? '–' : `${fmt.signed(g.sleepDelta, 0)} min`} limit={`Flag bei ≤ ${t.sleepDebt} min/Nacht`} />
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

function corrFmt(key: string, axis: 'x' | 'y') {
  if (key === 'bedSleep' && axis === 'x') return clockFmt;
  if ((key === 'sleepHrv' && axis === 'x') || (key === 'bedSleep' && axis === 'y')) return (v: number) => fmt.dur(v);
  return (v: number) => String(Math.round(v));
}

export default function Recovery({ d, vars = '' }: { d: RecoveryData; vars?: string }) {
  const g = d.gate;
  const s = d.series;
  const days = s.map(p => p.day);
  const col = <K extends keyof SeriesPoint>(k: K) => s.map(p => p[k] as number | null);
  const go = (day: string) => { window.location.href = dayHref(day, vars); };
  const last30 = s.slice(-30);
  const tileSeries: Record<string, (number | null)[]> = {
    hrv: last30.map(p => p.hrv), rhr: last30.map(p => p.rhr), sleep: last30.map(p => p.sleep), deep: last30.map(p => p.deep),
    rem: last30.map(p => p.rem), eff: last30.map(p => p.eff), awake: last30.map(p => p.awake), bed: last30.map(p => p.bed),
    hrvDay: last30.map(p => p.hrvDay),
  };
  const hrvLo = s.map(p => (p.hrvBase != null && p.hrvSd != null ? p.hrvBase - p.hrvSd : null));
  const hrvHi = s.map(p => (p.hrvBase != null && p.hrvSd != null ? p.hrvBase + p.hrvSd : null));
  const rhrLimit = s.map(p => (p.rhrBase != null && g ? p.rhrBase + g.thresholds.rhrDelta : null));
  const sleepLimit = s.map(p => (p.sleepBase != null && g ? p.sleepBase + g.thresholds.sleepDebt : null));
  const hasStages = s.some(p => p.deep != null);
  const hasHrvRange = s.some(p => p.hrvMin != null && p.hrvMax != null);
  const hasBed = s.some(p => p.bed != null);
  const flagTone = (f: boolean | null | undefined): Tone => (f ? 'r' : f === false ? 'g' : 'n');

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (document.querySelector('[data-modal-open]') || (e.target as HTMLElement)?.closest('input,textarea')) return;
      if (e.key === 't' && d.latestDay) { e.preventDefault(); go(d.latestDay); }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  });

  if (!d.dbOk) return <Empty>Datenbank nicht erreichbar — keine Erholungsdaten.</Empty>;

  return (
    <div className="flex flex-col gap-3">
      <Row id="rec-now" title="Readiness" hint={`${fmt.day(d.day)}${d.day !== d.latestDay ? ' · Rückblick (t = heute)' : ''}`}>
        <Stat w={4} sm={4} title="Verdict" bg tone={verdictTone(g?.verdict)} value={g ? g.headline : 'Keine Daten'}
          sub={g ? <>{g.meaning}{g.reasons.length > 0 && <> · {g.reasons.join(' · ')}</>}</> : 'Zu wenig Daten für ein Urteil.'}
          info="0 Flags Bereit · 1 Vorsicht · 2+ Erholen (training/readiness.py, ADR 0002)" />
        <Stat w={2} title="HRV 3 Tage" value={n0(g?.hrv3d)} unit="ms" tone={flagTone(g?.flags.hrv)} spark={col('hrv3')}
          delta={g?.hrvZ == null ? undefined : `z ${fmt.signed(g.hrvZ, 1)}`} sub={`Basis ${n0(g?.hrvBase)} ms`}
          info={g ? `Ø 3 Nächte als z-Wert gegen ${g.thresholds.baseDays} Tage davor · Flag bei z ≤ ${fmt.num(g.thresholds.hrvZ, 1)}` : undefined} />
        <Stat w={2} title="Ruhepuls 7 Tage" value={n0(g?.rhr7d)} unit="bpm" tone={flagTone(g?.flags.rhr)} spark={col('rhr7')}
          delta={g?.rhrDelta == null ? undefined : `${fmt.signed(g.rhrDelta, 1)}`} sub={`Basis ${n0(g?.rhrBase)} bpm${g?.rhrMissing.length ? ` · ${7 - g.rhrMissing.length}/7 T` : ''}`}
          info={g ? `Ø 7 T minus Ø 30 T · Flag ab +${g.thresholds.rhrDelta} bpm` : undefined} />
        <Stat w={2} title="Schlaf 7 Tage" value={fmt.dur(g?.sleep7d)} tone={flagTone(g?.flags.sleep)} spark={col('sleep7')}
          delta={g?.sleepDelta == null ? undefined : `${fmt.signed(g.sleepDelta, 0)} min`} sub={`30 Tage ${fmt.dur(g?.sleep30d)}`}
          info={g ? `Ø 7 T minus Ø 30 T · Flag bei ≤ ${g.thresholds.sleepDebt} min/Nacht · Nächte ≤ 60 min = fehlend` : undefined} />
        <Stat w={2} title="Flags" value={g ? `${g.nFlags}/3` : '–'} tone={g ? verdictTone(g.verdict) : 'n'}
          sub={g ? ([g.flags.hrv && 'HRV', g.flags.rhr && 'Ruhepuls', g.flags.sleep && 'Schlaf'].filter(Boolean).join(' · ') || 'keine') : undefined}
          info="Anzahl gesetzter Recovery-Flags (HRV, Ruhepuls, Schlaf)" />

        <Panel title={`Verlauf ${d.strip.length} Tage`} w={5} info="Verdict pro Tag (vergangene Tage eingefroren, heute live) · Balken = TRIMP · Klick = Tag öffnen · h/l = Tag zurück/vor">
          <Strip d={d} vars={vars} />
        </Panel>
        {g ? <GatePanel g={g} day={d.day} /> : <Panel title="Readiness-Gate" w={5}><Empty>Kein Gate-Urteil für diesen Tag (zu wenig Daten).</Empty></Panel>}
        <Panel title="Verletzung & Krankheit" w={2} info="injuries.md · aktiv oder in den letzten 30 Tagen beendet">
          {d.injuries.length === 0 ? <div className="text-[13px] text-tx3">Nichts aktiv.</div> : d.injuries.map(i => (
            <div key={i.title} className="flex flex-col gap-0.5 border-l-2 pl-2" style={{ borderColor: `var(--${i.active ? 'r' : 'g'})` }}>
              <Chip tone={i.active ? 'r' : 'g'}>{i.active ? 'aktiv' : 'beendet'}</Chip>
              <div className="text-[13px] font-semibold">{i.title}</div>
              <div className="text-xs text-tx3">seit {fmt.day(i.onset, false)}{i.end ? ` · bis ${fmt.day(i.end, false)}` : ''}</div>
            </div>
          ))}
        </Panel>
      </Row>

      {d.tiles.length > 0 && (
        <Row id="rec-metrics" title="Letzte Nacht" hint="Wert des Tages · üblich = 30-Tage-Basis · Sparkline = letzte 30 Tage">
          {d.tiles.map(t => (
            <Stat key={t.key} w={2} title={t.label} value={tileVal(t, t.value)} unit={t.fmt === 'num' ? t.unit : undefined}
              tone={tileTone(t)} spark={tileSeries[t.key]} delta={t.status ?? deltaText(t) ?? undefined} deltaTone={tileTone(t) === 'n' ? undefined : tileTone(t)}
              sub={<>üblich {tileVal(t, t.usual)} · Ø {t.avgDays} T {tileVal(t, t.avg7)}{t.status && deltaText(t) ? ` · ${deltaText(t)}` : ''}</>} />
          ))}
        </Row>
      )}

      <Row id="rec-charts" title="Verlauf" hint={`${d.range} Tage · Klick = Tag öffnen`}>
        <Panel title="HRV Nacht" w={6} info="Punkte = Nacht · Linie = Ø 7 T · gestrichelt = Median 3 T (Gate) · Band = Median 30 T ± 1 MAD (skaliert)">
          <TimeChart days={days} markDay={d.day} onDay={go} height={220} band={{ lo: hrvLo, hi: hrvHi, color: C.hrv, label: 'Basis ± 1 SD' }}
            series={[
              { key: 'hrv', label: 'Nacht', color: C.hrv, values: col('hrv'), kind: 'dots' },
              { key: 'hrv7', label: 'Ø 7 T', color: C.hrv, values: col('hrv7'), width: 2.5 },
              { key: 'hrv3', label: 'Median 3 T', color: 'var(--tx2)', values: col('hrv3'), dashed: true, width: 1.5 },
              { key: 'hrvBase', label: 'Basis 30 T', color: C.base, values: col('hrvBase'), width: 1, dashed: true, hideInLegend: true },
            ]} yFmt={v => `${Math.round(v)}`} />
        </Panel>
        <Panel title="Ruhepuls" w={6} info="Punkte = Morgen · Linie = Ø 7 T · rot gestrichelt = Flag-Grenze (Basis + 4)">
          <TimeChart days={days} markDay={d.day} onDay={go} height={220}
            series={[
              { key: 'rhr', label: 'Morgen', color: C.rhr, values: col('rhr'), kind: 'dots' },
              { key: 'rhr7', label: 'Ø 7 T', color: C.rhr, values: col('rhr7'), width: 2.5 },
              { key: 'rhrBase', label: 'Basis 30 T', color: C.base, values: col('rhrBase'), dashed: true, width: 1.2 },
              { key: 'rhrLim', label: 'Flag-Grenze', color: 'var(--r)', values: rhrLimit, dashed: true, width: 1, opacity: 0.6 },
            ]} yFmt={v => `${Math.round(v)}`} />
        </Panel>
        <Panel title="Schlaf" w={12} info={hasStages ? 'Balken = Phasen pro Nacht · Linie = Ø 7 T · gestrichelt = Basis 30 T · rot = Flag-Grenze (Basis − 45)' : 'Linie = Ø 7 T'}>
          <TimeChart days={days} markDay={d.day} onDay={go} height={240} yFmt={v => fmt.dur(v)} zeroLeft
            series={[
              ...(hasStages ? [
                { key: 'deep', label: 'Tief', color: C.deep, values: col('deep'), kind: 'stack' as const },
                { key: 'core', label: 'Kern', color: C.core, values: col('core'), kind: 'stack' as const, opacity: 0.55 },
                { key: 'rem', label: 'REM', color: C.rem, values: col('rem'), kind: 'stack' as const },
                { key: 'awake', label: 'Wach', color: C.awake, values: col('awake'), kind: 'stack' as const, opacity: 0.7 },
              ] : [{ key: 'sleep', label: 'Schlaf', color: C.sleep, values: col('sleep'), kind: 'bar' as const }]),
              { key: 'sleep7', label: 'Ø 7 T', color: 'var(--tx)', values: col('sleep7'), width: 2 },
              { key: 'sleepBase', label: 'Basis 30 T', color: C.base, values: col('sleepBase'), dashed: true, width: 1.2 },
              { key: 'sleepLim', label: 'Flag-Grenze', color: 'var(--r)', values: sleepLimit, dashed: true, width: 1, opacity: 0.6 },
              { key: 'eff', label: 'Effizienz', color: 'var(--tx3)', values: col('eff'), kind: 'dots', opacity: 0, fmt: v => `${Math.round(v)} %`, hideInLegend: true },
            ]} />
        </Panel>
        <Panel title="HRV vs. Ruhepuls" w={6} info="Ø 7 T · gegenläufig = typisches Ermüdungsmuster">
          <TimeChart days={days} markDay={d.day} onDay={go} height={200}
            series={[
              { key: 'hrv7', label: 'HRV Ø 7 T (ms)', color: C.hrv, values: col('hrv7'), width: 2.5 },
              { key: 'rhr7', label: 'Ruhepuls Ø 7 T (bpm)', color: C.rhr, values: col('rhr7'), width: 2.5, axis: 'right' },
            ]} yFmt={v => `${Math.round(v)}`} />
        </Panel>
        <Panel title="Belastung → HRV" w={6} info="Balken = TRIMP des Tages (rechts) · Linie = HRV Ø 7 T (links)">
          <TimeChart days={days} markDay={d.day} onDay={go} height={200}
            series={[
              { key: 'trimp', label: 'TRIMP', color: C.load, values: col('trimp'), kind: 'bar', axis: 'right', opacity: 0.6 },
              { key: 'hrv7', label: 'HRV Ø 7 T', color: C.hrv, values: col('hrv7'), width: 2.5 },
            ]} yFmt={v => `${Math.round(v)}`} />
        </Panel>
        {hasBed && (
          <Panel title="Zubettgehen" w={hasHrvRange ? 6 : 12} info="Punkte = Uhrzeit · Linie = Ø 7 T · gestrichelt = Basis 30 T">
            <TimeChart days={days} markDay={d.day} onDay={go} height={200} yFmt={clockFmt}
              series={[
                { key: 'bed', label: 'Zubettgehen', color: C.bed, values: col('bed'), kind: 'dots' },
                { key: 'bed7', label: 'Ø 7 T', color: C.bed, values: col('bed7'), width: 2.5 },
                { key: 'bedBase', label: 'Basis 30 T', color: C.base, values: col('bedBase'), dashed: true, width: 1.2 },
              ]} />
          </Panel>
        )}
        {hasHrvRange && (
          <Panel title="HRV-Spannweite" w={hasBed ? 6 : 12} info="Band = Min–Max des Tages · Nacht vs. Tag-Mittel">
            <TimeChart days={days} markDay={d.day} onDay={go} height={200} band={{ lo: col('hrvMin'), hi: col('hrvMax'), color: C.hrv, label: 'Min–Max' }}
              series={[
                { key: 'hrv', label: 'Nacht Ø', color: C.hrv, values: col('hrv'), width: 1.5 },
                { key: 'hrvDay', label: 'Tag Ø', color: 'var(--b)', values: col('hrvDay'), width: 1.5 },
              ]} />
          </Panel>
        )}
      </Row>

      <Row id="rec-corr" title="Zusammenhänge" hint={`${d.range} Tage · weiß = letzte 7 Tage`}>
        {d.correlations.map(c => (
          <Panel key={c.key} w={3} title={c.title} info={`Pearson r über ${d.range} Tage · x ${c.xLabel}, y ${c.yLabel}`}
            tools={<span className="num text-xs text-tx2">r {c.r == null ? '–' : fmt.num(c.r, 2)} · n {c.n}</span>}>
            <Scatter points={c.points} xFmt={corrFmt(c.key, 'x')} yFmt={corrFmt(c.key, 'y')} highlight={d.day} height={180}
              color={c.key.startsWith('load') ? C.load : c.key === 'bedSleep' ? C.bed : C.sleep} />
            <div className="text-xs text-tx2">
              <span className="font-semibold text-tx">{c.text}</span> · x {c.xLabel}, y {c.yLabel}. Weiß = letzte 7 Tage.
              {c.split && c.split.hard != null && c.split.easy != null && (
                <div className="mt-1">Nach harten Tagen (TRIMP ≥ {Math.round(c.split.threshold)}): <span className="num text-tx">{fmt.num(c.split.hard, 1)}</span> vs.
                  {' '}<span className="num text-tx">{fmt.num(c.split.easy, 1)}</span> sonst ({c.split.nHard}/{c.split.nEasy} Tage).</div>
              )}
            </div>
          </Panel>
        ))}
        <Panel title="Wochentags-Muster" w={12} info={`Mittel je Wochentag über ${d.range} Tage · Balken relativ zum besten/schlechtesten Wochentag`}>
          <WeekdayTable rows={d.weekday} />
        </Panel>
      </Row>

      <Row id="rec-explain" title="So funktioniert das Readiness-Gate" defaultOpen={false}>
        <Panel w={12}>
          <div className="md text-[13px]">
            <p>Drei Recovery-Flags, jedes nur mit Daten bis zum jeweiligen Tag:</p>
            <ul>
              <li><strong>HRV</strong>: Median der letzten 3 Nächte als robuster z-Wert (Median ± MAD) gegen die {g?.thresholds.baseDays ?? 30} Tage davor. Flag bei z ≤ {g?.thresholds.hrvZ ?? -1}. z ≥ {g?.thresholds.hrvZHigh ?? 2} ist kein Flag, nur ein Prüfhinweis.</li>
              <li><strong>Ruhepuls</strong>: Ø 7 Tage minus Ø 30 Tage, nur über vorhandene Tage (fehlende Tage, z. B. heute noch nicht synchronisiert, werden markiert; unter 4 von 7 Tagen kein Urteil). Flag ab +{g?.thresholds.rhrDelta ?? 4} bpm.</li>
              <li><strong>Schlaf</strong>: Ø 7 Tage minus Ø 30 Tage. Flag bei ≤ {g?.thresholds.sleepDebt ?? -45} min/Nacht. Nächte ≤ 60 min zählen als fehlend.</li>
            </ul>
            <p>Verdict = Anzahl Flags: 0 <strong>Bereit</strong>, 1 <strong>Vorsicht</strong> (keine neue harte Einheit, auf aerob deckeln), 2+ <strong>Erholen</strong> (locker/Ruhetag, keine Qualität). Vergangene Tage sind eingefroren (daily_readiness), heute wird live beurteilt. TRIMP = Banister aus Sekunden-HF.</p>
          </div>
        </Panel>
      </Row>
    </div>
  );
}

function WeekdayTable({ rows }: { rows: WeekdayRow[] }) {
  const cols: { k: keyof WeekdayRow; label: string; f: (v: number) => string; color: string; higherGood: boolean }[] = [
    { k: 'sleep', label: 'Schlaf', f: v => fmt.dur(v), color: C.sleep, higherGood: true },
    { k: 'hrv', label: 'HRV', f: v => fmt.int(v), color: C.hrv, higherGood: true },
    { k: 'rhr', label: 'Ruhepuls', f: v => fmt.int(v), color: C.rhr, higherGood: false },
    { k: 'bed', label: 'Zubett', f: clockFmt, color: C.bed, higherGood: false },
    { k: 'trimp', label: 'TRIMP', f: v => fmt.int(v), color: C.load, higherGood: true },
  ];
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[13px] min-w-[460px]">
        <thead><tr className="text-tx3 text-xs"><th className="text-left font-semibold py-1">Tag</th>
          {cols.map(c => <th key={c.k} className="text-left font-semibold py-1">{c.label}</th>)}</tr></thead>
        <tbody>
          {rows.map(r => (
            <tr key={r.wd} className="border-t border-ln">
              <td className="py-1.5 font-semibold">{r.wd}</td>
              {cols.map(c => {
                const vals = rows.map(x => x[c.k] as number | null).filter((v): v is number => v != null);
                const v = r[c.k] as number | null;
                const lo = Math.min(...vals), hi = Math.max(...vals);
                const pct = v == null || hi === lo ? 0.5 : (v - lo) / (hi - lo);
                return (
                  <td key={c.k} className="py-1.5 pr-3">
                    <div className="flex items-center gap-2">
                      <span className="num w-12">{v == null ? '–' : c.f(v)}</span>
                      <div className="h-1.5 flex-1 min-w-[40px] rounded-[2px] bg-s3"><div className="h-full rounded-[2px]" style={{ width: `${15 + pct * 85}%`, background: c.color }} /></div>
                    </div>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
