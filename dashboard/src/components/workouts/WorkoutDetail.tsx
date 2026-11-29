// Einheit-Detail, workout-analysis board (payload: training/views/workout.py).
// Rows: Zusammenfassung (Stat) · Verlauf (synced chart, laps + zone bands) · Analyse (Runden, Zonen, Entkopplung,
// Plan-Erfüllung, Pausen) · Plan & Feedback.
import { useState } from 'react';
import { Row, Panel, Stat, BarGauge } from '../kit/Panel';
import { COMPLIANCE, type ComplianceKey } from '../kit/compliance';
import { Empty, Md, Chip, fmt, toneText, type Tone } from '../ui';
import { SportGlyph, ratingChip, sportColor, type Sport, type ZoneRow } from './shared';
import WorkoutChart, { type Series } from './WorkoutChart';

interface Lap {
  index: number; km: number | null; secs: number | null; avgHr: number | null; maxHr: number | null; pace: number | null;
  power: number | null; synthetic: boolean; tStart?: number; tEnd?: number;
}
interface Pause { atKm: number | null; startLocal: string; durSec: number; }
interface Neighbour { id: number; start: string; sport: Sport; }

export interface WorkoutDetailData {
  found: boolean; dbOk: boolean; id: number | string;
  start?: string; date?: string; sport?: Sport; sportLabel?: string; title?: string;
  summary?: {
    km: number | null; movingMin: number | null; elapsedMin: number | null; pausedSec: number | null;
    pace: number | null; speedKmh: number | null; avgHr: number | null; maxHr: number | null;
    avgPower: number | null; maxPower: number | null; avgCadence: number | null;
    hmUp: number | null; hmDown: number | null; kcal: number | null; trimp: number | null;
  };
  hrMax?: number;
  zones?: ZoneRow[]; zoneSport?: 'run' | 'bike';
  laps?: Lap[]; lapsCoverFull?: boolean; pauses?: Pause[];
  decoupling?: { pct: number; verdict: string; flat: boolean; ef1: number; ef2: number; goodPct: number; highPct: number } | null;
  series?: Series;
  plan?: { title: string; duration: string; body: string } | null;
  planDay?: string | null;
  compliance?: { plannedMin: number | null; doneMin: number | null; planned: boolean; status: ComplianceKey; pct: number | null };
  feedback?: { title: string; rating: string | null; ratingTone: Tone; summary: string | null; body: string } | null;
  prev?: Neighbour | null; next?: Neighbour | null;
}

const ZONE_TONE: Record<string, Tone> = { Z0: 'n', Z1: 'b', Z2: 'g', Z3: 'y', Z4: 'o', Z5: 'r' };
const decoTone = (pct: number, good: number, high: number): Tone => (pct < good ? 'g' : pct < high ? 'y' : 'r');
function NavLink({ n, dir, search }: { n: Neighbour | null | undefined; dir: 'prev' | 'next'; search: string }) {
  if (!n) return <span className="btn2 min-h-8! text-xs! opacity-40 pointer-events-none">{dir === 'prev' ? '← Vorherige' : 'Nächste →'}</span>;
  return (
    <a href={`/workouts/${n.id}${search}`} data-nav={dir} className="btn2 min-h-8! text-xs!" title={`${fmt.day(n.start)} ${n.start.slice(11, 16)} · ${dir === 'prev' ? 'h / [' : 'l / ]'}`}>
      {dir === 'prev' && '← '}<SportGlyph sport={n.sport} size={16} /> {fmt.day(n.start, false)}{dir === 'next' && ' →'}
    </a>
  );
}

