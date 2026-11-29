// Interval structure of a planned Einheit as a zone bar + segment list.
// Segments are parsed in Python (training/views/plan.py parse_segments); this only draws them.
import { fmt } from '../ui';

export interface Segment {
  label: string;
  zone: string;            // Z0..Z5
  minutes: number;         // total incl. rests
  bpm: string | null;      // "143–152"
  key: boolean;            // main effort
  repeats?: number;
  workMin?: number;
  restMin?: number;
  restZone?: string;
}

export interface ZoneInfo { name: string; label: string; lo: number; hi: number; }

const zoneVar = (z: string | null | undefined) => (z && /^Z[0-5]$/.test(z) ? `var(--${z.toLowerCase()})` : 'var(--z1)');

const minLabel = (m: number) => (m < 1 ? `${Math.round(m * 60)}s` : `${Math.round(m * 10) / 10}′`.replace('.', ','));

interface Block { zone: string; minutes: number; key: boolean; title: string; }

function blocks(segments: Segment[]): Block[] {
  const out: Block[] = [];
  for (const s of segments) {
    if (s.repeats && s.workMin != null && s.restMin != null) {
      for (let i = 0; i < s.repeats; i++) {
        out.push({ zone: s.zone, minutes: s.workMin, key: true, title: `${i + 1}/${s.repeats} · ${minLabel(s.workMin)} ${s.zone}${s.bpm ? ` (${s.bpm})` : ''}` });
        out.push({ zone: s.restZone ?? 'Z0', minutes: s.restMin, key: false, title: `Pause ${minLabel(s.restMin)} ${s.restZone ?? ''}` });
      }
    } else {
      out.push({ zone: s.zone, minutes: s.minutes, key: s.key, title: s.label + (s.bpm ? ` (${s.bpm} bpm)` : '') });
    }
  }
  return out;
}

export default function ZoneBar({ segments, zone, minutes, zones }: {
  segments: Segment[]; zone: string | null; minutes: number | null; zones: ZoneInfo[];
}) {
  const zoneLabel = (z: string) => zones.find(x => x.name === z)?.label ?? '';
  // Steady Einheit: one bar from the Intensity zone.
  if (!segments.length) {
    if (!zone) return null;
    const zi = zones.find(x => x.name === zone);
    return (
      <div className="flex flex-col gap-1.5">
        <div className="h-6 rounded-[3px] flex items-center px-3 text-[11px] font-bold text-on" style={{ background: zoneVar(zone) }}>
          {zone} · {zoneLabel(zone)}
        </div>
        <div className="flex justify-between font-mono text-[10px] text-tx3">
          <span>{zi ? `${zi.lo}–${zi.hi} bpm` : ''}</span>
          <span>{minutes != null ? fmt.dur(minutes) : ''}</span>
        </div>
      </div>
    );
  }
  const bs = blocks(segments);
  const total = bs.reduce((a, b) => a + b.minutes, 0) || 1;
  return (
    <div className="flex flex-col gap-3">
      <div>
        <div className="flex h-7 rounded-[3px] overflow-hidden gap-px bg-s3">
          {bs.map((b, i) => {
            const pct = (b.minutes / total) * 100;
            return (
              <div key={i} title={b.title}
                className="flex items-center justify-center text-[10px] font-bold text-on"
                style={{ width: `${Math.max(pct, 0.8)}%`, background: zoneVar(b.zone), opacity: b.key ? 1 : 0.55 }}>
                {pct > 10 ? b.zone : ''}
              </div>
            );
          })}
        </div>
        <div className="flex justify-between font-mono text-[10px] text-tx3 mt-1">
          <span>0</span><span>{fmt.dur(total)}</span>
        </div>
      </div>
      <div className="flex flex-col">
        {segments.map((s, i) => (
          <div key={i} className="flex items-center gap-3 border-t border-ln px-1 py-1 text-[13px] min-w-0">
            <span className="w-1.5 self-stretch rounded-full shrink-0" style={{ background: zoneVar(s.zone) }} />
            <span className="font-mono text-[11px] font-bold w-6 shrink-0" style={{ color: zoneVar(s.zone) }}>{s.zone}</span>
            <span className={`flex-1 min-w-0 truncate ${s.key ? 'text-tx font-semibold' : 'text-tx2'}`} title={s.label}>{s.label}</span>
            {s.bpm && <span className="hidden sm:inline font-mono text-[11px] text-tx3 shrink-0">{s.bpm} bpm</span>}
            <span className="font-mono text-[11px] text-tx3 w-10 text-right shrink-0">{minLabel(s.minutes)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
