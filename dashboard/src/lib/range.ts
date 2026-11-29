// Global dashboard variables carried in the URL: ?range= (time range) and ?sport= (filter).
// Python views map `range` to days with training/view.py range_days(); keep the keys in sync.
export const RANGES = [
  { key: '7d', label: 'Letzte 7 Tage' },
  { key: '30d', label: 'Letzte 30 Tage' },
  { key: '90d', label: 'Letzte 90 Tage' },
  { key: '6m', label: 'Letzte 6 Monate' },
  { key: '1y', label: 'Letztes Jahr' },
  { key: '2y', label: 'Letzte 2 Jahre' },
] as const;
export type RangeKey = (typeof RANGES)[number]['key'];
export const DEFAULT_RANGE: RangeKey = '90d';

export const SPORTS = [
  { key: 'all', label: 'Alle' },
  { key: 'run', label: 'Lauf' },
  { key: 'bike', label: 'Rad' },
  { key: 'strength', label: 'Kraft' },
  { key: 'other', label: 'Sonstige' },
] as const;

export function readVars(url: URL): { range: RangeKey; sport: string } {
  const r = url.searchParams.get('range');
  const range = (RANGES.some(x => x.key === r) ? r : DEFAULT_RANGE) as RangeKey;
  const s = url.searchParams.get('sport');
  return { range, sport: SPORTS.some(x => x.key === s) ? s! : 'all' };
}

/** href with the current global variables kept (only the ones set in the URL). */
export function withVars(href: string, url: URL): string {
  const keep = new URLSearchParams();
  for (const k of ['range', 'sport']) { const v = url.searchParams.get(k); if (v) keep.set(k, v); }
  const q = keep.toString();
  if (!q) return href;
  return href + (href.includes('?') ? '&' : '?') + q;
}
