// Today: the day's call + three readiness signals + what's waiting + context cards.
// Payload: training/views/today.py.
import { Card, Chip, Dot, Empty, Grid, Md, Meter, Sparkline, fmt, sportStyle, type Tone } from '../ui';

interface Einheit { kind: string; title: string; duration: string; minutes: number | null; }
interface Act { id: number; sport: string; kind: string; day: string; time?: string; km: number | null; min: number | null; avgHr: number | null; vert: number | null; pace: number | null; rating?: string | null; }
interface DayRow { date: string; einheiten: Einheit[]; actual: Act[]; status: 'done' | 'missed' | 'today' | 'planned' | 'rest'; feedback: boolean; }
interface Readiness {
  day: string; verdict: 'GREEN' | 'AMBER' | 'RED' | null;
  hrv_flag: boolean | null; rhr_flag: boolean | null; sleep_flag: boolean | null;
  hrv_3d: number | null; hrv_base: number | null; hrv_z: number | null;
  rhr_7d: number | null; rhr_base: number | null; rhr_missing: string[]; sleep_7d: number | null; sleep_30d: number | null;
  reasons: string[]; notes: string[];
}
interface Waiting { kind: string; tone: Tone; title: string; text: string; action?: string; actionLabel?: string; }
export interface TodayData {
  today: string; year: number; week: number;
  call: 'TRAINIEREN' | 'ANPASSEN' | 'ERHOLEN' | 'RUHETAG' | 'ERLEDIGT'; callText: string;
  readiness: Readiness | null; metricsDay: string | null;
  lastNight: { day: string; sleepMin: number | null; hrv: number | null; rhr: number | null } | null;
  todayEinheiten: Einheit[]; todayActual: Act[]; todayBody: string;
  next: (Einheit & { date: string }) | null; days: DayRow[]; philosophy: string; hasPlan: boolean;
  weekTotals: { plannedRunMin: number; doneRunMin: number; doneKm: number; doneVert: number; sessionsPlanned: number; sessionsDone: number };
  lastSession: Act | null; waiting: Waiting[]; watch: string[]; statusUpdated: string | null;
  load: { acwr: number | null; acute: number; chronic: number; monotony: number | null; strain: number | null; monotonyHigh: number; last7: { day: string; trimp: number }[] } | null;
  weight: { latest_kg: number | null; avg_7d: number | null; delta_7d: number | null; delta_28d: number | null; warning: string | null; series: { day: string; kg: number }[] } | null;
  nutrition: { date: string; kcal: number | null; protein: number | null; carbs: number | null; fat: number | null }[];
  race: { name: string; date: string; daysToGo: number | null; distanceKm: number | null; vertHm: number | null; goal: string | null } | null;
  phase: { phase: string; longRun: string; vertTarget: number | null; focus: string } | null;
  injuries: { title: string; status: string }[];
}

const CALL_TONE: Record<TodayData['call'], Tone> = { TRAINIEREN: 'g', ANPASSEN: 'y', ERHOLEN: 'r', RUHETAG: 'v', ERLEDIGT: 'b' };
const CALL_WORD: Record<TodayData['call'], string> = { TRAINIEREN: 'TRAIN', ANPASSEN: 'ANPASSEN', ERHOLEN: 'ERHOLEN', RUHETAG: 'RUHE', ERLEDIGT: 'ERLEDIGT' };

const ask = (message: string, autoSend = true) => document.dispatchEvent(new CustomEvent('coach-ask', { detail: { message, autoSend } }));

function Signal({ flag, value, label, sub }: { flag: boolean | null; value: string; label: string; sub: string }) {
  const tone: Tone = flag == null ? 'n' : flag ? 'y' : 'g';
  return (
    <div className="flex items-center gap-3 rounded-xl bg-s2 px-3 py-2.5">
      <span className={`w-7 h-7 shrink-0 rounded-full grid place-items-center text-sm ${tone === 'g' ? 'bg-gt text-g' : tone === 'y' ? 'bg-yt text-y' : 'bg-s3 text-tx3'}`}>
        {flag == null ? '–' : flag ? '!' : '✓'}
      </span>
      <span className="num text-2xl leading-none">{value}</span>
      <span className="ml-auto text-right">
        <span className="block text-sm text-tx2">{label}</span>
        <span className="block font-mono text-[10px] text-tx3">{sub}</span>
      </span>
    </div>
  );
}

