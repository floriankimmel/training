// Top toolbar controls: time range + sport variables (URL params), refresh, kiosk.
import { useEffect, useRef, useState } from 'react';
import { navigate } from 'astro:transitions/client';
import { RANGES, SPORTS, DEFAULT_RANGE } from '../lib/range';

function setParam(key: string, value: string, def: string) {
  const u = new URL(location.href);
  if (value === def) u.searchParams.delete(key); else u.searchParams.set(key, value);
  void navigate(u.pathname + u.search);
}

function Dropdown({ label, value, options, onPick, icon }: {
  label: string; value: string; options: readonly { key: string; label: string }[]; onPick: (k: string) => void; icon: string;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, []);
  const cur = options.find(o => o.key === value);
  return (
    <div ref={ref} className="relative">
      <button type="button" className="btn2 min-h-8! gap-1.5! text-xs!" onClick={() => setOpen(o => !o)} title={label}>
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d={icon} /></svg>
        <span className="hidden sm:inline">{cur?.label ?? value}</span>
        <span className="text-tx3">▾</span>
      </button>
      {open && (
        <div className="absolute right-0 top-9 z-50 min-w-[170px] panel shadow-card py-1">
          <div className="px-3 py-1 lbl">{label}</div>
          {options.map(o => (
            <button key={o.key} type="button" onClick={() => { setOpen(false); onPick(o.key); }}
              className={`block w-full text-left px-3 py-1.5 text-[13px] hover:bg-s2 ${o.key === value ? 'text-b' : 'text-tx'}`}>{o.label}</button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Toolbar({ range, sport, sportAware, rangeAware = true }: { range: string; sport: string; sportAware: boolean; rangeAware?: boolean }) {
  const [kiosk, setKiosk] = useState(false);
  useEffect(() => {
    const on = () => setKiosk(document.documentElement.dataset.kiosk === '1');
    document.addEventListener('kiosk', on);
    return () => document.removeEventListener('kiosk', on);
  }, []);
  const toggleKiosk = () => {
    const el = document.documentElement;
    if (el.dataset.kiosk === '1') delete el.dataset.kiosk; else el.dataset.kiosk = '1';
    document.dispatchEvent(new Event('kiosk'));
  };
  return (
    <div className="flex items-center gap-1.5">
      {sportAware && <Dropdown label="Sportart" value={sport} options={SPORTS} onPick={k => setParam('sport', k, 'all')} icon="M4 6h16M7 12h10M10 18h4" />}
      {rangeAware && <Dropdown label="Zeitraum" value={range} options={RANGES} onPick={k => setParam('range', k, DEFAULT_RANGE)} icon="M12 7v5l3 2M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z" />}
      <button type="button" className="btn2 min-h-8! px-2!" title="Neu laden (r)" onClick={() => location.reload()}>
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7" /></svg>
      </button>
      <button type="button" className={`btn2 min-h-8! px-2! hidden md:inline-flex ${kiosk ? 'text-b!' : ''}`} title="Kiosk / TV (v)" onClick={toggleKiosk}>
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M3 5h18v12H3zM8 21h8" /></svg>
      </button>
    </div>
  );
}
