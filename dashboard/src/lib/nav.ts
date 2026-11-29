// Sidebar navigation. key = number shortcut, g = vim "g<letter>" jump (lib/vim.ts), icon = path in a 24px box.
export interface NavItem { href: string; label: string; key: string; g: string; icon: string; group: 'plan' | 'analyse' | 'körper'; }
export const NAV: NavItem[] = [
  { href: '/', label: 'Dashboard', key: '1', g: 'd', group: 'plan', icon: 'M3 3h8v8H3zM13 3h8v5h-8zM13 10h8v11h-8zM3 13h8v8H3z' },
  { href: '/calendar', label: 'Kalender', key: '2', g: 'c', group: 'plan', icon: 'M4 5h16v15H4zM4 9h16M8 3v4M16 3v4' },
  { href: '/plan', label: 'Woche', key: '3', g: 'p', group: 'plan', icon: 'M4 6h16M4 12h16M4 18h10' },
  { href: '/season', label: 'Saison', key: '4', g: 's', group: 'plan', icon: 'M4 20V10M10 20V4M16 20v-7M22 20H2' },
  { href: '/workouts', label: 'Einheiten', key: '5', g: 'w', group: 'analyse', icon: 'M3 12h4l3-8 4 16 3-8h4' },
  { href: '/load', label: 'Fitness & Belastung', key: '6', g: 'l', group: 'analyse', icon: 'M3 17l5-6 4 3 8-9M14 5h6v6' },
  { href: '/progress', label: 'Fortschritt', key: '7', g: 'f', group: 'analyse', icon: 'M12 3a9 9 0 1 0 9 9M12 12l6-6' },
  { href: '/recovery', label: 'Erholung', key: '8', g: 'e', group: 'körper', icon: 'M20 13a8 8 0 1 1-9-10 6 6 0 0 0 9 10z' },
  { href: '/body', label: 'Körper & Ernährung', key: '9', g: 'n', group: 'körper', icon: 'M12 2v4M6 8h12l-2 13H8zM9 13h6' },
  { href: '/strength', label: 'Kraft', key: '0', g: 'k', group: 'körper', icon: 'M2 12h3M19 12h3M5 8v8M19 8v8M8 6v12M16 6v12M8 12h8' },
];
export const GROUPS: { key: NavItem['group']; label: string }[] = [
  { key: 'plan', label: 'Planen' }, { key: 'analyse', label: 'Analysieren' }, { key: 'körper', label: 'Körper' },
];

export function isActive(href: string, path: string): boolean {
  return href === '/' ? path === '/' : path === href || path.startsWith(href + '/');
}
