import { useState } from 'react';
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  Lightbulb,
  ListChecks,
} from 'lucide-react';
import type { AssignmentDetailResponse } from '../../types/weeklyMissions';
import { getDifficultyBadge, getEvaluationModeLabel, getStatusBadge } from './missionUiUtils';

interface MissionInstructionsPanelProps {
  assignment: AssignmentDetailResponse;
}

export default function MissionInstructionsPanel({
  assignment,
}: MissionInstructionsPanelProps) {
  const [showHints, setShowHints] = useState(false);
  const statusBadge = getStatusBadge(assignment.status);

  return (
    <div className="ci-card-3d p-5 sm:p-6 space-y-5 bg-white/95">
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-blue-700 bg-blue-50 px-2.5 py-0.5 rounded-full">
            {assignment.technology_name}
          </span>
          <span
            className={`text-xs font-semibold px-2.5 py-0.5 rounded-full border capitalize ${getDifficultyBadge(
              assignment.difficulty
            )}`}
          >
            {assignment.difficulty}
          </span>
          <span className={`text-xs font-semibold px-2.5 py-0.5 rounded-full border ${statusBadge.className}`}>
            {statusBadge.label}
          </span>
          <span className="inline-flex items-center gap-1 text-xs text-slate-600 bg-slate-100 px-2.5 py-0.5 rounded-full">
            <Clock size={12} />
            {assignment.estimated_minutes} min
          </span>
          <span className="text-xs text-slate-600 bg-slate-100 px-2.5 py-0.5 rounded-full">
            {getEvaluationModeLabel(assignment.evaluation_mode)}
          </span>
        </div>

        <h2 className="text-xl font-bold text-slate-900">{assignment.title}</h2>
        <p className="text-sm text-slate-600">{assignment.description}</p>
      </div>

      <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-1.5">
        <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700">
          Instructions
        </h3>
        <p className="text-sm text-slate-800 whitespace-pre-wrap leading-relaxed">
          {assignment.instructions_md}
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {assignment.learning_objectives.length > 0 ? (
          <div className="space-y-1.5">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
              <CheckCircle2 size={13} className="text-blue-600" />
              <span>Learning Objectives</span>
            </h3>
            <ul className="space-y-1 text-xs text-slate-700">
              {assignment.learning_objectives.map((obj, idx) => (
                <li key={idx} className="flex items-start gap-1.5">
                  <span className="text-blue-600 font-bold">·</span>
                  <span>{obj}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {assignment.acceptance_criteria.length > 0 ? (
          <div className="space-y-1.5">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
              <ListChecks size={13} className="text-emerald-600" />
              <span>Acceptance Criteria</span>
            </h3>
            <ul className="space-y-1 text-xs text-slate-700">
              {assignment.acceptance_criteria.map((c, idx) => (
                <li key={idx} className="flex items-start gap-1.5">
                  <span className="text-emerald-600 font-bold">·</span>
                  <span>{c}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>

      {assignment.prerequisites.length > 0 ? (
        <div className="text-xs text-slate-600">
          <span className="font-semibold text-slate-800">Prerequisites: </span>
          {assignment.prerequisites.join(', ')}
        </div>
      ) : null}

      {assignment.hints.length > 0 ? (
        <div className="border-t border-slate-200 pt-3">
          <button
            type="button"
            onClick={() => setShowHints((prev) => !prev)}
            aria-expanded={showHints}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-amber-700 hover:text-amber-800"
          >
            <Lightbulb size={14} />
            <span>{showHints ? 'Hide Hints' : `Show Hints (${assignment.hints.length})`}</span>
            {showHints ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
          </button>
          {showHints ? (
            <ul className="mt-2 space-y-1 text-xs text-slate-700 bg-amber-50/70 border border-amber-200/80 rounded-xl p-3">
              {assignment.hints.map((hint, i) => (
                <li key={i}>· {hint}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}

      {assignment.resources.length > 0 ? (
        <div className="border-t border-slate-200 pt-3 space-y-1.5">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600">
            Learning Resources
          </h3>
          <div className="flex flex-wrap gap-2">
            {assignment.resources.map((url, idx) => (
              <a
                key={idx}
                href={url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline bg-blue-50 px-2.5 py-1 rounded-lg"
              >
                <span>Reference {idx + 1}</span>
                <ExternalLink size={11} />
              </a>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