/** `search` = current query string (global ?range=/?sport= from the list), kept on back/prev/next links. */
export default function WorkoutDetail({ data, search = '' }: { data: WorkoutDetailData; search?: string }) {
  const [selLap, setSelLap] = useState<number | null>(null);
  const back = `/workouts${search}`;

  if (!data.found || !data.summary) {
    return (
      <div className="flex flex-col gap-3">
        <a href={back} className="text-xs text-tx3 hover:text-tx">← Einheiten</a>
        <Empty>{data.dbOk ? `Keine Einheit mit ID ${data.id}.` : 'Datenbank nicht erreichbar.'}</Empty>
      </div>
    );
  }
  const s = data.summary, sport = data.sport!;
  const isRun = sport === 'run';
  const ask = () => document.dispatchEvent(new CustomEvent('coach-ask', { detail: { message: `/feedback ${data.date}`, autoSend: true } }));
  const laps = data.laps ?? [];
  const zones = data.zones ?? [];
  const hasZones = zones.some(z => z.secs > 0);
  const c = data.compliance;
  const cc = c ? COMPLIANCE[c.status] : null;
  const pauses = data.pauses ?? [];
  const pauseTotal = pauses.reduce((a, p) => a + p.durSec, 0);

  return (
    <div className="flex flex-col gap-3">
      {/* action strip (title lives in the toolbar breadcrumb) */}
      <div className="flex flex-wrap items-center gap-2 text-[13px]">
        <a href={back} className="text-tx3 hover:text-tx">← Einheiten</a>
        <span className="text-tx3">·</span>
        <SportGlyph sport={sport} size={20} />
        <span className="font-medium text-tx min-w-0 break-words">{data.title}</span>
        <span className="text-xs" style={{ color: sportColor(sport) }}>{data.sportLabel}</span>
        <span className="text-xs text-tx3 num">{fmt.day(data.date)} · {data.start!.slice(11, 16)}</span>
        {data.plan && <Chip tone="g">✓ geplant: {data.plan.duration || 'Einheit'}</Chip>}
        {data.feedback && ratingChip(data.feedback.rating, data.feedback.ratingTone)}
        <span className="flex-1" />
        <NavLink n={data.prev} dir="prev" search={search} />
        <NavLink n={data.next} dir="next" search={search} />
        <button type="button" className="btn min-h-8! text-xs!" onClick={ask}>Frag den Coach</button>
      </div>

      <Row id="wo-summary" title="Zusammenfassung" hint={`${data.sportLabel} · ${fmt.day(data.date)}`}>
        {s.km != null && <Stat w={2} title="Distanz" value={fmt.km(s.km, 2)} unit="km" />}
        <Stat w={2} title="Bewegt" value={fmt.dur(s.movingMin)} info="Bewegt = Timer-Zeit der .fit; gesamt = verstrichene Zeit"
          sub={s.elapsedMin != null ? `gesamt ${fmt.dur(s.elapsedMin)}${s.pausedSec ? ` · Pause ${fmt.secs(s.pausedSec)}` : ''}` : undefined} />
        {s.pace != null && <Stat w={2} title="Pace" value={fmt.pace(s.pace)} unit="/km" tone="b" />}
        {s.speedKmh != null && <Stat w={2} title="Tempo" value={fmt.num(s.speedKmh)} unit="km/h" tone="b" />}
        <Stat w={2} title="Ø HF" tone="r" value={fmt.int(s.avgHr)} unit="bpm" sub={s.maxHr ? `max ${s.maxHr} · HFmax ${data.hrMax}` : undefined} />
        <Stat w={2} title="TRIMP" tone="o" value={fmt.int(s.trimp)} sub="Banister, HF-Reserve" info="TRIMP aus 1-Hz-HF, Ruhe-HF = 30-Tage-Median (wie Load-Report)" />
        {(s.hmUp != null || s.hmDown != null) && <Stat w={2} title="Höhenmeter" value={`↑${fmt.int(s.hmUp)}`} unit="hm" sub={s.hmDown != null ? `↓ ${fmt.int(s.hmDown)} hm` : undefined} />}
        {s.avgPower != null && <Stat w={2} title="Leistung" value={fmt.int(s.avgPower)} unit="W" tone="v" sub={s.maxPower ? `max ${s.maxPower} W` : undefined} />}
        {s.avgCadence != null && <Stat w={2} title="Kadenz" value={fmt.int(isRun ? s.avgCadence * 2 : s.avgCadence)} unit={isRun ? 'spm' : 'rpm'} />}
        {s.kcal != null && <Stat w={2} title="Energie" value={fmt.int(s.kcal)} unit="kcal" />}
      </Row>

      {data.series && data.series.t.length > 1 && (
        <Row id="wo-chart" title="Verlauf" hint="~300 Punkte aus den Sekundendaten · Klick wählt Runde">
          <Panel w={12} title="HF · Pace · Höhe · Leistung"
            info={`Hintergrund im HF-Track = Zonen aus zones.md (${data.zoneSport === 'bike' ? 'Rad, vorläufig' : 'Laufen'}). Graue Streifen = Runden, orange = gewählte Runde. x = verstrichene Minuten.`}
            tools={selLap != null ? <button type="button" className="text-xs text-tx3 hover:text-tx" onClick={() => setSelLap(null)}>Runde {selLap + 1} ✕</button> : undefined}>
            <WorkoutChart s={data.series} laps={laps} zones={zones} showPace={sport === 'run' || sport === 'bike' || sport === 'other'}
              selLap={selLap} onLap={setSelLap} />
          </Panel>
        </Row>
      )}

      <Row id="wo-analysis" title="Analyse">
        {laps.length > 0 && (
          <Panel w={7} title={`Runden · ${laps.length}`} info={data.lapsCoverFull ? 'Klick auf eine Runde markiert sie im Verlauf' : 'Runden decken die Einheit nicht ganz ab · Klick markiert im Verlauf'}>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[460px] text-[13px]">
                <thead>
                  <tr className="text-left text-tx3 border-b border-ln">
                    {['#', 'km', 'Zeit', isRun ? 'Pace' : 'km/h', 'Ø HF', 'max HF', 'W'].map(h => <th key={h} className="font-normal py-1.5 pr-3">{h}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {laps.map(l => (
                    <tr key={l.index} onClick={() => setSelLap(selLap === l.index ? null : l.index)}
                      className={`border-b border-ln last:border-0 cursor-pointer hv ${l.synthetic ? 'text-tx3' : ''} ${selLap === l.index ? 'bg-ot' : ''}`}>
                      <td className="py-1 pr-3 num">{l.index + 1}{l.synthetic && <span title="aus Sekundendaten rekonstruiert (fehlende .fit-Runde)"> *</span>}</td>
                      <td className="py-1 pr-3 num">{fmt.km(l.km, 2)}</td>
                      <td className="py-1 pr-3 num">{fmt.secs(l.secs)}</td>
                      <td className="py-1 pr-3 num">{isRun ? fmt.pace(l.pace) : l.km && l.secs ? fmt.num(l.km / (l.secs / 3600)) : '–'}</td>
                      <td className="py-1 pr-3 num">{fmt.int(l.avgHr)}</td>
                      <td className="py-1 pr-3 num">{fmt.int(l.maxHr)}</td>
                      <td className="py-1 pr-3 num">{fmt.int(l.power)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {laps.some(l => l.synthetic) && <div className="text-xs text-tx3">* Rest der Einheit aus den Sekundendaten rekonstruiert (.fit-Runden unvollständig).</div>}
          </Panel>
        )}

        <Panel w={laps.length > 0 ? 5 : 6} title="Herzfrequenz-Zonen" info={`aus zones.md${data.zoneSport === 'bike' ? ' · Rad (vorläufig)' : ' · Laufen'} · Sekunden je Zone aus 1-Hz-HF`}>
          {!hasZones ? <Empty>Keine HF-Daten.</Empty> : (
            <BarGauge max={100} rows={zones.map(z => ({
              label: <span title={z.label} className="inline-block w-[88px]"><span className="num text-tx">{z.zone}</span> <span className="text-tx3 font-mono text-[11px]">{z.lo === 0 ? `≤${z.hi}` : z.hi >= 250 ? `${z.lo}+` : `${z.lo}–${z.hi}`}</span></span>,
              value: z.pct, tone: ZONE_TONE[z.zone] ?? 'b',
              text: z.secs ? `${fmt.secs(z.secs)} · ${fmt.num(z.pct, 0)} %` : '–',
            }))} />
          )}
          {hasZones && <div className="text-[11px] text-tx3">{zones.map(z => `${z.zone} ${z.label}`).join(' · ')}</div>}
        </Panel>

        {data.decoupling && (
          <Panel w={4} title="Aerobe Entkopplung" info={`Pa:HR, ohne erste 10′ · <${data.decoupling.goodPct}% gekoppelt (training/decoupling.py)`}>
            <div className="flex items-baseline gap-3">
              <span className={`num text-[34px] leading-none ${toneText(decoTone(data.decoupling.pct, data.decoupling.goodPct, data.decoupling.highPct))}`}>{fmt.signed(data.decoupling.pct)}%</span>
              <Chip tone={decoTone(data.decoupling.pct, data.decoupling.goodPct, data.decoupling.highPct)}>{data.decoupling.verdict}</Chip>
            </div>
            <div className="text-[13px] text-tx2">
              EF 1. Hälfte {fmt.num(data.decoupling.ef1, 2)} → 2. Hälfte {fmt.num(data.decoupling.ef2, 2)} m/min pro bpm.
              {!data.decoupling.flat && <span className="text-y"> Hügelig → nur grob aussagekräftig.</span>}
            </div>
            <div className="text-[11px] text-tx3">
              &lt;{data.decoupling.goodPct}% Basis hält · {data.decoupling.goodPct}–{data.decoupling.highPct}% grenzwertig · ≥{data.decoupling.highPct}% Drift (Basis, Hitze, Flüssigkeit, Fueling)
            </div>
          </Panel>
        )}

        {c && cc && (
          <Panel w={4} title="Plan-Erfüllung" info="Bewegte Minuten vs. geplante Minuten (training/compliance.py): 80–120 % erfüllt · 50–79 / 121–150 % teilweise · sonst stark abweichend">
            <div className="flex items-baseline gap-3">
              <span className="num text-[34px] leading-none" style={{ color: cc.color }}>{c.pct != null ? `${c.pct} %` : cc.short || '–'}</span>
              <span className="text-[13px]" style={{ color: cc.color }}>{cc.label}</span>
            </div>
            {c.planned && c.plannedMin ? (
              <BarGauge rows={[{ label: 'Minuten', value: c.doneMin ?? 0, marker: c.plannedMin, text: `${fmt.dur(c.doneMin)} / ${fmt.dur(c.plannedMin)}`, tone: c.status === 'green' ? 'g' : c.status === 'yellow' ? 'y' : 'o' }]} />
            ) : (
              <div className="text-[13px] text-tx3">{c.planned ? 'Geplant ohne Dauer → erledigt zählt als erfüllt.' : 'Für diesen Tag keine passende Einheit im Plan.'}</div>
            )}
          </Panel>
        )}

        {pauses.length > 0 && (
          <Panel w={4} title={`Pausen · ${pauses.length}× · ${fmt.secs(pauseTotal)}`} info="Lücken > 3 s in den Sekundendaten (Summe ≈ gesamt − bewegt)">
            <div className="flex flex-wrap gap-1.5">
              {pauses.slice(0, 40).map((p, i) => (
                <span key={i} className="chip bg-s3 text-tx2 font-mono" title={`Start ${p.startLocal}`}>
                  {p.atKm != null ? `km ${fmt.km(p.atKm, 1)}` : p.startLocal} · {fmt.secs(p.durSec)}
                </span>
              ))}
              {pauses.length > 40 && <span className="text-xs text-tx3">+{pauses.length - 40}</span>}
            </div>
          </Panel>
        )}
      </Row>

      <Row id="wo-plan" title="Plan & Feedback">
        <Panel w={6} title={data.plan ? `Geplant · ${data.plan.title}${data.plan.duration ? ` · ${data.plan.duration}` : ''}` : 'Geplant'}>
          {data.plan ? <Md text={data.plan.body || '_Kein Detail im Plan._'} className="text-[13px]!" />
            : data.planDay ? <Md text={data.planDay} className="text-[13px]!" />
              : <Empty>Für diesen Tag keine passende Einheit im Plan.</Empty>}
        </Panel>
        <Panel w={6} title="Feedback" tools={data.feedback ? ratingChip(data.feedback.rating, data.feedback.ratingTone) : undefined}>
          {data.feedback ? (
            <details className="group">
              <summary className="cursor-pointer list-none">
                {data.feedback.summary && <p className="text-[13px] text-tx mb-2">{data.feedback.summary}</p>}
                <span className="text-xs text-tx3 group-open:hidden">Ganzes Feedback anzeigen ▾</span>
              </summary>
              <Md text={data.feedback.body} className="mt-2 text-[13px]!" />
            </details>
          ) : (
            <div className="flex flex-col gap-2">
              <Empty>Noch kein Feedback für {fmt.day(data.date)}.</Empty>
              <button type="button" className="btn2 self-start" onClick={ask}>Feedback anfordern</button>
            </div>
          )}
        </Panel>
      </Row>
    </div>
  );
}
