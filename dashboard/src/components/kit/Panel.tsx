// Board building blocks: Board (12-col grid), Row (collapsible group), Panel, Stat, Gauge, BarGauge.
// Presentation only — values and thresholds come from the Python views.
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Sparkline, toneVar, type Tone } from '../ui';

/** 12-column grid. Children set their width with `w` (1–12); below md everything is full width. */
export function Board({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`grid grid-cols-12 gap-2 ${className}`}>{children}</div>;
}

const SPAN: Record<number, string> = {
  1: 'md:col-span-1', 2: 'md:col-span-2', 3: 'md:col-span-3', 4: 'md:col-span-4', 5: 'md:col-span-5', 6: 'md:col-span-6',
  7: 'md:col-span-7', 8: 'md:col-span-8', 9: 'md:col-span-9', 10: 'md:col-span-10', 11: 'md:col-span-11', 12: 'md:col-span-12',
};
const SPAN_SM: Record<number, string> = { 3: 'col-span-6', 2: 'col-span-6', 4: 'col-span-12' };

/** Collapsible row of panels; open state remembered per browser. */
export function Row({ id, title, hint, defaultOpen = true, children }: {
  id: string; title: ReactNode; hint?: ReactNode; defaultOpen?: boolean; children: ReactNode;
}) {
  const key = `row:${id}`;
  const [open, setOpen] = useState(defaultOpen);
  // Read the stored state after mount (not in the initializer) so SSR and hydration render the same tree.
  useEffect(() => {
    try {
      const v = localStorage.getItem(key);
      // eslint-disable-next-line react-hooks/set-state-in-effect -- syncing from browser storage, external system
      if (v != null) setOpen(v === '1');
    } catch { /* storage blocked */ }
  }, [key]);
  const toggle = () => {
    setOpen(o => { try { localStorage.setItem(key, o ? '0' : '1'); } catch { /* storage blocked */ } return !o; });
  };
  return (
    <section className="col-span-12 flex flex-col gap-2" data-row={id}>
      <button type="button" onClick={toggle} className="group flex items-center gap-2 py-1 text-left">
        <span className={`text-tx3 text-xs transition-transform ${open ? 'rotate-90' : ''}`}>▶</span>
        <span className="text-[15px] font-semibold text-tx">{title}</span>
        {hint && <span className="text-xs text-tx3 truncate">{hint}</span>}
        <span className="flex-1 h-px bg-ln ml-2" />
      </button>
      {open && <Board>{children}</Board>}
    </section>
  );
}

/** Shift a tooltip left when it would run past the right viewport edge. Module-level ref callback: runs once per mount, before paint. */
function keepInViewport(el: HTMLElement | null) {
  if (!el) return;
  const over = el.getBoundingClientRect().right - (document.documentElement.clientWidth - 8);
  if (over > 0) el.style.left = `${-over}px`;
}

/** Info badge: click/tap toggles the explanation, hover previews it; Esc or outside click closes. */
function Info({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  const [hover, setHover] = useState(false);
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('pointerdown', away);
    document.addEventListener('keydown', esc);
    return () => { document.removeEventListener('pointerdown', away); document.removeEventListener('keydown', esc); };
  }, [open]);
  return (
    <span ref={ref} className="relative shrink-0" onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}>
      <button type="button" aria-label="Info" aria-expanded={open}
        onClick={e => { e.stopPropagation(); e.preventDefault(); setOpen(o => !o); }}
        className={`cursor-help text-[11px] border rounded-full w-4 h-4 grid place-items-center ${open ? 'text-tx border-tx2' : 'text-tx3 border-ln2 hover:text-tx'}`}>i</button>
      {(open || hover) && (
        <span ref={keepInViewport} role="tooltip" className="absolute left-0 top-6 z-40 w-64 max-w-[80vw] rounded-md border border-ln2 bg-s2 px-3 py-2 text-xs font-normal normal-case leading-relaxed text-tx2 shadow-[var(--sh)] whitespace-normal">
          {text}
        </span>
      )}
    </span>
  );
}

/** A panel: title bar (+ info tooltip, link, tools) and body. `w` = columns of 12, `h` = body min height. */
export function Panel({ title, info, href, tools, w = 6, sm, h, className = '', bodyClass = '', children }: {
  title?: ReactNode; info?: string; href?: string; tools?: ReactNode; w?: number; sm?: number; h?: number;
  className?: string; bodyClass?: string; children: ReactNode;
}) {
  return (
    <div data-vim className={`panel ${sm && SPAN_SM[sm] ? SPAN_SM[sm] : 'col-span-12'} ${SPAN[w]} ${className}`}>
      {(title || tools || href) && (
        <div className="panel-h">
          <span className="truncate">{title}</span>
          {info && <Info text={info} />}
          <span className="flex-1" />
          {tools}
          {href && <a href={href} className="text-tx3 hover:text-tx text-xs" title="Öffnen">↗</a>}
        </div>
      )}
      <div className={`panel-b ${bodyClass}`} style={h ? { minHeight: h } : undefined}>{children}</div>
    </div>
  );
}

