// Shared UI kit. Every screen builds from these; tokens live in styles/global.css.
// Pure presentation — no domain rules (ADR 0001). Charts are plain SVG, no chart lib.
import type { ReactNode } from 'react';
import { marked } from 'marked';

export type Tone = 'g' | 'y' | 'r' | 'b' | 'v' | 'o' | 'c' | 'n';

const TONE_TEXT: Record<Tone, string> = {
  g: 'text-g', y: 'text-y', r: 'text-r', b: 'text-b', v: 'text-v', o: 'text-o', c: 'text-c', n: 'text-tx2',
};
const TONE_CHIP: Record<Tone, string> = {
  g: 'bg-gt text-g', y: 'bg-yt text-y', r: 'bg-rt text-r', b: 'bg-bt text-b', v: 'bg-vt text-v', o: 'bg-ot text-o', c: 'bg-ct text-c', n: 'bg-s3 text-tx2',
};
export const toneText = (t: Tone) => TONE_TEXT[t];
export const toneVar = (t: Tone) => (t === 'n' ? 'var(--tx3)' : `var(--${t})`);

/** Readiness verdict → tone. */
export function verdictTone(v: 'GREEN' | 'AMBER' | 'RED' | null | undefined): Tone {
  return v === 'GREEN' ? 'g' : v === 'AMBER' ? 'y' : v === 'RED' ? 'r' : 'n';
}

// ---------- layout ----------

export function PageHeader({ kicker, title, titleTone, right, children }: {
  kicker: ReactNode; title: ReactNode; titleTone?: Tone; right?: ReactNode; children?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-6 mb-6">
      <div className="min-w-0">
        <div className="lbl mb-1">{kicker}</div>
        <h1 className={`num text-4xl md:text-5xl font-bold leading-none ${titleTone ? toneText(titleTone) : 'text-tx'}`}>{title}</h1>
        {children && <div className="mt-2 text-tx2">{children}</div>}
      </div>
      {right && <div className="flex flex-wrap items-end gap-6">{right}</div>}
    </header>
  );
}

export function Card({ title, hint, right, className = '', children }: {
  title?: ReactNode; hint?: ReactNode; right?: ReactNode; className?: string; children: ReactNode;
}) {
  return (
    <section className={`card ${className}`}>
      {(title || right) && (
        <div className="flex items-baseline justify-between gap-4">
          <div className="flex items-baseline gap-3 min-w-0">
            {title && <h2 className="lbl text-tx!">{title}</h2>}
            {hint && <span className="font-mono text-[11px] text-tx3 truncate">{hint}</span>}
          </div>
          {right}
        </div>
      )}
      {children}
    </section>
  );
}

export function Grid({ min = 300, className = '', children }: { min?: number; className?: string; children: ReactNode }) {
  return (
    <div className={`grid gap-5 ${className}`} style={{ gridTemplateColumns: `repeat(auto-fit, minmax(min(${min}px, 100%), 1fr))` }}>
      {children}
    </div>
  );
}

// ---------- figures ----------

/** Header stat: small label over a big condensed number. */
export function Stat({ label, value, unit, tone, sub }: {
  label: ReactNode; value: ReactNode; unit?: ReactNode; tone?: Tone; sub?: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1 min-w-0">
      <div className={`lbl ${tone ? toneText(tone) : ''}`}>{label}</div>
      <div className="flex items-baseline gap-1.5">
        <span className="num text-3xl leading-none text-tx">{value ?? '–'}</span>
        {unit && <span className="text-sm text-tx3">{unit}</span>}
      </div>
      {sub && <div className="text-xs text-tx3">{sub}</div>}
    </div>
  );
}

/** Metric tile: label, status chip, value + usual, optional sparkline. */
export function MetricTile({ label, value, unit, usual, status, tone = 'n', series, refLine, children }: {
  label: ReactNode; value: ReactNode; unit?: ReactNode; usual?: ReactNode; status?: ReactNode; tone?: Tone;
  series?: (number | null)[]; refLine?: number | null; children?: ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-ln bg-s1 p-4 flex flex-col gap-2 min-w-0">
      <div className="lbl">{label}</div>
      {status && <Chip tone={tone}>{status}</Chip>}
      <div className="flex items-baseline justify-between gap-2">
        <div className="flex items-baseline gap-1">
          <span className="num text-3xl leading-none">{value ?? '–'}</span>
          {unit && <span className="text-xs text-tx3">{unit}</span>}
        </div>
        {usual && <span className="text-xs text-tx3">{usual}</span>}
      </div>
      {series && series.length > 1 && <Sparkline values={series} tone={tone} refLine={refLine} height={36} />}
      {children}
    </div>
  );
}

