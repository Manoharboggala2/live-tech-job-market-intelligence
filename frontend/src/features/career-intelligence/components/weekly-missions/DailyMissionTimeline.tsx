import { CheckCircle2, Clock, FastForward, Play } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { MissionAssignmentItem } from '../../types/weeklyMissions';
import { getDayLabel, getDifficultyBadge, getStatusBadge } from './missionUiUtils';

interface DailyMissionTimelineProps {
  assignments: MissionAssignmentItem[];
  skippingId: string | null;
  onSkip: (assignmentId: string) => void;
}

export default function DailyMissionTimeline({
  assignments,
  skippingId,
  onSkip,
}: DailyMissionTimelineProps) {
  const byDay = new Map<number, MissionAssignmentItem[]>();
  for (let d = 1; d <= 7; d += 1) {
    byDay.set(d, []);
  }
  for (const item of assignments) {
    const list = byDay.get(item.day_index) ?? [];
    list.push(item);
    byDay.set(item.day_index, list);
  }

  return (
    <section aria-label="Monday to Sunday learning timeline" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-bold text-slate-900">Monday–Sunday Timeline</h3>
        <span className="text-xs text-slate-500">
          Missed or skipped days never lock upcoming missions.
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3.5">
        {Array.from(byDay.entries()).map(([dayIdx, items]) => (
          <div
            key={dayIdx}
            className="ci-card-3d p-4 flex flex-col justify-between gap-3 bg-white/90"
          >
            <div className="space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-700">
                  {getDayLabel(dayIdx)}
                </span>
                <span className="text-[11px] text-slate-500">Day {dayIdx}</span>
              </div>

              {items.length === 0 ? (
                <p className="text-xs text-slate-500 py-3">
                  No mission scheduled for this day.
                </p>
              ) : (
                items.map((mission) => {
                  const statusBadge = getStatusBadge(mission.status);
                  const diffClass = getDifficultyBadge(mission.difficulty);
                  const isCompleted =
                    mission.status === 'verified' || mission.status === 'self_completed';
                  const canSkip =
                    mission.status === 'assigned' ||
                    mission.status === 'in_progress' ||
                    mission.status === 'expired';

                  return (
                    <div key={mission.assignment_id} className="space-y-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span
                          className={`inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full border ${statusBadge.className}`}
                        >
                          {isCompleted ? <CheckCircle2 size={11} /> : null}
                          {statusBadge.label}
                        </span>
                        {mission.is_weekly_project ? (
                          <span className="text-[10px] font-semibold uppercase tracking-wide px-2 py-0.5 rounded-full bg-cyan-50 text-cyan-700 border border-cyan-200">
                            Mini Project
                          </span>
                        ) : null}
                      </div>

                      <h4 className="text-sm font-semibold text-slate-900 leading-snug">
                        {mission.title}
                      </h4>

                      {mission.recommendation_reason ? (
                        <p className="text-[11px] text-slate-600 line-clamp-2">
                          {mission.recommendation_reason}
                        </p>
                      ) : null}

                      <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-slate-600">
                        <span className="font-medium text-slate-800">{mission.technology_name}</span>
                        <span>·</span>
                        <span className={`px-1.5 py-0.5 rounded border capitalize ${diffClass}`}>
                          {mission.difficulty}
                        </span>
                        <span className="inline-flex items-center gap-0.5">
                          <Clock size={11} />
                          {mission.estimated_minutes}m
                        </span>
                      </div>

                      <div className="flex items-center gap-2 pt-1">
                        <Link
                          to={`/career-intelligence/missions/${mission.assignment_id}`}
                          className="inline-flex items-center gap-1 text-xs font-semibold px-2.5 py-1.5 rounded-lg bg-slate-900 text-white hover:bg-slate-800 transition-colors"
                        >
                          <Play size={11} />
                          <span>{isCompleted ? 'Review' : 'Open'}</span>
                        </Link>
                        {canSkip ? (
                          <button
                            type="button"
                            onClick={() => onSkip(mission.assignment_id)}
                            disabled={skippingId === mission.assignment_id}
                            className="inline-flex items-center gap-1 text-xs font-medium px-2.5 py-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-50 transition-colors"
                          >
                            <FastForward size={11} />
                            <span>{skippingId === mission.assignment_id ? 'Skipping...' : 'Skip'}</span>
                          </button>
                        ) : null}
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
