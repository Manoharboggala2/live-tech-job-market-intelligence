import { Award, CheckCircle2, ShieldAlert } from 'lucide-react';
import type { SkillEvidenceResponse } from '../../types/weeklyMissions';
import CareerEmptyState from '../CareerEmptyState';
import { getProficiencyBadge } from './missionUiUtils';

interface SkillEvidencePanelProps {
  evidence: SkillEvidenceResponse | null;
}

export default function SkillEvidencePanel({ evidence }: SkillEvidencePanelProps) {
  if (!evidence) {
    return (
      <CareerEmptyState
        title="No skill evidence available"
        description="Complete verified missions to build technical skill evidence."
      />
    );
  }

  return (
    <section aria-label="Skill evidence" className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-base font-bold text-slate-900">Verified Skill Evidence</h3>
          <p className="text-xs text-slate-600">
            Proficiency signals (Emerging, Practiced, Demonstrated) are computed by the backend from verified mission diversity and difficulty.
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs">
          <span className="inline-flex items-center gap-1 font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-2.5 py-1 rounded-full">
            <CheckCircle2 size={12} />
            {evidence.total_verified_evidence} Verified
          </span>
          <span className="inline-flex items-center gap-1 font-semibold text-slate-700 bg-slate-100 border border-slate-200 px-2.5 py-1 rounded-full">
            <ShieldAlert size={12} />
            {evidence.total_self_reported_evidence} Self-reported
          </span>
        </div>
      </div>

      {evidence.demonstrated_skills.length === 0 ? (
        <CareerEmptyState
          title="No skill evidence recorded yet"
          description="Pass an auto-graded quiz, rubric mission, or submit project evidence to start building your skill record."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
          {evidence.demonstrated_skills.map((skill) => {
            const badge = getProficiencyBadge(skill.proficiency_signal);
            return (
              <div key={skill.skill_id} className="ci-card-3d p-4 space-y-2.5 bg-white/90">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Award size={16} className="text-blue-600" />
                    <h4 className="text-sm font-bold text-slate-900">{skill.skill_name}</h4>
                  </div>
                  <span
                    className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full border ${badge.className}`}
                  >
                    {badge.label}
                  </span>
                </div>

                <div className="grid grid-cols-3 gap-2 text-center bg-slate-50 rounded-lg p-2 text-xs">
                  <div>
                    <p className="text-[10px] text-slate-500">Verified</p>
                    <p className="font-bold text-emerald-700">{skill.verified_count}</p>
                  </div>
                  <div>
                    <p className="text-[10px] text-slate-500">Self-report</p>
                    <p className="font-bold text-slate-700">{skill.self_reported_count}</p>
                  </div>
                  <div>
                    <p className="text-[10px] text-slate-500">Missions</p>
                    <p className="font-bold text-blue-700">{skill.distinct_missions_count}</p>
                  </div>
                </div>

                <p className="text-[11px] text-slate-500 capitalize">
                  Highest verified tier: <strong className="text-slate-700">{skill.highest_difficulty}</strong>
                  {skill.is_profile_confirmed ? (
                    <span className="ml-2 text-emerald-700 font-semibold">· Profile Confirmed</span>
                  ) : null}
                </p>
              </div>
            );
          })}
        </div>
      )}

      {evidence.recent_evidence.length > 0 ? (
        <div className="ci-card-3d p-4 space-y-2.5">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Recent Evidence History
          </h4>
          <ul className="divide-y divide-slate-100">
            {evidence.recent_evidence.map((ev) => (
              <li key={ev.evidence_id} className="py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div>
                  <span className="font-semibold text-slate-900">{ev.mission_title}</span>
                  <span className="text-slate-500 ml-2">({ev.skill_name})</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="capitalize px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                    {ev.evidence_level.replace('_', ' ')}
                  </span>
                  <span className="text-slate-400">
                    {new Date(ev.verified_at).toLocaleDateString()}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
