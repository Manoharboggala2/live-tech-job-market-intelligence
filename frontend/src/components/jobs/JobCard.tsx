import { Link, useLocation } from 'react-router-dom';
import {
  Briefcase,
  Building2,
  Calendar,
  DollarSign,
  ExternalLink,
  MapPin,
} from 'lucide-react';
import SkillBadge from '../common/SkillBadge';
import SaveJobButton from './SaveJobButton';
import { formatExperienceLevelLabel, formatSalaryRange, isSafeExternalUrl } from '../../services/jobsApi';
import type { JobSummaryItem } from '../../types/jobs';

const WORK_MODE_BADGE: Record<string, { label: string; className: string }> = {
  remote: { label: 'Remote', className: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  hybrid: { label: 'Hybrid', className: 'bg-blue-50 text-blue-700 border-blue-200' },
  on_site: { label: 'On-site', className: 'bg-amber-50 text-amber-700 border-amber-200' },
  unknown: { label: 'Unspecified', className: 'bg-gray-100 text-gray-600 border-gray-200' },
};

interface JobCardProps {
  job: JobSummaryItem;
  isSaved?: boolean;
  onToggleSave?: (jobId: number, nextSaved: boolean) => void;
}

export default function JobCard({ job, isSaved = false, onToggleSave }: JobCardProps) {
  const location = useLocation();
  const detailTarget = { pathname: `/jobs/${job.job_id}`, search: location.search };
  const wm = WORK_MODE_BADGE[job.work_mode] ?? WORK_MODE_BADGE.unknown;
  const salaryText = formatSalaryRange(
    job.salary_min,
    job.salary_max,
    job.salary_currency,
    job.salary_period
  );
  const safeApplyUrl = isSafeExternalUrl(job.job_url) ? job.job_url : null;
  const visibleSkills = job.skills.slice(0, 6);
  const extraSkillCount = Math.max(0, job.skills.length - visibleSkills.length);
  const expLevel = job.experience_level ?? 'not_specified';
  const expStatus = job.experience_classification_status ?? 'not_specified';
  const isConfirmedFresher = expLevel === 'fresher' && expStatus === 'confirmed';

  return (
    <article
      data-testid={`job-card-${job.job_id}`}
      className="bg-white border border-gray-200 rounded-lg p-5 hover:border-blue-300 transition-colors"
    >
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to={detailTarget}
              className="text-base font-semibold text-gray-900 hover:text-blue-600 transition-colors"
            >
              {job.title}
            </Link>
            <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${wm.className}`}>
              {wm.label}
            </span>
            {isConfirmedFresher && (
              <span
                data-testid={`fresher-friendly-badge-${job.job_id}`}
                className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold border bg-teal-50 text-teal-800 border-teal-200"
              >
                Fresher Friendly
              </span>
            )}
            {expLevel !== 'not_specified' && !isConfirmedFresher && (
              <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border bg-indigo-50 text-indigo-700 border-indigo-200">
                {formatExperienceLevelLabel(expLevel)}
              </span>
            )}
          </div>

          <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-gray-600">
            <span className="inline-flex items-center gap-1 font-medium text-gray-800">
              <Building2 size={13} className="text-gray-400" />
              {job.company_name}
            </span>
            <span className="inline-flex items-center gap-1">
              <MapPin size={13} className="text-gray-400" />
              {job.location_label}
              {job.country_code !== 'XX' ? ` (${job.country_code})` : ''}
            </span>
            <span className="inline-flex items-center gap-1">
              <Briefcase size={13} className="text-gray-400" />
              {job.technology_role} · {job.employment_type}
            </span>
            <span className="inline-flex items-center gap-1">
              <Calendar size={13} className="text-gray-400" />
              {job.posted_date || 'Date unspecified'}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2 sm:flex-shrink-0">
          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium bg-slate-100 text-slate-700 capitalize">
            {job.source_name}
          </span>
        </div>
      </div>

      {salaryText && (
        <div className="mt-2.5 inline-flex items-center gap-1 text-xs font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 rounded px-2 py-0.5">
          <DollarSign size={12} />
          <span>{salaryText}</span>
        </div>
      )}

      {visibleSkills.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          {visibleSkills.map((s) => (
            <SkillBadge key={s.skill_id} skill={s.name} />
          ))}
          {extraSkillCount > 0 && (
            <span className="text-xs text-gray-500 ml-1">+{extraSkillCount} more</span>
          )}
        </div>
      )}

      <div className="mt-4 pt-3 border-t border-gray-100 flex flex-wrap items-center justify-between gap-2">
        <Link
          to={detailTarget}
          className="text-xs font-medium text-blue-600 hover:text-blue-700"
        >
          View job details →
        </Link>

        <div className="flex flex-wrap items-center gap-2">
          <SaveJobButton jobId={job.job_id} isSaved={isSaved} onToggle={onToggleSave} size="sm" />
          {safeApplyUrl ? (
            <a
              href={safeApplyUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-blue-600 text-white hover:bg-blue-700 transition-colors"
            >
              <span>Apply on {job.source_name}</span>
              <ExternalLink size={12} />
            </a>
          ) : (
            <span className="text-xs text-gray-400">Application link unavailable</span>
          )}
        </div>
      </div>
    </article>
  );
}