const STATUS_STYLE: Record<DayRow['status'], { cls: string; text: string; tone: Tone }> = {
  done: { cls: 'border-ln', text: '✓ erledigt', tone: 'g' },
  missed: { cls: 'border-dashed border-r/50', text: '✗ verpasst', tone: 'r' },
  today: { cls: 'border-tx/50', text: 'heute', tone: 'n' },
  planned: { cls: 'border-dashed border-ln2', text: 'geplant', tone: 'n' },
  rest: { cls: 'border-dashed border-ln', text: 'Ruhe', tone: 'n' },
};

function lastMetrics(a: Act): [string, string][] {
  const out: [string, string][] = [['Zeit', fmt.dur(a.min)]];
  if (a.km) out.push(['Distanz', `${fmt.km(a.km)} km`]);
  if (a.kind === 'run' && a.pace) out.push(['Pace', fmt.pace(a.pace)]);
  if (a.avgHr) out.push(['Ø HF', String(a.avgHr)]);
  if (a.vert && out.length < 3) out.push(['hm', String(Math.round(a.vert))]);
  return out.slice(0, 3);
}

export default function Today({ d }: { d: TodayData }) {
  const tone = CALL_TONE[d.call];
  const r = d.readiness;
  const n0 = (v: number | null | undefined) => (v == null ? '–' : Math.round(v).toString());
  const runPct = d.weekTotals.plannedRunMin ? Math.round((d.weekTotals.doneRunMin / d.weekTotals.plannedRunMin) * 100) : null;
  const kgSeries = d.weight?.series.map(p => p.kg) ?? [];
  const nutLogged = d.nutrition.filter(n => n.kcal != null);
  const avg = (xs: (number | null)[]) => { const v = xs.filter((x): x is number => x != null); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; };

  return (
    <div className="flex flex-col gap-5">
      {/* ---------- the call ---------- */}
      <section className="rise rounded-3xl border border-ln bg-s1 p-6 md:p-8 grid gap-8 lg:grid-cols-[1.25fr_1fr]"
        style={{ background: `linear-gradient(160deg, color-mix(in srgb, var(--${tone === 'n' ? 'tx3' : tone}) 9%, var(--s1)), var(--s1) 55%)` }}>
        <div className="flex flex-col gap-5 min-w-0">
          <div className="flex flex-wrap items-center gap-3">
            <span className="lbl text-tx!">Heute</span>
            <span className="lbl">{fmt.day(d.today)} · KW {d.week}</span>
            {r?.verdict && <Chip tone={tone}>Readiness {r.verdict}</Chip>}
          </div>
          <div>
            <div className={`num font-bold leading-[.85] text-[clamp(56px,11vw,128px)] text-${tone === 'n' ? 'tx' : tone}`}>{CALL_WORD[d.call]}</div>
            <p className="mt-3 text-lg text-tx2">{d.callText}</p>
          </div>

          {d.todayEinheiten.length > 0 ? (
            <ul className="flex flex-col gap-2">
              {d.todayEinheiten.map((e, i) => {
                const s = sportStyle(e.kind);
                const done = d.todayActual.some(a => a.kind === e.kind);
                return (
                  <li key={i} className="flex items-center gap-3 rounded-xl border border-ln bg-s2/60 px-4 py-3">
                    <span className="w-1 self-stretch rounded-full" style={{ background: s.color }} />
                    <div className="min-w-0 flex-1">
                      <div className="text-[11px] font-semibold tracking-[.14em] uppercase" style={{ color: s.color }}>{s.label}</div>
                      <div className="font-semibold truncate">{e.title}</div>
                    </div>
                    <span className="num text-xl text-tx2">{e.duration}</span>
                    {done && <Chip tone="g">✓</Chip>}
                  </li>
                );
              })}
            </ul>
          ) : (
            <Empty>{d.hasPlan ? 'Heute nichts geplant.' : `Kein Plan für KW ${d.week}.`}</Empty>
          )}

          {d.todayActual.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {d.todayActual.map(a => (
                <a key={a.id} href={`/workouts/${a.id}`} className="chip bg-gt text-g hv">
                  ✓ {sportStyle(a.kind).label} {fmt.dur(a.min)}{a.km ? ` · ${fmt.km(a.km)} km` : ''}{a.avgHr ? ` · Ø${a.avgHr}` : ''}
                </a>
              ))}
            </div>
          )}

          <div className="flex flex-wrap gap-3">
            <a href="/plan" className="btn">Plan öffnen →</a>
            <button type="button" className="btn2" onClick={() => ask(`Erkläre meine heutige Einheit (${d.todayEinheiten.map(e => e.title).join(', ') || 'keine'}) und ob sie bei Readiness ${r?.verdict ?? 'unbekannt'} passt. Kurz.`)}>Frag warum</button>
            {d.todayBody && (
              <details className="w-full">
                <summary className="cursor-pointer text-sm text-tx2 underline underline-offset-4">Details der Einheit</summary>
                <Md text={d.todayBody} className="mt-3" />
              </details>
            )}
          </div>
        </div>

        <div className="flex flex-col gap-5 min-w-0 lg:border-l lg:border-ln lg:pl-8">
          <div className="flex flex-col gap-2">
            <span className="lbl">Warum · drei Signale {d.metricsDay && <span className="normal-case tracking-normal font-mono">· {d.metricsDay}</span>}</span>
            {r ? (
              <>
                <Signal flag={r.hrv_flag} value={`${n0(r.hrv_3d)} ms`} label="HRV 3 Tage" sub={`Basis ${n0(r.hrv_base)} · z ${r.hrv_z == null ? '–' : fmt.signed(r.hrv_z)}`} />
                <Signal flag={r.rhr_flag} value={`${n0(r.rhr_7d)} bpm`} label="Ruhepuls 7 Tage" sub={`Basis ${n0(r.rhr_base)}${r.rhr_missing.length ? ` · ${7 - r.rhr_missing.length}/7 T` : ''}`} />
                <Signal flag={r.sleep_flag} value={fmt.dur(r.sleep_7d)} label="Schlaf 7 Tage" sub={`30 Tage ${fmt.dur(r.sleep_30d)}`} />
                {r.notes.map(n => <p key={n} className="text-xs text-y">{n}</p>)}
              </>
            ) : <Empty>Keine Recovery-Daten.</Empty>}
            {d.lastNight && (
              <p className="text-xs text-tx3">Letzte Nacht: Schlaf {fmt.dur(d.lastNight.sleepMin)} · HRV {n0(d.lastNight.hrv)} · RHF {n0(d.lastNight.rhr)} · <a className="underline" href="/recovery">Erholung →</a></p>
            )}
          </div>

          <div className="flex flex-col gap-2">
            <div className="flex items-center gap-2">
              <span className="lbl text-tx!">Wartet auf dich</span>
              {d.waiting.length > 0 && <span className="w-6 h-6 rounded-full bg-tx text-on grid place-items-center text-xs font-bold">{d.waiting.length}</span>}
            </div>
            {d.waiting.length === 0 && <p className="text-sm text-tx3">Nichts offen. 👌</p>}
            {d.waiting.map((w, i) => (
              <div key={i} className="rounded-xl border border-ln bg-s2/60 px-4 py-3 flex flex-col gap-1.5">
                <div className={`text-[10px] font-semibold tracking-[.14em] uppercase text-${w.tone}`}>{w.kind}</div>
                <div className="font-semibold leading-snug">{w.title}</div>
                <div className="text-sm text-tx2">{w.text}</div>
                {w.action && <button type="button" className="btn self-start min-h-8! text-[13px]! mt-1" onClick={() => ask(w.action!)}>{w.actionLabel ?? 'Los'}</button>}
              </div>
            ))}
          </div>

          {d.next && (
            <a href="/plan" className="hv flex items-center gap-3 rounded-xl border border-ln px-4 py-3">
              <span className="lbl">Nächste</span>
              <Dot className="shrink-0" />
              <span className="min-w-0">
                <span className="block font-semibold truncate">{fmt.day(d.next.date)} · {d.next.title}</span>
                <span className="block font-mono text-[11px] text-tx3">{d.next.duration}</span>
              </span>
              <span className="ml-auto text-tx3">›</span>
            </a>
          )}
        </div>
      </section>

      {/* ---------- week strip ---------- */}
      <Card title={`Woche KW ${d.week}`} 
        right={<a href="/plan" className="text-sm text-tx2 underline underline-offset-4">Plan →</a>}>
        <div className="grid grid-cols-7 gap-1.5 md:gap-2">
          {d.days.map(day => {
            const st = STATUS_STYLE[day.status];
            const first = day.einheiten.find(e => e.kind !== 'rest') ?? day.einheiten[0];
            const s = sportStyle(first?.kind ?? 'rest');
            const isToday = day.date === d.today;
            return (
              <a key={day.date} href={`/plan?year=${d.year}&week=${d.week}#${day.date}`}
                className={`hv rounded-xl border bg-s2/40 p-2 md:p-3 flex flex-col gap-1 min-w-0 ${st.cls} ${isToday ? 'ring-1 ring-tx/40' : ''}`}>
                <div className="flex items-baseline justify-between">
                  <span className={`lbl ${isToday ? 'text-tx!' : ''}`}>{fmt.day(day.date).split(' ')[0]}</span>
                  <span className="num text-tx3">{day.date.slice(8)}</span>
                </div>
                <div className="hidden md:block text-[10px] font-semibold tracking-[.12em] uppercase truncate" style={{ color: s.color }}>{s.label}</div>
                <div className="hidden md:block text-[13px] font-semibold leading-tight line-clamp-2">{first?.title ?? 'Ruhetag'}</div>
                <div className="md:hidden h-1.5 rounded-full" style={{ background: s.color }} />
                <div className={`text-[11px] truncate text-${st.tone === 'n' ? 'tx3' : st.tone}`}><span className="md:hidden">{st.text.split(' ')[0]}</span><span className="hidden md:inline">{st.text}{day.feedback ? ' · FB' : ''}</span></div>
              </a>
            );
          })}
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          <div className="flex flex-col gap-2">
            <div className="flex items-baseline justify-between"><span className="lbl">Lauf-Minuten</span><span className="num text-lg">{Math.round(d.weekTotals.doneRunMin)} / {d.weekTotals.plannedRunMin}</span></div>
            <Meter value={d.weekTotals.doneRunMin} max={Math.max(d.weekTotals.plannedRunMin, d.weekTotals.doneRunMin, 1)} tone="b" />
            {runPct != null && <span className="text-xs text-tx3">{runPct}% des Plans</span>}
          </div>
          <div className="flex flex-col gap-1"><span className="lbl">Einheiten</span><span className="num text-2xl">{d.weekTotals.sessionsDone} / {d.weekTotals.sessionsPlanned}</span><span className="text-xs text-tx3">Tage mit Aktivität / geplante Einheiten</span></div>
          <div className="flex flex-col gap-1"><span className="lbl">Lauf</span><span className="num text-2xl">{fmt.km(d.weekTotals.doneKm)} km · {Math.round(d.weekTotals.doneVert)} hm</span></div>
        </div>
      </Card>

      {/* ---------- context ---------- */}
      <Grid min={280}>
        <Card title="Belastung" hint="TRIMP · ACWR" right={<a href="/load" className="text-sm text-tx2 underline underline-offset-4">→</a>}>
          {d.load ? (
            <>
              <div className="flex items-end gap-6">
                <div><div className="lbl">ACWR</div><div className={`num text-4xl ${d.load.acwr == null ? '' : d.load.acwr > 1.5 ? 'text-r' : d.load.acwr > 1.3 || d.load.acwr < 0.8 ? 'text-y' : 'text-g'}`}>{d.load.acwr == null ? '–' : fmt.num(d.load.acwr, 2)}</div></div>
                <div><div className="lbl">Akut 7d</div><div className="num text-2xl">{fmt.int(d.load.acute)}</div></div>
                <div><div className="lbl">Chron./Wo</div><div className="num text-2xl">{fmt.int(d.load.chronic)}</div></div>
              </div>
              <div className="flex items-end gap-1 h-16">
                {d.load.last7.map(p => {
                  const mx = Math.max(1, ...d.load!.last7.map(x => x.trimp));
                  return <div key={p.day} className="flex-1 flex flex-col items-center gap-1" title={`${p.day}: ${p.trimp} TRIMP`}>
                    <div className="w-full rounded-t bg-b/80" style={{ height: `${(p.trimp / mx) * 48}px`, minHeight: p.trimp ? 2 : 0 }} />
                    <span className="font-mono text-[9px] text-tx3">{fmt.day(p.day).slice(0, 2)}</span>
                  </div>;
                })}
              </div>
              <p className="text-xs text-tx3">Monotonie {d.load.monotony == null ? '–' : fmt.num(d.load.monotony, 2)}{d.load.monotony != null && d.load.monotony > d.load.monotonyHigh ? ' ⚠' : ''} · Strain {fmt.int(d.load.strain)} · Sweet Spot ACWR 0,8–1,3</p>
            </>
          ) : <Empty>Keine Load-Daten.</Empty>}
        </Card>

        <Card title="Letzte Einheit" right={d.lastSession && <a href={`/workouts/${d.lastSession.id}`} className="text-sm text-tx2 underline underline-offset-4">→</a>}>
          {d.lastSession ? (
            <>
              <div className="flex items-center gap-2">
                <span className="text-[11px] font-semibold tracking-[.14em] uppercase" style={{ color: sportStyle(d.lastSession.kind).color }}>{sportStyle(d.lastSession.kind).label}</span>
                <span className="text-sm text-tx3">{fmt.day(d.lastSession.day)}</span>
                {d.lastSession.rating ? <Chip tone="g" className="ml-auto">{d.lastSession.rating}</Chip> : <Chip tone="b" className="ml-auto">kein Feedback</Chip>}
              </div>
              <div className="grid grid-cols-3 gap-3">
                {lastMetrics(d.lastSession).map(([l, v]) => <div key={l}><div className="lbl">{l}</div><div className="num text-2xl">{v}</div></div>)}
              </div>
            </>
          ) : <Empty>Keine Aktivität.</Empty>}
        </Card>

        <Card title="Gewicht" hint="7-Tage-Ø" right={<a href="/body" className="text-sm text-tx2 underline underline-offset-4">→</a>}>
          {d.weight ? (
            <>
              <div className="flex items-end gap-6">
                <div><div className="lbl">7d Ø</div><div className="num text-4xl">{fmt.num(d.weight.avg_7d)}<span className="text-base text-tx3"> kg</span></div></div>
                <div><div className="lbl">vs Vorwoche</div><div className={`num text-2xl ${d.weight.warning ? 'text-y' : ''}`}>{fmt.signed(d.weight.delta_7d)}</div></div>
                <div><div className="lbl">vs 28d</div><div className="num text-2xl">{fmt.signed(d.weight.delta_28d)}</div></div>
              </div>
              <Sparkline values={kgSeries} tone={d.weight.warning ? 'y' : 'v'} height={48} />
            </>
          ) : <Empty>Keine Gewichtsdaten.</Empty>}
        </Card>

        <Card title="Ernährung 7 Tage" hint={`${nutLogged.length}/7 geloggt`} right={<a href="/body" className="text-sm text-tx2 underline underline-offset-4">→</a>}>
          {nutLogged.length ? (
            <>
              <div className="flex items-end gap-6">
                <div><div className="lbl">Ø kcal</div><div className="num text-3xl">{fmt.int(avg(nutLogged.map(n => n.kcal)))}</div></div>
                <div><div className="lbl">Ø Protein</div><div className="num text-2xl">{fmt.int(avg(nutLogged.map(n => n.protein)))} g</div></div>
                <div><div className="lbl">Ø KH</div><div className="num text-2xl">{fmt.int(avg(nutLogged.map(n => n.carbs)))} g</div></div>
              </div>
              <div className="flex items-end gap-1 h-12">
                {d.nutrition.map(n => {
                  const mx = Math.max(1, ...d.nutrition.map(x => x.kcal ?? 0));
                  return <div key={n.date} className="flex-1 rounded-t bg-o/70" style={{ height: `${((n.kcal ?? 0) / mx) * 100}%` }} title={`${n.date}: ${fmt.int(n.kcal)} kcal`} />;
                })}
              </div>
            </>
          ) : <Empty>Nichts geloggt (kein Eintrag ≠ 0 kcal).</Empty>}
        </Card>

        <Card title="Saison" right={<a href="/season" className="text-sm text-tx2 underline underline-offset-4">→</a>}>
          {d.race ? (
            <div><div className="num text-5xl">{d.race.daysToGo}<span className="text-lg text-tx3"> Tage</span></div><div className="font-semibold">{d.race.name}</div><div className="text-sm text-tx3">{fmt.day(d.race.date)}{d.race.goal ? ` · Ziel ${d.race.goal}` : ''}</div></div>
          ) : <p className="text-sm text-tx2">Kein aktives Zielrennen.</p>}
          {d.phase && <p className="text-sm text-tx2"><span className="font-semibold text-tx">{d.phase.phase}</span> · LR {d.phase.longRun}{d.phase.vertTarget ? ` · ~${d.phase.vertTarget} hm` : ''}</p>}
          {d.injuries.map(i => <Chip key={i.title} tone="r">{i.title}</Chip>)}
        </Card>

        <Card title="Watch-Items" hint={d.statusUpdated ? `STATUS.md · ${d.statusUpdated}` : undefined}>
          {d.watch.length ? (
            <ul className="flex flex-col gap-2">
              {d.watch.map((w, i) => <li key={i}><Md text={w} className="text-[13px]! [&_p]:mb-0!" /></li>)}
            </ul>
          ) : <Empty>Keine Watch-Items in STATUS.md.</Empty>}
        </Card>
      </Grid>
    </div>
  );
}
