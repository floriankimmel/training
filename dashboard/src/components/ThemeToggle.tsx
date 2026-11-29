import { useState } from 'react';

// Dark/light; stored per browser. Layout sets data-theme before paint.
export default function ThemeToggle() {
  const [light, setLight] = useState(() => typeof document !== 'undefined' && document.documentElement.dataset.theme === 'light');
  function toggle() {
    const next = !light;
    setLight(next);
    document.documentElement.dataset.theme = next ? 'light' : 'dark';
    try { localStorage.setItem('theme', next ? 'light' : 'dark'); } catch { /* private mode */ }
  }
  return <button type="button" suppressHydrationWarning className="btn2 min-h-8! text-xs!" onClick={toggle}>{light ? 'Dunkel' : 'Hell'}</button>;
}
