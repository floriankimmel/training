// Shared crosshair: every TimeSeries on the page shows the hovered day (like synced dashboard panels).
import { useEffect, useState } from 'react';

const EVT = 'xhair';
let current: string | null = null;

export function setCrosshair(day: string | null) {
  if (day === current) return;
  current = day;
  document.dispatchEvent(new CustomEvent<string | null>(EVT, { detail: day }));
}

export function useCrosshair(): string | null {
  const [day, setDay] = useState<string | null>(null);
  useEffect(() => {
    const on = (e: Event) => setDay((e as CustomEvent<string | null>).detail);
    document.addEventListener(EVT, on);
    return () => document.removeEventListener(EVT, on);
  }, []);
  return day;
}
