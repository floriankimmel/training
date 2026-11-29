// Small presentation pieces for the Einheiten screens (list + detail). No domain rules.
import { sportStyle, fmt, type Tone } from '../ui';

export type Sport = 'run' | 'bike' | 'strength' | 'other';

/** Sport glyph in a tinted square. */
export function SportGlyph({ sport, size = 32 }: { sport: string; size?: number }) {
  const st = sportStyle(sport === 'other' ? 'walking' : sport);
  return (
    <span className="inline-flex items-center justify-center rounded-[3px] shrink-0"
      style={{ width: size, height: size, fontSize: size * 0.5, background: `color-mix(in srgb, ${st.color} 18%, transparent)` }}
      title={st.label}>{st.glyph}</span>
  );
}

export function sportColor(sport: string): string {
  return sportStyle(sport === 'other' ? 'walking' : sport).color;
}

/** Mini vertical bars; last bar = this session, highlighted. */
export function SparkBars({ values, color, height = 26 }: { values: (number | null)[]; color: string; height?: number }) {
  const nums = values.map(v => v ?? 0);
  const max = Math.max(1e-9, ...nums);
  return (
    <div className="flex items-end gap-[3px]" style={{ height }} title={values.map(v => (v == null ? '–' : fmt.num(v))).join(' · ')}>
      {nums.map((v, i) => (
        <span key={i} className="w-[7px] rounded-[2px]"
          style={{ height: `${Math.max(8, (v / max) * 100)}%`, background: color, opacity: i === nums.length - 1 ? 1 : 0.45 }} />
      ))}
    </div>
  );
}

export interface ZoneRow { zone: string; label: string; lo: number; hi: number; secs: number; pct: number; }

export function ratingChip(rating: string | null, tone: Tone) {
  if (!rating) return null;
  const cls: Record<Tone, string> = { g: 'bg-gt text-g', y: 'bg-yt text-y', r: 'bg-rt text-r', b: 'bg-bt text-b', v: 'bg-vt text-v', o: 'bg-ot text-o', c: 'bg-ct text-c', n: 'bg-s3 text-tx2' };
  return <span className={`chip ${cls[tone]}`} title="Bewertung aus dem Feedback">{rating}</span>;
}
