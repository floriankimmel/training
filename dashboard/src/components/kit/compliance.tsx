// Calendar compliance colours (rule: training/compliance.py). Presentation only.
export const COMPLIANCE = {
  green: { color: 'var(--g)', label: 'erfüllt (80–120 %)', short: '✓' },
  yellow: { color: 'var(--y)', label: 'teilweise (50–79 / 121–150 %)', short: '~' },
  orange: { color: 'var(--o)', label: 'stark abweichend', short: '!' },
  red: { color: 'var(--r)', label: 'verpasst', short: '✗' },
  planned: { color: 'var(--tx3)', label: 'geplant', short: '' },
  unplanned: { color: 'var(--c)', label: 'ungeplant', short: '+' },
  rest: { color: 'var(--ln2)', label: 'Ruhetag', short: '' },
} as const;
export type ComplianceKey = keyof typeof COMPLIANCE;

export function ComplianceLegend({ keys = ['green', 'yellow', 'orange', 'red', 'planned', 'unplanned'] }: { keys?: ComplianceKey[] }) {
  return (
    <span className="hidden lg:flex items-center gap-2.5 text-[11px] text-tx3 font-normal">
      {keys.map(k => (
        <span key={k} className="inline-flex items-center gap-1"><span className="w-2 h-2 rounded-[2px]" style={{ background: COMPLIANCE[k].color }} />{COMPLIANCE[k].label.split(' (')[0]}</span>
      ))}
    </span>
  );
}
