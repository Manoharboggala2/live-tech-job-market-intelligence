import { Award, CheckCircle2, Layers, ShieldCheck } from 'lucide-react';
import type {
  MissionAssignmentItem,
  SkillEvidenceResponse,
  WeeklyMissionsSummaryResponse,
} from '../../types/weeklyMissions';

interface LearningProgressOverviewProps {
  summary: WeeklyMissionsSummaryResponse | null;
  assignments: MissionAssignmentItem[];
  evidence: SkillEvidenceResponse | null;
}

export default function LearningProgressOverview({
  summary,
  assignments,
  evidence,
}: LearningProgressOverviewProps) {
  const techCounts = new Map<string, { total: number; done: number }>();
  for (const a of assignments) {
    const entry = techCounts.get(a.technology_name) ?? { total: 0, done: 0 };
    entry.total += 1;
    if (a.status === 'verified' || a.status === 'self_completed') {
      entry.done += 1;
    }
    techCounts.set(a.technology_name, entry);
  }

  const totalAssigned = summary?.total_assigned ?? assignments.length;
  const completedTotal =
    (summary?.verified_count ?? 0) + (summary?.self_completed_count ?? 0);
  const completionRate =
    totalAssigned > 0 ? Math.round((completedTotal / totalAssigned) * 100) : 0;

  return (
    <section aria-label="Learning progress and weekly summary" className="space-y-4">
      <h3 className="text-base font-bold text-slate-900">Weekly Summary &amp; Learning Progress</h3>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="ci-card-3d p-4 space-y-1">
          <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
            <CheckCircle2 size={14} className="text-emerald-600" />
            <span>Completion Rate</span>
          </div>
          <p className="text-2xl font-bold text-slate-900">{completionRate}%</p>
          <p className="text-xs text-slate-500">
            {completedTotal} of {totalAssigned} assigned
          </p>
        </div>

        <div className="ci-card-3d p-4 space-y-1">
          <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
            <ShieldCheck size={14} className="text-blue-600" />
            <span>Verified Pass Rate</span>
          </div>
          <p className="text-2xl font-bold text-slate-900">
            {summary?.verified_pass_rate_pct ?? 0}%
          </p>
          <p className="text-xs text-slate-500">
            {summary?.verified_count ?? 0} verified · {summary?.submitted_pending_count ?? 0} pending
          </p>
        </div>

        <div className="ci-card-3d p-4 space-y-1">
          <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
            <Award size={14} className="text-cyan-600" />
            <span>Skill Evidence</span>
          </div>
          <p className="text-2xl font-bold text-slate-900">
            {evidence?.total_verified_evidence ?? 0}
          </p>
          <p className="text-xs text-slate-500">
            +{evidence?.total_self_reported_evidence ?? 0} self-reported
          </p>
        </div>

        <div className="ci-card-3d p-4 space-y-1">
          <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
            <Layers size={14} className="text-indigo-600" />
            <span>Technologies Practised</span>
          </div>
          <p className="text-2xl font-bold text-slate-900">{techCounts.size}</p>
          <p className="text-xs text-slate-500">
            {summary?.skipped_count ?? 0} skipped · {summary?.remaining_count ?? 0} remaining
          </p>
        </div>
      </div>

      {techCounts.size > 0 ? (
        <div className="ci-card-3d p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2.5">
            Technology Activity This Week
          </p>
          <div className="flex flex-wrap gap-2">
            {Array.from(techCounts.entries()).map(([tech, counts]) => (
              <div
                key={tech}
                className="text-xs bg-slate-50 border border-slate-200 rounded-lg px-3 py-1.5 flex items-center gap-2"
              >
                <span className="font-semibold text-slate-800">{tech}</span>
                <span className="text-slate-500">
                  {counts.done}/{counts.total} done
                </span>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  );
}
