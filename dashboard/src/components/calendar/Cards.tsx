// Workout cards of one calendar day: planned Einheiten (with their matched activity) + unplanned activities.
import { COMPLIANCE } from '../kit/compliance';
import { fmt, sportStyle } from '../ui';
import type { CalActivity, CalDay, CalEinheit } from './types';

/** href that keeps ?range/&sport (`vars` = "range=..&sport=.." or ""). */
export function link(href: string, vars: string): string {
  return vars ? href + (href.includes('?') ? '&' : '?') + vars : href;
}

function Rating({ r }: { r?: string | null }) {
  if (!r) return null;
  return <span className="chip px-1! py-0! text-[10px]! bg-bt text-b shrink-0" title="Feedback-Bewertung">{r}</span>;
}

function Shell({ color, comp, href, title, children }: {
  color: string; comp: CalEinheit['compliance']; href?: string; title: string; children: React.ReactNode;
}) {
  const cls = 'group flex min-w-0 rounded-[3px] bg-s2 hover:bg-s3 overflow-hidden text-[11px] leading-tight';
  const body = (
    <>
      <span className="w-[3px] shrink-0" style={{ background: color }} />
      <span className="flex-1 min-w-0 px-1.5 py-1 flex flex-col gap-0.5">{children}</span>
      {comp && <span className="w-1.5 shrink-0" style={{ background: COMPLIANCE[comp].color }} title={COMPLIANCE[comp].label} />}
    </>
  );
  return href
    ? <a href={href} className={cls} title={title} onClick={e => e.stopPropagation()}>{body}</a>
    : <div className={cls} title={title}>{body}</div>;
}

function EinheitCard({ e, acts, vars, compact }: { e: CalEinheit; acts: CalActivity[]; vars: string; compact?: boolean }) {
  const s = sportStyle(e.kind);
  const act = acts.find(a => a.id === e.activityIds[0]);
  const comp = e.compliance;
  const doneTxt = e.doneMin != null ? fmt.dur(e.doneMin) : e.byFeedback ? 'Feedback' : null;
  return (
    <Shell color={s.color} comp={comp} href={act ? link(`/workouts/${act.id}`, vars) : undefined}
      title={`${s.label}: ${e.title}${e.duration ? ' — ' + e.duration : ''}${comp ? ' · ' + COMPLIANCE[comp].label : ''}${e.compliancePct != null ? ` (${e.compliancePct} %)` : ''}`}>
      <span className={`flex items-center gap-1 min-w-0 ${e.cancelled ? 'line-through text-tx3' : 'text-tx'}`}>
        <span className={`truncate ${compact ? '' : 'text-[12px]'}`}>{e.title}</span>
        <span className="flex-1" />
        <Rating r={e.rating} />
      </span>
      <span className="flex items-center gap-1 num font-normal text-tx3">
        <span>{e.minutes != null ? fmt.dur(e.minutes) : e.duration || s.label}</span>
        {doneTxt && <><span>→</span><span style={{ color: comp ? COMPLIANCE[comp].color : undefined }}>{doneTxt}</span></>}
        {act?.km != null && !compact && <span>· {fmt.km(act.km)} km</span>}
        {e.compliancePct != null && <span className="ml-auto">{e.compliancePct}%</span>}
      </span>
    </Shell>
  );
}

function ActivityCard({ a, vars, compact }: { a: CalActivity; vars: string; compact?: boolean }) {
  const s = sportStyle(a.kind === 'other' ? a.sport : a.kind);
  return (
    <Shell color={s.color} comp={a.compliance} href={link(`/workouts/${a.id}`, vars)}
      title={`${s.label} ${a.start} · ${fmt.dur(a.min)}${a.km ? ` · ${fmt.km(a.km)} km` : ''} · ungeplant`}>
      <span className="flex items-center gap-1 min-w-0 text-tx">
        <span className={`truncate ${compact ? '' : 'text-[12px]'}`}>{s.label}{a.km ? ` ${fmt.km(a.km)} km` : ''}</span>
        <span className="flex-1" />
        <Rating r={a.rating} />
      </span>
      <span className="flex items-center gap-1 num font-normal text-tx3">
        <span className="text-c">+</span><span>{fmt.dur(a.min)}</span>
        {!compact && a.hm ? <span>· {fmt.int(a.hm)} hm</span> : null}
        <span className="ml-auto">{a.start}</span>
      </span>
    </Shell>
  );
}

export function DayCards({ d, vars, compact }: { d: CalDay; vars: string; compact?: boolean }) {
  const extras = d.activities.filter(a => a.extra);
  return (
    <div className="flex flex-col gap-0.5 min-w-0">
      {d.einheiten.filter(e => e.kind !== 'rest').map((e, i) => <EinheitCard key={i} e={e} acts={d.activities} vars={vars} compact={compact} />)}
      {extras.map(a => <ActivityCard key={a.id} a={a} vars={vars} compact={compact} />)}
      {d.einheiten.some(e => e.kind === 'rest') && !extras.length && <span className="text-[10px] text-tx3 px-1">🛌 Ruhetag</span>}
    </div>
  );
}
