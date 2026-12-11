import { useCallback, useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  Briefcase,
  Building2,
  Calendar,
  ClipboardPlus,
  DollarSign,
  ExternalLink,
  Globe,
  MapPin,
} from 'lucide-react';
import LoadingState from '../components/common/LoadingState';
import ErrorState from '../components/common/ErrorState';
import SkillBadge from '../components/common/SkillBadge';
import SaveJobButton from '../components/jobs/SaveJobButton';
import { useOptionalAuth } from '../context/AuthContext';
import { ApiError, isAbortError } from '../services/analyticsApi';
import {
  formatExperienceLevelLabel,
  formatJobDescription,
  formatRequiredYears,
  formatSalaryRange,
  isSafeExternalUrl,
  jobsApi,
} from '../services/jobsApi';
import { createApplication, listSavedJobs } from '../services/savedJobsApi';
import type { JobDetailResponse } from '../types/jobs';

const WORK_MODE_LABELS: Record<string, string> = {
  remote: 'Remote',
  hybrid: 'Hybrid',
  on_site: 'On-site',
  unknown: 'Unspecified',
};

const STATUS_LABELS: Record<string, { label: string; className: string }> = {
  confirmed: { label: 'Confirmed', className: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  ambiguous: { label: 'Ambiguous', className: 'bg-amber-50 text-amber-800 border-amber-200' },
  not_specified: { label: 'Not specified', className: 'bg-gray-100 text-gray-700 border-gray-200' },
};

export default function JobDetails() {
  const location = useLocation();
  const navigate = useNavigate();
  const { jobId } = useParams<{ jobId: string }>();
  const numericJobId = jobId && /^\d+$/.test(jobId) ? Number(jobId) : null;
  const auth = useOptionalAuth();

  const [job, setJob] = useState<JobDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState(0);
  const [isSaved, setIsSaved] = useState(false);
  const [trackNotice, setTrackNotice] = useState<string | null>(null);
  const [trackingBusy, setTrackingBusy] = useState(false);

  useEffect(() => {
    const token = auth?.accessToken;
    if (!auth?.isAuthenticated || !token || !numericJobId) {
      setIsSaved(false);
      return;
    }
    let active = true;
    listSavedJobs(token, { page: 1, page_size: 100 })
      .then((resp) => {
        if (active) {
          setIsSaved(resp.items.some((item) => item.job_id === numericJobId));
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [auth?.isAuthenticated, auth?.accessToken, numericJobId]);

  const handleTrackApplication = async () => {
    if (!numericJobId) return;
    const token = auth?.accessToken;
    if (!auth?.isAuthenticated || !token) {
      navigate('/login', { state: { from: location } });
      return;
    }
    setTrackingBusy(true);
    setTrackNotice(null);
    try {
      await createApplication(token, {
        job_id: numericJobId,
        application_status: 'interested',
      });
      setTrackNotice('Added to your Application Tracker.');
    } catch (err) {
      setTrackNotice(err instanceof Error ? err.message : 'Unable to track application.');
    } finally {
      setTrackingBusy(false);
    }
  };

  const retry = useCallback(() => {
    setRetryTick((t) => t + 1);
  }, []);

  useEffect(() => {
    if (!numericJobId || numericJobId < 1) {
      setLoading(false);
      setError('Invalid job identifier.');
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    setError(null);

    jobsApi
      .getJobDetail(numericJobId, controller.signal)
      .then((detail) => {
        if (!controller.signal.aborted) {
          setJob(detail);
        }
      })
      .catch((err: unknown) => {
        if (isAbortError(err) || controller.signal.aborted) return;
        setError(
          err instanceof ApiError
            ? err.userMessage
            : "We're temporarily unable to load this job posting."
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => controller.abort();
  }, [numericJobId, retryTick]);

  return (
    <div>
      <div className="mb-4">
        <Link
          to={`/jobs${location.search}`}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-blue-600 hover:text-blue-700"
        >
          <ArrowLeft size={16} />
          Back to Job Explorer
        </Link>
      </div>

      {loading ? (
        <LoadingState message="Loading job details..." />
      ) : error ? (
        <ErrorState message={error} onRetry={numericJobId ? retry : undefined} />
      ) : !job ? (
        <ErrorState message="Job posting not found." />
      ) : (
        <div className="bg-white border border-gray-200 rounded-lg p-6 space-y-6">
          <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4 pb-5 border-b border-gray-100">
            <div>
              <h1 className="text-2xl font-bold text-gray-900">{job.title}</h1>
              <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-gray-600">
                <span className="inline-flex items-center gap-1.5 font-medium text-gray-800">
                  <Building2 size={15} className="text-gray-400" />
                  {job.company_name}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <MapPin size={15} className="text-gray-400" />
                  {job.location_label}
                  {job.country_code !== 'XX' ? ` (${job.country_code})` : ''}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Briefcase size={15} className="text-gray-400" />
                  {job.technology_role} · {job.employment_type} ·{' '}
                  {WORK_MODE_LABELS[job.work_mode] ?? job.work_mode}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Calendar size={15} className="text-gray-400" />
                  Posted: {job.posted_date || 'Date unspecified'}
                </span>
                <span className="inline-flex items-center gap-1.5 capitalize">
                  <Globe size={15} className="text-gray-400" />
                  Source: {job.source_name}
                </span>
              </div>

              {(() => {
                const salary = formatSalaryRange(
                  job.salary_min,
                  job.salary_max,
                  job.salary_currency,
                  job.salary_period
                );
                if (!salary) return null;
                return (
                  <div className="mt-3 inline-flex items-center gap-1.5 px-3 py-1 rounded-md text-sm font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
                    <DollarSign size={14} />
                    <span>{salary}</span>
                  </div>
                );
              })()}
            </div>

            <div className="flex flex-col sm:flex-row gap-2 md:flex-shrink-0">
              <SaveJobButton
                jobId={job.job_id}
                isSaved={isSaved}
                onToggle={(_id, next) => setIsSaved(next)}
                size="md"
              />
              <button
                type="button"
                disabled={trackingBusy}
                onClick={() => void handleTrackApplication()}
                className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg text-sm font-medium border border-gray-300 bg-white text-gray-700 hover:bg-gray-50 transition-colors"
              >
                <ClipboardPlus size={15} />
                <span>{trackingBusy ? 'Adding...' : 'Track Application'}</span>
              </button>
              {isSafeExternalUrl(job.job_url) ? (
                <a
                  href={job.job_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg text-sm font-medium bg-blue-600 text-white hover:bg-blue-700 transition-colors"
                >
                  <span>Apply on {job.source_name}</span>
                  <ExternalLink size={15} />
                </a>
              ) : (
                <span className="inline-flex items-center px-3 py-2 rounded-lg text-xs font-medium bg-gray-100 text-gray-500">
                  Original application link unavailable
                </span>
              )}
            </div>
          </div>
          {trackNotice && (
            <div className="text-xs font-medium text-blue-700 bg-blue-50 border border-blue-200 rounded-lg px-3 py-2">
              {trackNotice}{' '}
              <Link to="/applications" className="underline">
                View Application Tracker →
              </Link>
            </div>
          )}

          {job.skills.length > 0 && (
            <div>
              <h2 className="text-sm font-semibold text-gray-900 mb-2">Extracted Technical Skills</h2>
              <div className="flex flex-wrap gap-2">
                {job.skills.map((skill) => (
                  <SkillBadge key={skill.skill_id} skill={skill.name} />
                ))}
              </div>
            </div>
          )}

          <div>
            <h2 className="text-sm font-semibold text-gray-900 mb-2">Experience Requirements</h2>
            <div className="bg-slate-50 border border-slate-200 rounded-lg p-4 space-y-2 text-sm">
              {(() => {
                const expLevel = job.experience_level ?? 'not_specified';
                const expStatus = job.experience_classification_status ?? 'not_specified';
                const statusMeta = STATUS_LABELS[expStatus] ?? STATUS_LABELS.not_specified;
                const yearsText =
                  expStatus === 'confirmed'
                    ? formatRequiredYears(
                        job.experience_required_years_min,
                        job.experience_required_years_max
                      )
                    : null;
                const isConfirmedFresher = expLevel === 'fresher' && expStatus === 'confirmed';

                return (
                  <>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-gray-900">
                        {formatExperienceLevelLabel(expLevel)}
                      </span>
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${statusMeta.className}`}
                      >
                        {statusMeta.label}
                      </span>
                      {isConfirmedFresher && (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold border bg-teal-50 text-teal-800 border-teal-200">
                          Fresher Friendly
                        </span>
                      )}
                    </div>
                    {yearsText && (
                      <p className="text-xs text-gray-700">
                        <span className="font-medium">Required experience:</span> {yearsText}
                      </p>
                    )}
                    <p className="text-xs text-gray-600">
                      {job.experience_classification_reason ||
                        'No explicit years of experience were identified in the job description.'}
                    </p>
                  </>
                );
              })()}
            </div>
          </div>

          <div>
            <h2 className="text-sm font-semibold text-gray-900 mb-2">Role Description</h2>
            <div className="text-sm text-gray-700 leading-relaxed whitespace-pre-wrap">
              {formatJobDescription(job.description)}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
