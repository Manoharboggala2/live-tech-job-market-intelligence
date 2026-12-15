import type {
  AssignmentStatus,
  EvaluationMode,
  EvaluationStatus,
  MissionDifficulty,
  ProficiencySignal,
  SourceReason,
} from '../../types/weeklyMissions';

const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'] as const;

export function getDayLabel(dayIndex: number): string {
  return DAY_NAMES[dayIndex - 1] || `Day ${dayIndex}`;
}

export function getStatusBadge(status: AssignmentStatus): { label: string; className: string } {
  switch (status) {
    case 'verified':
      return {
        label: 'Verified',
        className: 'bg-emerald-50 text-emerald-700 border-emerald-200',
      };
    case 'self_completed':
      return {
        label: 'Self-completed',
        className: 'bg-teal-50 text-teal-700 border-teal-200',
      };
    case 'submitted':
      return {
        label: 'Pending Review',
        className: 'bg-amber-50 text-amber-700 border-amber-200',
      };
    case 'in_progress':
      return {
        label: 'In Progress',
        className: 'bg-blue-50 text-blue-700 border-blue-200',
      };
    case 'skipped':
      return {
        label: 'Skipped',
        className: 'bg-slate-100 text-slate-500 border-slate-200',
      };
    case 'expired':
      return {
        label: 'Expired',
        className: 'bg-rose-50 text-rose-700 border-rose-200',
      };
    default:
      return {
        label: 'Assigned',
        className: 'bg-slate-50 text-slate-700 border-slate-200',
      };
  }
}

export function getDifficultyBadge(difficulty: MissionDifficulty): string {
  switch (difficulty) {
    case 'beginner':
      return 'bg-emerald-50 text-emerald-700 border-emerald-200';
    case 'intermediate':
      return 'bg-sky-50 text-sky-700 border-sky-200';
    case 'advanced':
      return 'bg-indigo-50 text-indigo-700 border-indigo-200';
  }
}

export function getEvaluationModeLabel(mode: EvaluationMode): string {
  switch (mode) {
    case 'deterministic_quiz':
      return 'Auto-graded Quiz';
    case 'structured_rubric':
      return 'Structured Rubric';
    case 'self_report_evidence':
      return 'Self-reported Evidence';
    case 'deferred_sandbox':
      return 'Code / SQL (Queued)';
  }
}

export function getSourceReasonLabel(reason: SourceReason): string {
  switch (reason) {
    case 'role_gap':
      return 'Role Skill Gap';
    case 'market_demand':
      return 'Market Demand';
    case 'user_selected':
      return 'Your Selected Track';
    case 'adaptive_review':
      return 'Adaptive Reinforcement';
  }
}

export function getEvalStatusBadge(status: EvaluationStatus): { label: string; className: string } {
  switch (status) {
    case 'passed':
      return { label: 'Passed', className: 'bg-emerald-50 text-emerald-700 border-emerald-200' };
    case 'failed':
      return { label: 'Needs Retry', className: 'bg-rose-50 text-rose-700 border-rose-200' };
    case 'pending':
      return { label: 'Pending Sandbox', className: 'bg-amber-50 text-amber-700 border-amber-200' };
    case 'needs_review':
      return { label: 'Self-reported', className: 'bg-teal-50 text-teal-700 border-teal-200' };
    case 'error':
      return { label: 'Error', className: 'bg-rose-50 text-rose-700 border-rose-200' };
  }
}

export function getProficiencyBadge(signal: ProficiencySignal): { label: string; className: string } {
  switch (signal) {
    case 'demonstrated':
      return {
        label: 'Demonstrated',
        className: 'bg-emerald-50 text-emerald-700 border-emerald-200',
      };
    case 'practiced':
      return {
        label: 'Practiced',
        className: 'bg-blue-50 text-blue-700 border-blue-200',
      };
    case 'emerging':
      return {
        label: 'Emerging',
        className: 'bg-slate-50 text-slate-700 border-slate-200',
      };
  }
}