export function Chip({ tone = 'n', children, className = '' }: { tone?: Tone; children: ReactNode; className?: string }) {
  return <span className={`chip self-start ${TONE_CHIP[tone]} ${className}`}>{children}</span>;
}

export function Dot({ tone = 'n', className = '' }: { tone?: Tone; className?: string }) {
  return <span className={`inline-block w-2 h-2 rounded-full ${className}`} style={{ background: toneVar(tone) }} />;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-2xl border border-dashed border-ln2 p-6 text-sm text-tx3">{children}</div>;
}

/** Rendered markdown from repo files (plans, feedback, injuries). Trusted local content. */
export function Md({ text, className = '' }: { text: string; className?: string }) {
  return <div className={`md ${className}`} dangerouslySetInnerHTML={{ __html: marked.parse(text, { async: false }) as string }} />;
}

/** Horizontal progress bar with optional marker (e.g. "usual"). */
export function Meter({ value, max, marker, tone = 'b' }: { value: number; max: number; marker?: number | null; tone?: Tone }) {
  const pct = (v: number) => `${Math.max(0, Math.min(100, (v / (max || 1)) * 100))}%`;
  return (
    <div className="relative h-2.5 rounded-full bg-s3">
      <div className="absolute inset-y-0 left-0 rounded-full" style={{ width: pct(value), background: toneVar(tone) }} />
      {marker != null && <div className="absolute -top-1 -bottom-1 w-0.5 bg-tx" style={{ left: pct(marker) }} />}
    </div>
  );
}

/** Score ring 0..100. */
export function Ring({ value, max = 100, tone = 'g', size = 120, label }: { value: number | null; max?: number; tone?: Tone; size?: number; label?: ReactNode }) {
  const r = size / 2 - 8, c = 2 * Math.PI * r;
  const frac = value == null ? 0 : Math.max(0, Math.min(1, value / max));
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--s3)" strokeWidth={8} />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={toneVar(tone)} strokeWidth={8} strokeLinecap="round"
          strokeDasharray={`${frac * c} ${c}`} />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="num text-4xl leading-none">{value ?? '–'}</span>
        {label && <span className="lbl mt-1">{label}</span>}
      </div>
    </div>
  );
}

// ---------- charts (SVG) ----------

/** Sparkline; nulls break the line. Optional dashed reference line (the "usual"). */
export function Sparkline({ values, tone = 'b', height = 40, refLine, className = '' }: {
  values: (number | null)[]; tone?: Tone; height?: number; refLine?: number | null; className?: string;
}) {
  const nums = values.filter((v): v is number => v != null);
  if (nums.length < 2) return <div style={{ height }} />;
  const all = refLine != null ? [...nums, refLine] : nums;
  const lo = Math.min(...all), hi = Math.max(...all), span = hi - lo || 1;
  const W = 200, H = height, pad = 3;
  const x = (i: number) => (i / (values.length - 1)) * W;
  const y = (v: number) => H - pad - ((v - lo) / span) * (H - pad * 2);
  let d = '', pen = false;
  values.forEach((v, i) => {
    if (v == null) { pen = false; return; }
    d += `${pen ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)} `; pen = true;
  });
  const lastI = values.map((v, i) => (v == null ? -1 : i)).filter(i => i >= 0).pop()!;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className={`w-full ${className}`} style={{ height }}>
      {refLine != null && <line x1={0} x2={W} y1={y(refLine)} y2={y(refLine)} stroke="var(--tx3)" strokeDasharray="3 3" strokeWidth={1} vectorEffect="non-scaling-stroke" />}
      <path d={d} fill="none" stroke={toneVar(tone)} strokeWidth={1.75} vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
      <circle cx={x(lastI)} cy={y(values[lastI]!)} r={2.5} fill={toneVar(tone)} />
    </svg>
  );
}