/** Stat panel: big value coloured by threshold tone, optional sparkline behind, delta and sub line. */
export function Stat({ title, value, unit, tone = 'n', sub, delta, deltaTone, spark, w = 3, sm = 3, href, info, bg = false }: {
  title: ReactNode; value: ReactNode; unit?: ReactNode; tone?: Tone; sub?: ReactNode; delta?: ReactNode; deltaTone?: Tone;
  spark?: (number | null)[]; w?: number; sm?: number; href?: string; info?: string; bg?: boolean;
}) {
  const color = tone === 'n' ? 'var(--tx)' : toneVar(tone);
  return (
    <Panel title={title} w={w} sm={sm} href={href} info={info}
      className={bg && tone !== 'n' ? 'border-transparent!' : ''}
      bodyClass={`relative justify-start overflow-hidden ${spark ? 'pb-12' : ''}`}>
      {bg && tone !== 'n' && <div className="absolute inset-0 -top-8 opacity-90" style={{ background: `color-mix(in srgb, ${color} 22%, transparent)` }} />}
      {spark && spark.filter(v => v != null).length > 1 && (
        <div className="absolute inset-x-0 bottom-0 opacity-60 pointer-events-none"><Sparkline values={spark} tone={tone === 'n' ? 'b' : tone} height={40} /></div>
      )}
      <div className="relative flex items-baseline gap-1.5">
        <span className="num text-[34px] leading-none" style={{ color }}>{value ?? '–'}</span>
        {unit && <span className="text-sm text-tx3">{unit}</span>}
        {delta != null && <span className={`ml-auto text-xs num ${deltaTone ? `text-${deltaTone}` : 'text-tx2'}`}>{delta}</span>}
      </div>
      {sub && <div className="relative text-[11px] text-tx3 leading-snug">{sub}</div>}
    </Panel>
  );
}

/** Semi-circle gauge with coloured bands (e.g. ACWR 0.8–1.3 green, >1.5 red). */
export function Gauge({ value, min, max, bands, fmt = v => v.toFixed(2), label }: {
  value: number | null; min: number; max: number; bands: { to: number; tone: Tone }[]; fmt?: (v: number) => string; label?: ReactNode;
}) {
  const R = 54, cx = 70, cy = 66, sw = 10;
  const ang = (v: number) => Math.PI * (1 - (Math.max(min, Math.min(max, v)) - min) / (max - min || 1));
  const pt = (a: number, r = R) => [cx + r * Math.cos(a), cy - r * Math.sin(a)];
  const arc = (from: number, to: number) => {
    const [x1, y1] = pt(ang(from)), [x2, y2] = pt(ang(to));
    return `M${x1},${y1} A${R},${R} 0 0 1 ${x2},${y2}`;
  };
  const starts = bands.map((_, i) => (i === 0 ? min : bands[i - 1].to));
  const tone = value == null ? 'n' : (bands.find(b => value <= b.to)?.tone ?? bands[bands.length - 1].tone);
  return (
    <div className="flex flex-col items-center">
      <svg viewBox="0 0 140 78" className="w-full max-w-[200px]">
        {bands.map((b, i) => <path key={i} d={arc(starts[i], Math.min(b.to, max))} stroke={toneVar(b.tone)} strokeWidth={sw} fill="none" opacity={0.35} />)}
        {value != null && (() => { const [x, y] = pt(ang(value), R - 16); return <line x1={cx} y1={cy} x2={x} y2={y} stroke="var(--tx)" strokeWidth={2.5} strokeLinecap="round" />; })()}
        <circle cx={cx} cy={cy} r={4} fill="var(--tx)" />
      </svg>
      <div className="num text-3xl -mt-2" style={{ color: toneVar(tone) }}>{value == null ? '–' : fmt(value)}</div>
      {label && <div className="text-[11px] text-tx3">{label}</div>}
    </div>
  );
}

/** Horizontal bar gauge rows (label · bar · value), like a bar-gauge panel. */
export function BarGauge({ rows, max }: { rows: { label: ReactNode; value: number; text?: ReactNode; tone?: Tone; marker?: number | null }[]; max?: number }) {
  const mx = max ?? Math.max(1, ...rows.map(r => Math.max(r.value, r.marker ?? 0)));
  return (
    <div className="flex flex-col gap-1.5">
      {rows.map((r, i) => (
        <div key={i} className="grid grid-cols-[minmax(70px,auto)_1fr_auto] items-center gap-2 text-xs">
          <span className="text-tx2 truncate">{r.label}</span>
          <div className="relative h-3.5 bg-s3 rounded-[2px]">
            <div className="absolute inset-y-0 left-0 rounded-[2px]" style={{ width: `${Math.min(100, (r.value / mx) * 100)}%`, background: toneVar(r.tone ?? 'b') }} />
            {r.marker != null && <div className="absolute -inset-y-0.5 w-0.5 bg-tx" style={{ left: `${Math.min(100, (r.marker / mx) * 100)}%` }} />}
          </div>
          <span className="num text-tx text-right min-w-[48px]">{r.text ?? r.value}</span>
        </div>
      ))}
    </div>
  );
}
