// Side drawer for one calendar day: readiness, metrics, Einheiten, activities, feedback, plan text.
// Sets data-modal-open while open so global vim keys stand back; Esc / backdrop closes (Calendar owns keys).
import { COMPLIANCE } from '../kit/compliance';
import { Chip, Md, fmt, sportStyle, verdictTone } from '../ui';
import { link } from './Cards';
import type { CalDay, CalOverlay, CalRace } from './types';

function Metric({ label, value, unit }: { label: string; value: string; unit?: string }) {
  return (
    <div className="flex flex-col bg-s2 rounded-[3px] px-2 py-1.5">
      <span className="text-[10px] text-tx3">{label}</span>
      <span className="num text-[15px] text-tx">{value}{unit && value !== '–' && <span className="text-[11px] text-tx3 font-normal"> {unit}</span>}</span>
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-1.5">
      <h3 className="lbl uppercase">{title}</h3>
      {children}
    </section>
  );
}

export default function DayDrawer({ day, week: y, race, overlays, onClose, vars }: {
  day: CalDay | null; week: { year: number; week: number } | null; race?: CalRace; overlays: CalOverlay[]; onClose: () => void; vars: string;
}) {
  const open = day != null;
  const m = day?.metrics;
  return (
    <>
      <div className={`fixed inset-0 z-40 bg-black/50 transition-opacity ${open ? 'opacity-100' : 'opacity-0 pointer-events-none'}`} onClick={onClose} />
      <aside data-modal-open={open ? '' : undefined} aria-hidden={!open}
        className={`fixed inset-y-0 right-0 z-50 w-[min(460px,100vw)] bg-s1 border-s border-ln shadow-card overflow-y-auto transition-transform ${open ? '' : 'translate-x-full'}`}>
        {day && (
          <div className="flex flex-col gap-4 p-4">
            <div className="flex items-start gap-2">
              <div className="flex-1 min-w-0">
                <div className="text-[16px] font-semibold text-tx">{fmt.day(day.date)} {day.date.slice(0, 4)}</div>
                <div className="text-[11px] text-tx3">KW {y?.week}{day.trimp != null ? ` · TRIMP ${day.trimp}` : ''}</div>
              </div>
              {day.readiness?.verdict && <Chip tone={verdictTone(day.readiness.verdict)}>{day.readiness.verdict}</Chip>}
              <button type="button" className="btn2 min-h-7! px-2! text-xs!" onClick={onClose} title="Schließen (Esc)">✕</button>
            </div>
            {day.readiness?.reasons.length ? <div className="text-[12px] text-tx2 -mt-3">{day.readiness.reasons.join(' · ')}</div> : null}
            {race && <div className="chip bg-ot text-o">🏁 {race.name} · {race.outcome}{race.distanceKm ? ` · ${fmt.km(race.distanceKm)} km` : ''}{race.vertHm ? ` · ${race.vertHm} hm` : ''}</div>}
            {overlays.map((o, i) => (
              <div key={i} className={`text-[12px] border-s-2 ps-2 ${o.kind === 'injury' ? 'border-r text-r' : 'border-v text-v'}`}>
                {o.label}{o.notes && <div className="text-tx3">{o.notes}</div>}
              </div>
            ))}

            <Section title="Erholung & Ernährung">
              <div className="grid grid-cols-3 gap-1.5">
                <Metric label="Schlaf" value={m?.sleepMin != null ? fmt.dur(m.sleepMin) : '–'} unit="h" />
                <Metric label="HRV" value={fmt.int(m?.hrv)} unit="ms" />
                <Metric label="Ruhepuls" value={fmt.int(m?.rhr)} unit="bpm" />
                <Metric label="Gewicht" value={fmt.num(m?.bodyKg)} unit="kg" />
                <Metric label="kcal (Vortag)" value={fmt.int(m?.kcal)} />
                <Metric label="Protein" value={m?.proteinGkg != null ? fmt.num(m.proteinGkg, 1) : fmt.int(m?.proteinG)} unit={m?.proteinGkg != null ? 'g/kg' : 'g'} />
              </div>
            </Section>

            <Section title="Plan">
              {day.einheiten.length ? day.einheiten.map((e, i) => {
                const s = sportStyle(e.kind);
                return (
                  <div key={i} className="flex items-center gap-2 text-[13px]">
                    <span className="w-1 h-5 rounded-sm" style={{ background: s.color }} />
                    <span className={`flex-1 truncate ${e.cancelled ? 'line-through text-tx3' : 'text-tx'}`}>{e.title}</span>
                    <span className="num text-tx2">{e.duration}</span>
                    {e.compliance && <span className="chip px-1.5! text-[11px]!" style={{ color: COMPLIANCE[e.compliance].color, background: `color-mix(in srgb, ${COMPLIANCE[e.compliance].color} 15%, transparent)` }}>
                      {COMPLIANCE[e.compliance].label.split(' (')[0]}{e.compliancePct != null ? ` ${e.compliancePct}%` : ''}
                    </span>}
                  </div>
                );
              }) : <div className="text-[12px] text-tx3">Nichts geplant.</div>}
            </Section>

            <Section title="Aktivitäten">
              {day.activities.length ? (
                <table className="w-full text-[13px]">
                  <tbody>
                    {day.activities.map(a => {
                      const s = sportStyle(a.kind === 'other' ? a.sport : a.kind);
                      return (
                        <tr key={a.id} className="border-t border-ln">
                          <td className="py-1.5 w-1"><span className="block w-1 h-5 rounded-sm" style={{ background: s.color }} /></td>
                          <td className="py-1.5 pl-2"><a href={link(`/workouts/${a.id}`, vars)} className="text-tx hover:text-b">{s.label}</a>{a.extra && <span className="text-c text-[11px]"> · ungeplant</span>}</td>
                          <td className="py-1.5 num text-tx3">{a.start}</td>
                          <td className="py-1.5 num text-right text-tx2">{fmt.dur(a.min)}</td>
                          <td className="py-1.5 num text-right text-tx2">{a.km ? `${fmt.km(a.km)} km` : ''}</td>
                          <td className="py-1.5 num text-right text-tx3">{a.avgHr ? `${a.avgHr} bpm` : ''}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              ) : <div className="text-[12px] text-tx3">Keine Aktivität erfasst.</div>}
            </Section>

            {day.feedback.length > 0 && (
              <Section title="Feedback">
                {day.feedback.map((f, i) => (
                  <div key={i} className="flex flex-col gap-1 bg-s2 rounded-[3px] p-2">
                    <div className="flex items-center gap-2 text-[13px] text-tx"><span className="flex-1 truncate">{f.title}</span>{f.rating && <Chip tone="b">{f.rating}</Chip>}</div>
                    {f.summary && <p className="text-[12px] text-tx2 leading-snug">{f.summary}</p>}
                  </div>
                ))}
              </Section>
            )}

            {day.planMd && (
              <Section title="Plantext">
                <Md text={day.planMd} className="text-[13px]!" />
              </Section>
            )}

            {y && <a href={link(`/plan?year=${y.year}&week=${y.week}&day=${day.date}`, vars)} className="btn2 self-start text-xs!">Woche öffnen ↗</a>}
          </div>
        )}
      </aside>
    </>
  );
}
