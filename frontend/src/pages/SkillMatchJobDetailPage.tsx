import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  BookOpen,
  Building2,
  CheckCircle2,
  ClipboardPlus,
  ExternalLink,
  MapPin,
  Target,
} from 'lucide-react';
import SaveJobButton from '../components/jobs/SaveJobButton';
import { useAuth } from '../context/AuthContext';
import { isSafeExternalUrl } from '../services/jobsApi';
import { createApplication, listSavedJobs } from '../services/savedJobsApi';
import { getJobSkillMatchDetail } from '../services/skillMatchApi';
import type { JobSkillMatchDetailResponse } from '../types/skillMatch';

export default function SkillMatchJobDetailPage() {
  const { accessToken } = useAuth();
  const { jobId } = useParams<{ jobId: string }>();
  const numericJobId = jobId && /^\d+$/.test(jobId) ? Number(jobId) : null;

  const [detail, setDetail] = useState<JobSkillMatchDetailResponse | null>(null);
  const [isSaved, setIsSaved] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [trackNotice, setTrackNotice] = useState<string | null>(null);
  const [trackingBusy, setTrackingBusy] = useState(false);

  const loadDetail = useCallback(async () => {
    if (!accessToken || !numericJobId) return;
    setLoading(true);
    setError(null);
    try {
      const [matchResp, savedResp] = await Promise.all([
        getJobSkillMatchDetail(accessToken, numericJobId),
        listSavedJobs(accessToken, { page: 1, page_size: 100 }).catch(() => ({ items: [] })),
      ]);
      setDetail(matchResp);
      setIsSaved(savedResp.items.some((i) => i.job_id === numericJobId));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load job skill comparison.');
    } finally {
      setLoading(false);
    }
  }, [accessToken, numericJobId]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  const handleTrackApplication = async () => {
    if (!accessToken || !numericJobId) return;
    setTrackingBusy(true);
    setTrackNotice(null);
    try {
      await createApplication(accessToken, {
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

  if (loading) {
    return <div className="h-80 bg-white rounded-xl border border-gray-200 animate-pulse" />;
  }

  if (error || !detail) {
    return (
      <div className="bg-white rounded-xl border border-red-200 p-6">
        <div className="flex items-center gap-2 text-red-700 text-sm font-semibold">
          <AlertCircle size={16} />
          <span>{error || 'Job match details not found.'}</span>
        </div>
        <Link to="/skill-match" className="inline-block mt-3 text-xs font-medium text-blue-600">
          ← Back to Skill Match
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Link
        to="/skill-match"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-blue-600 hover:text-blue-700"
      >
        <ArrowLeft size={16} />
        Back to Skill Match
      </Link>

      <div className="bg-white rounded-xl border border-gray-200 p-6 space-y-5">
        <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">{detail.title}</h1>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-gray-600">
              <span className="inline-flex items-center gap-1 font-medium text-gray-800">
                <Building2 size={14} className="text-gray-400" />
                {detail.company_name}
              </span>
              <span className="inline-flex items-center gap-1">
                <MapPin size={14} className="text-gray-400" />
                {detail.location_label}
              </span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <SaveJobButton
              jobId={detail.job_id}
              isSaved={isSaved}
              onToggle={(_id, next) => setIsSaved(next)}
              size="md"
            />
            <button
              type="button"
              disabled={trackingBusy}
              onClick={() => void handleTrackApplication()}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-lg border border-gray-300 bg-white text-sm font-medium text-gray-700 hover:bg-gray-50"
            >
              <ClipboardPlus size={15} />
              <span>{trackingBusy ? 'Adding...' : 'Track Application'}</span>
            </button>
            {isSafeExternalUrl(detail.job_url) && (
              <a
                href={detail.job_url!}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-lg bg-blue-600 text-white text-sm font-medium hover:bg-blue-700"
              >
                Apply <ExternalLink size={14} />
              </a>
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

        {/* Match Score Banner */}
        <div className="rounded-xl border border-gray-200 bg-gray-50 p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-center gap-3">
            <Target className="text-blue-600" size={24} />
            <div>
              <p className="text-sm font-semibold text-gray-900">
                {detail.has_skill_requirements
                  ? `${detail.match_percentage}% Skill Match (${detail.matched_count} of ${detail.total_required_skills} required skills)`
                  : 'No extracted skill requirements for this job'}
              </p>
              <p className="text-xs text-gray-500">Formula: {detail.formula}</p>
            </div>
          </div>
          <div className="w-full sm:w-48 h-2.5 bg-gray-200 rounded-full overflow-hidden">
            <div
              className="h-full bg-blue-600 rounded-full"
              style={{ width: `${detail.match_percentage}%` }}
            />
          </div>
        </div>

        {/* Breakdown Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4 space-y-2">
            <h2 className="text-sm font-semibold text-emerald-800">
              Matching Required Skills ({detail.matching_skills.length})
            </h2>
            {detail.matching_skills.length === 0 ? (
              <p className="text-xs text-gray-500">No matching required skills.</p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {detail.matching_skills.map((s) => (
                  <span
                    key={s.skill_id}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-100 text-emerald-800"
                  >
                    <CheckCircle2 size={12} />
                    {s.name}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-xl border border-amber-200 bg-amber-50/40 p-4 space-y-2">
            <h2 className="text-sm font-semibold text-amber-900">
              Missing Required Skills ({detail.missing_required_skills.length})
            </h2>
            {detail.missing_required_skills.length === 0 ? (
              <p className="text-xs text-emerald-700">You meet all extracted requirements!</p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {detail.missing_required_skills.map((s) => (
                  <span
                    key={s.skill_id}
                    className="px-2.5 py-1 rounded-full text-xs font-medium bg-amber-100 text-amber-900"
                  >
                    {s.name}
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>

        {detail.suggested_skills_to_learn.length > 0 && (
          <div className="rounded-xl border border-blue-200 bg-blue-50/40 p-4 space-y-2">
            <h2 className="text-sm font-semibold text-blue-900 flex items-center gap-1.5">
              <BookOpen size={15} />
              Suggested Skills to Learn
            </h2>
            <p className="text-xs text-blue-800">
              Acquiring these missing skills would increase your match score for this role:
            </p>
            <div className="flex flex-wrap gap-1.5">
              {detail.suggested_skills_to_learn.map((s) => (
                <span
                  key={s.skill_id}
                  className="px-2.5 py-1 rounded-full text-xs font-medium bg-white border border-blue-200 text-blue-800"
                >
                  {s.name}
                </span>
              ))}
            </div>
          </div>
        )}

        {detail.additional_matching_skills.length > 0 && (
          <div className="pt-2 border-t border-gray-100">
            <h3 className="text-xs font-semibold text-gray-600 uppercase tracking-wide mb-2">
              Your Additional Confirmed Skills ({detail.additional_matching_skills.length})
            </h3>
            <div className="flex flex-wrap gap-1.5">
              {detail.additional_matching_skills.map((s) => (
                <span
                  key={s.skill_id}
                  className="px-2.5 py-0.5 rounded-full text-xs bg-gray-100 text-gray-700 border border-gray-200"
                >
                  {s.name}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
