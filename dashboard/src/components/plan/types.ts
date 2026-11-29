// Payload of `python -m training view plan` (training/views/plan.py).
import type { Segment, ZoneInfo } from './ZoneBar';
import type { ComplianceKey } from '../kit/compliance';

export type DayStatus = 'done' | 'missed' | 'today' | 'planned' | 'rest';
export type EinheitState = 'done' | 'missed' | 'today' | 'planned' | 'untracked' | 'cancelled' | 'rest';

export interface PlanEinheit {
  kind: 'run' | 'bike' | 'strength' | 'footwork' | 'rest' | null;
  title: string;
  duration: string;
  minutes: number | null;
  body: string;
  pageRefs: string[];
  strengthTag: string | null;
  cancelled: boolean;
  segments: Segment[];
  zone: string | null;
  activityIds: number[];
  state: EinheitState;
  byFeedback?: boolean;   // done only by a feedback entry (no .fit yet)
  compliance: ComplianceKey;        // training/compliance.py; 'rest' = not judged (footwork, cancelled)
  compliancePct: number | null;
}

export interface PlanActivity {
  id: number;
  day: string;
  start: string;          // HH:MM local
  kind: 'run' | 'bike' | 'strength' | 'other';
  sport: string;
  subSport: string | null;
  km: number | null;
  min: number | null;
  avgHr: number | null;
  maxHr: number | null;
  hm: number | null;
  kcal: number | null;
  pace: number | null;
  extra: boolean;         // backs no planned Einheit
}

export interface PlanFeedback { date: string; title: string; content: string; rating: string | null; summary: string | null; }

export interface PlanReadiness {
  verdict: 'GREEN' | 'AMBER' | 'RED' | null;
  reasons: string[];
  notes: string[];
  frozen: boolean;
  hrvFlag: boolean | null; rhrFlag: boolean | null; sleepFlag: boolean | null;
  hrvBase: number | null; rhrBase: number | null; sleepBase: number | null; hrvZ: number | null;
}

export interface PlanMetrics {
  sleepMin: number | null; hrv: number | null; rhr: number | null; bodyKg: number | null;
  kcal: number | null; proteinG: number | null; carbsG: number | null; proteinGkg: number | null;
}

export interface PlanDay {
  date: string;
  weekday: string;        // "Mo"
  isToday: boolean;
  isPast: boolean;
  status: DayStatus;
  einheiten: PlanEinheit[];
  note: string;           // text of a day without Einheiten ("Ruhetag …")
  activities: PlanActivity[];
  extras: number;
  feedback: PlanFeedback[];
  readiness: PlanReadiness | null;
  metrics: PlanMetrics | null;
  compliance: ComplianceKey;
  compliancePct: number | null;
  plannedMin: number | null;
  doneMin: number;
}

export interface PlanGate {
  verdict: 'PASS' | 'WARN' | 'FAIL';
  checks: { level: 'PASS' | 'WARN' | 'FAIL'; text: string }[];
  plannedRun: number; plannedBike: number; baselineRun: number | null; acwr: number | null; projectedTrimp: number | null;
}

export interface WeekRef { year: number; week: number; }

export interface PlanData {
  year: number | null;
  week: number | null;
  monday: string | null;
  sunday: string | null;
  today: string;
  hasPlan: boolean;
  title: string;
  philosophy: string;
  intro: string;
  sections: { title: string; md: string }[];
  summaryTable: string;
  legacy: boolean;
  problems: string[];
  days: PlanDay[];
  totals: {
    planned: { runMin: number; bikeMin: number; strength: number; sessions: number };
    actual: { runMin: number; runKm: number; runHm: number; runN: number; runAvgHr: number | null; bikeMin: number; bikeKm: number; strength: number; strengthMin: number };
    runCompliance: ComplianceKey;
    runCompliancePct: number | null;
    done: number;
    missed: number;
  } | null;
  plangate: PlanGate | null;
  trend: { year: number; week: number; start: string; km: number; min: number; hm: number }[];
  range: { key: string; days: number; weeks: number } | null;
  weight: {
    latest_kg: number | null; latest_day: string | null; avg_7d: number | null; n_7d: number;
    delta_7d: number | null; delta_28d: number | null; warning: 'loss' | 'gain' | null; limit_kg: number;
    series: { day: string; kg: number }[];
  } | null;
  zones: ZoneInfo[];
  prev: WeekRef | null;
  next: WeekRef | null;
  isCurrentWeek: boolean;
  currentWeek: WeekRef | null;
  verifyNote: string | null;
}

export const EMPTY_PLAN: PlanData = {
  year: null, week: null, monday: null, sunday: null, today: '', hasPlan: false, title: '', philosophy: '', intro: '',
  sections: [], summaryTable: '', legacy: false, problems: [], days: [], totals: null, plangate: null, trend: [], range: null,
  weight: null, zones: [], prev: null, next: null, isCurrentWeek: false, currentWeek: null, verifyNote: null,
};
