import { AlertTriangle, CheckCircle2, Lock, Route, TrendingUp } from 'lucide-react';
import type { SkillGapPathwaysResponse } from '../../types/weeklyMissions';
import CareerEmptyState from '../CareerEmptyState';

interface SkillGapPathwaysPanelProps {
  pathwaysData: SkillGapPathwaysResponse | null;
}

export default function SkillGapPathwaysPanel({
  pathwaysData,
}: SkillGapPathwaysPanelProps) {
  if (!pathwaysData) {
    return (
      <CareerEmptyState
        title="Skill-gap pathways unavailable"
        description="Unable to load market-backed skill-gap pathways right now."
      />
    );
  }

  if (!pathwaysData.market_data_available) {
    return (
      <CareerEmptyState
        variant="warning"
        title="Market intelligence data unavailable"
        description="No active job-market snapshots or skill demand records are available to compute skill-gap pathways."
      />
    );
  }

  return (
    <section aria-label="Skill-gap learning pathways" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-base font-bold text-slate-900">Skill-Gap Learning Pathways</h3>
          <p className="text-xs text-slate-600">
            Ordered multi-step progressions addressing high-demand skills missing from your confirmed profile
            {pathwaysData.target_role ? ` for ${pathwaysData.target_role}` : ''}.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          {pathwaysData.market_snapshot_date ? (
            <span className="px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
              Snapshot: {pathwaysData.market_snapshot_date} ({pathwaysData.active_jobs_population.toLocaleString()} active jobs)
            </span>
          ) : null}
          {pathwaysData.market_data_stale ? (
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-semibold">
              <AlertTriangle size={12} />
              Stale Market Snapshot
            </span>
          ) : null}
        </div>
      </div>

      {pathwaysData.pathways.length === 0 ? (
        <CareerEmptyState
          title="No unaddressed market skill gaps"
          description="Your confirmed skills cover the top market-demanded skills in the current dataset."
        />
      ) : (
        <div className="space-y-4">
          {pathwaysData.pathways.map((pathway) => (
            <div key={pathway.skill_id} className="ci-card-3d p-4 sm:p-5 space-y-3 bg-white/95">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Route size={16} className="text-blue-600" />
                  <h4 className="text-sm font-bold text-slate-900">{pathway.skill_name}</h4>
                  {pathway.technology_name && pathway.technology_name !== pathway.skill_name ? (
                    <span className="text-xs text-slate-500">({pathway.technology_name})</span>
                  ) : null}
                </div>

                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="px-2.5 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200 font-semibold">
                    {pathway.market_job_count.toLocaleString()} jobs · {pathway.market_company_count.toLocaleString()} companies
                  </span>
                  {pathway.demand_delta_pct !== null && pathway.demand_delta_pct !== undefined ? (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
                      <TrendingUp size={11} />
                      {pathway.demand_delta_pct > 0 ? `+${pathway.demand_delta_pct}%` : `${pathway.demand_delta_pct}%`}
                    </span>
                  ) : null}
                </div>
              </div>

              {pathway.coverage_status === 'unavailable' || pathway.steps.length === 0 ? (
                <p className="text-xs text-slate-600 bg-slate-50 border border-slate-200 rounded-xl p-3">
                  Learning coverage unavailable: no curated mission templates exist for {pathway.skill_name} yet.
                </p>
              ) : (
                <ol className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
                  {pathway.steps.map((step) => (
                    <li
                      key={step.template_id}
                      className={`p-3 rounded-xl border text-xs space-y-1.5 ${
                        step.status === 'completed_verified'
                          ? 'bg-emerald-50/70 border-emerald-200'
                          : step.status === 'locked_prerequisite'
                          ? 'bg-slate-50 border-slate-200 opacity-75'
                          : 'bg-white border-slate-200'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className="font-bold text-slate-700">
                          Step {step.step_order} · <span className="capitalize">{step.difficulty}</span>
                        </span>
                        {step.status === 'completed_verified' ? (
                          <CheckCircle2 size={13} className="text-emerald-600" />
                        ) : step.status === 'locked_prerequisite' ? (
                          <Lock size={13} className="text-slate-400" />
                        ) : null}
                      </div>
                      <p className="font-semibold text-slate-900">{step.title}</p>
                      <p className="text-[11px] text-slate-500">
                        {step.estimated_minutes} min · {step.status.replace('_', ' ')}
                      </p>
                    </li>
                  ))}
                </ol>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