export interface BarSeries { key: string; label: string; color: string; }
export interface BarDatum { label: string; values: Record<string, number>; highlight?: boolean; title?: string; }

/** Stacked vertical bars (weekly volume by sport etc.). */
export function StackedBars({ data, series, height = 200, unit = '', fmt = (v: number) => String(Math.round(v)) }: {
  data: BarDatum[]; series: BarSeries[]; height?: number; unit?: string; fmt?: (v: number) => string;
}) {
  const totals = data.map(d => series.reduce((s, k) => s + (d.values[k.key] ?? 0), 0));
  const max = Math.max(1, ...totals);
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-end gap-1.5" style={{ height }}>
        {data.map((d, i) => (
          <div key={d.label + i} className={`flex-1 h-full flex flex-col justify-end items-stretch rounded-md ${d.highlight ? 'outline outline-1 outline-tx/60 outline-offset-2' : ''}`}
            title={d.title ?? `${d.label}: ${fmt(totals[i])}${unit}`}>
            {series.map(s => {
              const v = d.values[s.key] ?? 0;
              if (!v) return null;
              return <div key={s.key} style={{ height: `${(v / max) * 100}%`, background: s.color }} className="first:rounded-t-[4px] min-h-[2px]" />;
            })}
          </div>
        ))}
      </div>
      <div className="flex gap-1.5">
        {data.map((d, i) => (
          <div key={i} className={`flex-1 text-center font-mono text-[10px] truncate ${d.highlight ? 'text-tx' : 'text-tx3'}`}>{d.label}</div>
        ))}
      </div>
      {series.length > 1 && <Legend items={series.map(s => ({ label: s.label, color: s.color }))} />}
    </div>
  );
}

export function Legend({ items }: { items: { label: string; color: string; dashed?: boolean }[] }) {
  return (
    <div className="flex flex-wrap gap-4 text-xs text-tx2">
      {items.map(it => (
        <span key={it.label} className="inline-flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-[3px]" style={{ background: it.dashed ? 'transparent' : it.color, border: it.dashed ? `1px dashed ${it.color}` : undefined }} />
          {it.label}
        </span>
      ))}
    </div>
  );
}

/** Line chart with x labels, y range auto; multiple series; nulls break lines. */
export function LineChart({ labels, series, height = 180, yFmt = (v: number) => String(Math.round(v)), invert = false }: {
  labels: string[]; series: { label: string; color: string; values: (number | null)[]; dashed?: boolean }[];
  height?: number; yFmt?: (v: number) => string; invert?: boolean;
}) {
  const nums = series.flatMap(s => s.values.filter((v): v is number => v != null));
  if (!nums.length) return <Empty>Keine Daten.</Empty>;
  const lo = Math.min(...nums), hi = Math.max(...nums), span = hi - lo || 1;
  const W = 600, H = height, padL = 40, padB = 18, padT = 6;
  const n = Math.max(1, labels.length - 1);
  const x = (i: number) => padL + (i / n) * (W - padL - 4);
  const yv = (v: number) => { const f = (v - lo) / span; return padT + (invert ? f : 1 - f) * (H - padT - padB); };
  const ticks = [lo, lo + span / 2, hi];
  const every = Math.ceil(labels.length / 8);
  return (
    <div className="flex flex-col gap-2">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ height }}>
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={padL} x2={W} y1={yv(t)} y2={yv(t)} stroke="var(--ln)" />
            <text x={padL - 6} y={yv(t) + 3} textAnchor="end" fontSize={10} fill="var(--tx3)" fontFamily="JetBrains Mono">{yFmt(t)}</text>
          </g>
        ))}
        {labels.map((l, i) => i % every === 0 && (
          <text key={i} x={x(i)} y={H - 4} textAnchor="middle" fontSize={10} fill="var(--tx3)" fontFamily="JetBrains Mono">{l}</text>
        ))}
        {series.map(s => {
          let d = '', pen = false;
          s.values.forEach((v, i) => { if (v == null) { pen = false; return; } d += `${pen ? 'L' : 'M'}${x(i)},${yv(v)} `; pen = true; });
          return (
            <g key={s.label}>
              <path d={d} fill="none" stroke={s.color} strokeWidth={2} strokeDasharray={s.dashed ? '4 4' : undefined} strokeLinejoin="round" />
              {s.values.map((v, i) => v != null && <circle key={i} cx={x(i)} cy={yv(v)} r={2.5} fill={s.color}><title>{`${labels[i]}: ${yFmt(v)}`}</title></circle>)}
            </g>
          );
        })}
      </svg>
      {series.length > 1 && <Legend items={series.map(s => ({ label: s.label, color: s.color, dashed: s.dashed }))} />}
    </div>
  );
}

