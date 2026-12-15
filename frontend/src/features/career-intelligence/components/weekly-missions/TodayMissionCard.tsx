import { ArrowRight, CheckCircle2, Clock, Compass } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { MissionAssignmentItem } from '../../types/weeklyMissions';
import DepthCard3D from '../DepthCard3D';
import {
  getDayLabel,
  getDifficultyBadge,
  getEvaluationModeLabel,
  getSourceReasonLabel,
  getStatusBadge,
} from './missionUiUtils';

interface TodayMissionCardProps {
  assignment: MissionAssignmentItem | null;
}

export default function TodayMissionCard({ assignment }: TodayMissionCardProps) {
  if (!assignment) {
    return (
      <DepthCard3D className="p-5 sm:p-6">
        <div className="flex items-start gap-3">
          <Compass size={20} className="text-blue-600 shrink-0 mt-0.5" />
          <div>
            <h3 className="text-base font-bold text-slate-900">Today&apos;s Mission</h3>
            <p className="text-sm text-slate-600 mt-1">
              No active missions remain for today. Browse the Mission Catalogue or adjust your learning tracks to explore more.
            </p>
          </div>
        </div>
      </DepthCard3D>
    );
  }

  const statusBadge = getStatusBadge(assignment.status);
  const diffBadge = getDifficultyBadge(assignment.difficulty);
  const isDone = assignment.status === 'verified' || assignment.status === 'self_completed';

  return (
    <DepthCard3D className="p-5 sm:p-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-bold uppercase tracking-wider text-blue-700">
            Today&apos;s Focus · {getDayLabel(assignment.day_index)} ({assignment.scheduled_date})
          </span>
          <span className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full border ${statusBadge.className}`}>
            {statusBadge.label}
          </span>
        </div>
        <span className="text-xs font-medium text-slate-500">
          {getSourceReasonLabel(assignment.source_reason)}
        </span>
      </div>

      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div className="space-y-2">
          <h3 className="text-xl font-bold text-slate-900">{assignment.title}</h3>
          <p className="text-sm text-slate-600">{assignment.description}</p>
          {assignment.recommendation_reason ? (
            <p className="text-xs text-blue-800 bg-blue-50/80 border border-blue-200/80 rounded-lg px-3 py-1.5">
              <strong>Why recommended:</strong> {assignment.recommendation_reason}
            </p>
          ) : null}
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <span className="text-xs font-semibold text-slate-800 bg-slate-100 px-2.5 py-1 rounded-lg">
              {assignment.technology_name}
            </span>
            <span className={`text-xs font-semibold px-2.5 py-1 rounded-lg border capitalize ${diffBadge}`}>
              {assignment.difficulty}
            </span>
            <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 bg-white border border-slate-200 px-2.5 py-1 rounded-lg">
              <Clock size={12} />
              {assignment.estimated_minutes} min
            </span>
            <span className="text-xs font-medium text-slate-600 bg-white border border-slate-200 px-2.5 py-1 rounded-lg">
              {getEvaluationModeLabel(assignment.evaluation_mode)}
            </span>
          </div>
        </div>

        <Link
          to={`/career-intelligence/missions/${assignment.assignment_id}`}
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold bg-blue-600 text-white hover:bg-blue-700 transition-colors shrink-0"
        >
          <span>{isDone ? 'Review Submission' : assignment.attempts_count > 0 ? 'Continue Mission' : 'Start Mission'}</span>
          <ArrowRight size={15} />
        </Link>
      </div>

      {assignment.learning_objectives.length > 0 ? (
        <div className="border-t border-slate-200/80 pt-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
            Learning Objectives
          </p>
          <ul className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-xs text-slate-700">
            {assignment.learning_objectives.map((obj, idx) => (
              <li key={idx} className="flex items-start gap-1.5">
                <CheckCircle2 size={13} className="text-cyan-600 shrink-0 mt-0.5" />
                <span>{obj}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </DepthCard3D>
  );
}
