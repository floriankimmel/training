// Global vim-style movement for every screen. Loaded once by Layout.astro.
//
// Screens may handle keys themselves (Plan: j/k days, Einheiten: j/k rows). They register their
// listeners after this one, so this handler waits a tick and skips keys a screen already claimed
// (e.defaultPrevented). Only the shortcuts with a browser default act at once.
import { navigate } from 'astro:transitions/client';
import { NAV } from './nav';

type Mode = 'normal' | 'g';

/** Movement targets: explicit [data-vim] items, else the screen's cards/sections. */
function items(): HTMLElement[] {
  const main = document.querySelector('main');
  if (!main) return [];
  const explicit = [...main.querySelectorAll<HTMLElement>('[data-vim]')];
  if (explicit.length) return explicit.filter(visible);
  const cards = [...main.querySelectorAll<HTMLElement>('section, .card, details')]
    // outermost only: a card inside a card is reached via Enter, not j/k
    .filter((el, _, all) => !all.some(o => o !== el && o.contains(el)));
  return cards.filter(visible);
}

function visible(el: HTMLElement): boolean {
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.height > 0;
}

let cursor = -1;

function mark(i: number) {
  const list = items();
  if (!list.length) return;
  cursor = Math.max(0, Math.min(list.length - 1, i));
  document.querySelectorAll('[data-vim-active]').forEach(el => el.removeAttribute('data-vim-active'));
  const el = list[cursor];
  el.setAttribute('data-vim-active', '');
  el.scrollIntoView({ behavior: 'smooth', block: el.offsetHeight > innerHeight * 0.8 ? 'start' : 'center' });
}

function current(): HTMLElement | null {
  return document.querySelector<HTMLElement>('[data-vim-active]');
}

/** Enter/o: follow the item's link, toggle a <details>, or press its first button. */
function activate(el: HTMLElement) {
  if (el instanceof HTMLAnchorElement) { el.click(); return; }
  if (el instanceof HTMLDetailsElement) { el.open = !el.open; return; }
  const inner = el.querySelector<HTMLElement>('a[href], summary, button:not([disabled])');
  inner?.click();
}

function screenOffset(delta: number) {
  const path = location.pathname;
  const i = NAV.findIndex(n => (n.href === '/' ? path === '/' : path.startsWith(n.href)));
  const next = NAV[(Math.max(0, i) + delta + NAV.length) % NAV.length];
  void navigate(next.href + keepVars());
}

/** ?range/&sport of the current URL, to carry the dashboard variables across screens. */
function keepVars(): string {
  const cur = new URLSearchParams(location.search), keep = new URLSearchParams();
  for (const k of ['range', 'sport']) { const v = cur.get(k); if (v) keep.set(k, v); }
  const q = keep.toString();
  return q ? `?${q}` : '';
}

function period(dir: 'prev' | 'next') {
  document.querySelector<HTMLAnchorElement>(`[data-nav="${dir}"]`)?.click();
}

function help(open?: boolean) {
  const el = document.getElementById('vim-help');
  if (!el) return;
  const show = open ?? el.hidden;
  el.hidden = !show;
  if (show) el.setAttribute('data-modal-open', ''); else el.removeAttribute('data-modal-open');
}

function coach(open?: boolean) {
  const root = document.documentElement;
  if (open === false) { delete root.dataset.coachOpen; return; }
  document.dispatchEvent(new CustomEvent('coach-focus'));
}

let mode: Mode = 'normal';
let modeTimer: number | undefined;

function setMode(m: Mode) {
  mode = m;
  clearTimeout(modeTimer);
  const badge = document.getElementById('vim-mode');
  if (badge) { badge.textContent = m === 'g' ? 'g-' : ''; badge.hidden = m === 'normal'; }
  if (m !== 'normal') modeTimer = window.setTimeout(() => setMode('normal'), 1200);
}

function typing(t: EventTarget | null): boolean {
  const el = t as HTMLElement | null;
  return !!el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT' || el.isContentEditable);
}

function onKey(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key === 'k') { e.preventDefault(); coach(); return; }
  if (typing(e.target)) {
    if (e.key === 'Escape') (e.target as HTMLElement).blur();
    return;
  }
  if (e.metaKey || e.altKey) return;

  // keys with a browser default: act now
  if (e.ctrlKey) {
    if (e.key === 'd' || e.key === 'u') { e.preventDefault(); scrollBy({ top: (e.key === 'd' ? 1 : -1) * innerHeight / 2, behavior: 'smooth' }); }
    return;
  }
  if (e.key === '/') { e.preventDefault(); coach(); return; }

  const helpOpen = !document.getElementById('vim-help')?.hidden;
  if (helpOpen) { if (e.key === 'Escape' || e.key === '?' || e.key === 'q') help(false); return; }

  // everything else: let the screen go first
  setTimeout(() => {
    if (e.defaultPrevented) return;
    handle(e);
  }, 0);
}

function handle(e: KeyboardEvent) {
  const k = e.key;

  if (mode === 'g') {
    setMode('normal');
    if (k === 'g') { scrollTo({ top: 0, behavior: 'smooth' }); mark(0); return; }
    const target = NAV.find(n => n.g === k);
    if (target) void navigate(target.href + keepVars());
    return;
  }

  switch (k) {
    case 'j': mark(cursor + 1); return;
    case 'k': mark(cursor < 0 ? 0 : cursor - 1); return;
    case 'G': scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' }); mark(items().length - 1); return;
    case 'g': setMode('g'); return;
    case 'Enter': case 'o': { const el = current(); if (el) activate(el); return; }
    case 'H': screenOffset(-1); return;
    case 'L': screenOffset(1); return;
    case 'h': case '[': case 'ArrowLeft': period('prev'); return;
    case 'l': case ']': case 'ArrowRight': period('next'); return;
    case 'i': coach(); return;
    case '?': help(); return;
    case 'r': location.reload(); return;
    case 'v': {
      const el = document.documentElement;
      if (el.dataset.kiosk === '1') delete el.dataset.kiosk; else el.dataset.kiosk = '1';
      document.dispatchEvent(new Event('kiosk'));
      return;
    }
    case 'Escape':
      document.querySelectorAll('[data-vim-active]').forEach(el => el.removeAttribute('data-vim-active'));
      cursor = -1; coach(false); return;
  }
  const nav = NAV.find(n => n.key === k);
  if (nav) void navigate(nav.href + keepVars());
}

export function installVim() {
  document.addEventListener('keydown', onKey);
  // new page → cursor starts fresh
  document.addEventListener('astro:after-swap', () => { cursor = -1; setMode('normal'); });
}