// ---------- format ----------

export const fmt = {
  pace(minPerKm: number | null | undefined): string {
    if (minPerKm == null || !isFinite(minPerKm)) return '–';
    let m = Math.floor(minPerKm), s = Math.round((minPerKm - m) * 60);
    if (s === 60) { m += 1; s = 0; }
    return `${m}:${String(s).padStart(2, '0')}`;
  },
  /** minutes → "1:05" (h:mm) or "45′" */
  dur(min: number | null | undefined): string {
    if (min == null) return '–';
    const m = Math.round(min);
    return m >= 60 ? `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}` : `${m}′`;
  },
  /** seconds → "mm:ss" or "h:mm:ss" */
  secs(s: number | null | undefined): string {
    if (s == null) return '–';
    const t = Math.round(s), h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), r = t % 60;
    return h ? `${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}` : `${m}:${String(r).padStart(2, '0')}`;
  },
  km(v: number | null | undefined, digits = 1): string { return v == null ? '–' : v.toFixed(digits).replace('.', ','); },
  int(v: number | null | undefined): string { return v == null ? '–' : Math.round(v).toLocaleString('de-AT'); },
  num(v: number | null | undefined, digits = 1): string { return v == null ? '–' : v.toFixed(digits).replace('.', ','); },
  signed(v: number | null | undefined, digits = 1): string { return v == null ? '–' : `${v > 0 ? '+' : v < 0 ? '−' : '±'}${Math.abs(v).toFixed(digits).replace('.', ',')}`; },
  /** "2026-11-29" → "So 29. Nov" */
  day(iso: string | null | undefined, withWeekday = true): string {
    if (!iso) return '–';
    const d = new Date(iso.slice(0, 10) + 'T12:00:00');
    const wd = d.toLocaleDateString('de-AT', { weekday: 'short' }).replace('.', '');
    const dm = d.toLocaleDateString('de-AT', { day: 'numeric', month: 'short' }).replace('.', '');
    return withWeekday ? `${wd} ${dm}` : dm;
  },
  short(iso: string): string { const d = new Date(iso.slice(0, 10) + 'T12:00:00'); return `${d.getDate()}.${d.getMonth() + 1}.`; },
};

export function todayISO(): string {
  const n = new Date();
  return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, '0')}-${String(n.getDate()).padStart(2, '0')}`;
}

/** Sport/kind → colour var + label + glyph. Kinds: run bike strength footwork rest (plan) + DB sports. */
export function sportStyle(kind: string | null | undefined): { color: string; label: string; glyph: string } {
  const k = (kind ?? '').toLowerCase();
  if (k === 'run' || k === 'running' || k === 'trail_running') return { color: 'var(--run)', label: 'Lauf', glyph: '🏃' };
  if (k === 'bike' || k === 'cycling' || k === 'ride') return { color: 'var(--bike)', label: 'Rad', glyph: '🚴' };
  if (k === 'strength' || k === 'kraft' || k === 'training' || k === 'generic') return { color: 'var(--strength)', label: 'Kraft', glyph: '🏋️' };
  if (k === 'footwork') return { color: 'var(--foot)', label: 'Fußarbeit', glyph: '🦶' };
  if (k === 'rest') return { color: 'var(--rest)', label: 'Ruhetag', glyph: '🛌' };
  if (k === 'walking' || k === 'hiking') return { color: 'var(--c)', label: k === 'hiking' ? 'Wandern' : 'Gehen', glyph: '🚶' };
  return { color: 'var(--c)', label: kind ?? 'Sonstiges', glyph: '•' };
}
