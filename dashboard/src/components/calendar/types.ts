// Payload of `python -m training view calendar` (training/views/calendar.py).
import type { ComplianceKey } from '../kit/compliance';

export type Verdict = 'GREEN' | 'AMBER' | 'RED';

export interface CalEinheit {
  kind: 'run' | 'bike' | 'strength' | 'footwork' | 'rest' | null;
  title: string;
  duration: string;
  minutes: number | null;
  cancelled: boolean;
  activityIds: number[];
  doneMin: number | null;
  compliance: ComplianceKey | null;   // null = not judged (footwork, rest, cancelled)
  compliancePct: number | null;
  byFeedback?: boolean;
  rating?: string | null;
}

export interface CalActivity {
  id: number;
  day: string;
  start: string;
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
  extra: boolean;
  compliance: ComplianceKey | null;
  rating?: string | null;
}

export interface CalMetrics {
  sleepMin: number | null; hrv: number | null; rhr: number | null; bodyKg: number | null;
  kcal: number | null; proteinG: number | null; carbsG: number | null; proteinGkg: number | null;
}

export interface CalDay {
  date: string;
  weekday: string;
  inMonth: boolean;
  isToday: boolean;
  isPast: boolean;
  einheiten: CalEinheit[];
  activities: CalActivity[];
  planMd: string;
  feedback: { title: string; rating: string | null; summary: string | null }[];
  readiness: { verdict: Verdict | null; reasons: string[] } | null;
  metrics: CalMetrics | null;
  trimp: number | null;
}

export interface CalSummary {
  plannedMin: number;
  doneMin: number;
  runKm: number;
  runHm: number;
  trimp: number | null;
  sessions: number;
  sessionsPlanned: number;
  sessionsDone: number;
  compliancePct: number | null;
  complianceKey: ComplianceKey;
  readiness: { GREEN: number; AMBER: number; RED: number; none: number };
}

export interface CalWeek { year: number; week: number; monday: string; hasPlan: boolean; days: CalDay[]; summary: CalSummary; }
export interface CalOverlay { start: string; end: string; label: string; kind: 'event' | 'injury'; notes: string; }
export interface CalRace { date: string; name: string; outcome: string; distanceKm: number | null; vertHm: number | null; current: boolean; }

export interface CalendarData {
  month: string;
  label: string;
  today: string;
  sport: string;
  start: string;
  end: string;
  prev: string;
  next: string;
  current: string;
  isCurrentMonth: boolean;
  weeks: CalWeek[];
  totals: CalSummary;
  overlays: CalOverlay[];
  races: CalRace[];
}
