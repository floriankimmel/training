// Right rail: ask the coach (streams `pi --print` via /api/chat) + quick actions.
// Other components send prompts with: document.dispatchEvent(new CustomEvent('coach-ask', { detail: { message, autoSend } }))
import { useEffect, useRef, useState } from 'react';
import { Md } from './ui';

interface Msg { role: 'user' | 'assistant'; content: string; }

const QUICK: { label: string; prompt: string }[] = [
  { label: 'Was mache ich heute?', prompt: 'Was soll ich heute trainieren? Berücksichtige Readiness, Plan und letzte Einheiten. Kurz.' },
  { label: 'Plane meine Woche', prompt: '/coach Plane meine Trainingswoche.' },
  { label: 'Feedback letzte Einheit', prompt: '/feedback Analysiere meine letzte Einheit.' },
  { label: 'Wie ist meine Form?', prompt: 'Wie ist meine aktuelle Form? Nutze `python -m training report` und die DB. Kurz, mit Zahlen.' },
];

export default function CoachRail() {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const endRef = useRef<HTMLDivElement>(null);

  async function send(text: string) {
    const message = text.trim();
    if (!message || busy) return;
    const history = msgs;
    setMsgs([...history, { role: 'user', content: message }, { role: 'assistant', content: '' }]);
    setInput('');
    setBusy(true);
    document.documentElement.dataset.coachOpen = '1';
    try {
      const res = await fetch('/api/chat', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message, history }),
      });
      if (!res.ok || !res.body) throw new Error(String(res.status));
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let acc = '';
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        acc += dec.decode(value, { stream: true });
        setMsgs(m => [...m.slice(0, -1), { role: 'assistant', content: acc }]);
      }
      if (!acc.trim()) setMsgs(m => [...m.slice(0, -1), { role: 'assistant', content: '(keine Antwort)' }]);
    } catch {
      setMsgs(m => [...m.slice(0, -1), { role: 'assistant', content: '❌ Coach nicht erreichbar.' }]);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    const onAsk = (e: Event) => {
      const d = (e as CustomEvent<{ message: string; autoSend?: boolean }>).detail;
      document.documentElement.dataset.coachOpen = '1';
      if (d?.autoSend) void send(d.message);
      else { setInput(d?.message ?? ''); setTimeout(() => inputRef.current?.focus(), 50); }
    };
    const onFocus = () => { document.documentElement.dataset.coachOpen = '1'; setTimeout(() => inputRef.current?.focus(), 50); };
    document.addEventListener('coach-ask', onAsk);
    document.addEventListener('coach-focus', onFocus);
    return () => { document.removeEventListener('coach-ask', onAsk); document.removeEventListener('coach-focus', onFocus); };
  });

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }); }, [msgs]);

  return (
    <div className="flex flex-col gap-5 h-full min-h-0">
      <div className="flex items-center justify-between">
        <span className="lbl text-tx!">Coach</span>
        <span className="font-mono text-[11px] text-tx3">{busy ? 'denkt…' : 'bereit'}</span>
      </div>

      {msgs.length > 0 && (
        <div className="flex-1 min-h-0 overflow-y-auto flex flex-col gap-3 pr-1">
          {msgs.map((m, i) => (
            <div key={i} className={m.role === 'user'
              ? 'self-end max-w-[90%] rounded-xl bg-s3 px-3 py-2 text-sm'
              : 'rounded-xl border border-ln bg-s1 px-3 py-2'}>
              {m.role === 'user' ? m.content : (m.content ? <Md text={m.content} className="text-[13px]!" /> : <span className="text-tx3 text-sm">…</span>)}
            </div>
          ))}
          <div ref={endRef} />
        </div>
      )}

      <form className="flex flex-col gap-2" onSubmit={e => { e.preventDefault(); void send(input); }}>
        <span className="lbl">Frag den Coach</span>
        <textarea
          ref={inputRef} id="coach-input" rows={3} value={input} disabled={busy}
          onChange={e => setInput(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void send(input); } if (e.key === 'Escape') (e.target as HTMLElement).blur(); }}
          placeholder="Training, Erholung, Plan…"
          className="w-full resize-y rounded-xl border border-ln2 bg-s1 px-3 py-2.5 text-sm text-tx placeholder:text-tx3 focus:outline-none focus:border-tx3"
        />
        <div className="flex items-center justify-between gap-2">
          <span className="text-[11px] text-tx3">Enter senden · Shift+Enter Zeile · ⌘K</span>
          <div className="flex gap-2">
            {msgs.length > 0 && <button type="button" className="btn2 min-h-8! text-xs!" onClick={() => setMsgs([])} disabled={busy}>Neu</button>}
            <button className="btn min-h-8! disabled:opacity-50" disabled={busy || !input.trim()}>Fragen</button>
          </div>
        </div>
      </form>

      <div className="flex flex-col gap-2">
        <span className="lbl">Schnellaktionen</span>
        <div className="grid grid-cols-2 gap-2">
          {QUICK.map(q => (
            <button key={q.label} type="button" disabled={busy} onClick={() => void send(q.prompt)}
              className="hv text-left rounded-xl border border-ln bg-s1 px-3 py-2.5 text-[13px] font-semibold leading-snug disabled:opacity-50">
              {q.label}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
