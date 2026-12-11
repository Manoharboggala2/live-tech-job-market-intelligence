import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  Building2,
  CheckCircle2,
  ClipboardPlus,
  ExternalLink,
  MapPin,
} from 'lucide-react';
import SaveJobButton from '../components/jobs/SaveJobButton';
import { useAuth } from '../context/AuthContext';
import { isSafeExternalUrl } from '../services/jobsApi';
import { getRecommendationDetail } from '../services/recommendationsApi';
import { createApplication, listSavedJobs } from '../services/savedJobsApi';
import type { RecommendationDetailResponse } from '../types/recommendations';

export default function RecommendationDetailPage() {
  const { accessToken } = useAuth();
  const { jobId } = useParams<{ jobId: string }>();
  const numericJobId = jobId && /^\d+$/.test(jobId) ? Number(jobId) : null;

  const [detail, setDetail] = useState<RecommendationDetailResponse | null>(null);
  const [isSaved, setIsSaved] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [trackNotice, setTrackNotice] = useState<string | null>(null);

  const loadDetail = useCallback(async () => {
    if (!accessToken || !numericJobId) return;
    setLoading(true);
    setError(null);
    try {
      const [recResp, savedResp] = await Promise.all([
        getRecommendationDetail(accessToken, numericJobId),
        listSavedJobs(accessToken, { page: 1, page_size: 100 }).catch(() => ({ items: [] })),
      ]);
      setDetail(recResp);
      setIsSaved(savedResp.items.some((i) => i.job_id === numericJobId));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load recommendation details.');
    } finally {
      setLoading(false);
    }
  }, [accessToken, numericJobId]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  const handleTrackApplication = async () => {
    if (!accessToken || !numericJobId) return;
    setTrackNotice(null);
    try {
      await createApplication(accessToken, {
        job_id: numericJobId,
        application_status: 'interested',
      });
      setTrackNotice('Added to your Application Tracker.');
    } catch (err) {
      setTrackNotice(err instanceof Error ? err.message : 'Unable to track application.');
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
          <span>{error || 'Recommendation not found.'}</span>
        </div>
        <Link to="/recommendations" className="inline-block mt-3 text-xs font-medium text-blue-600">
          ← Back to Recommendations
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Link
        to="/recommendations"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-blue-600 hover:text-blue-700"
      >
        <ArrowLeft size={16} />
        Back to Recommendations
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
              onClick={() => void handleTrackApplication()}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-lg border border-gray-300 bg-white text-sm font-medium text-gray-700 hover:bg-gray-50"
            >
              <ClipboardPlus size={15} />
              Track Application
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
            {trackNotice}
          </div>
        )}

        {/* Score Breakdown */}
        <div className="rounded-xl border border-blue-200 bg-blue-50/40 p-4 space-y-2">
          <p className="text-base font-bold text-blue-900">
            Recommendation Score: {detail.recommendation_score}/100
          </p>
          <p className="text-xs text-blue-800">{detail.explanation}</p>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 pt-2 text-xs">
            <div className="bg-white rounded-lg p-2 border border-blue-100">
              <p className="text-gray-500">Skills (50)</p>
              <p className="font-semibold text-gray-900">{detail.breakdown.skill_score}</p>
            </div>
            <div className="bg-white rounded-lg p-2 border border-blue-100">
              <p className="text-gray-500">Title (20)</p>
              <p className="font-semibold text-gray-900">{detail.breakdown.title_score}</p>
            </div>
            <div className="bg-white rounded-lg p-2 border border-blue-100">
              <p className="text-gray-500">Experience (15)</p>
              <p className="font-semibold text-gray-900">{detail.breakdown.experience_score}</p>
            </div>
            <div className="bg-white rounded-lg p-2 border border-blue-100">
              <p className="text-gray-500">Location (10)</p>
              <p className="font-semibold text-gray-900">{detail.breakdown.location_score}</p>
            </div>
            <div className="bg-white rounded-lg p-2 border border-blue-100">
              <p className="text-gray-500">Activity/Fresh (5)</p>
              <p className="font-semibold text-gray-900">{detail.breakdown.activity_freshness_score}</p>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4 space-y-2">
            <h2 className="text-sm font-semibold text-emerald-800">
              Matching Skills ({detail.matching_skills.length})
            </h2>
            <div className="flex flex-wrap gap-1.5">
              {detail.matching_skills.map((s) => (
                <span
                  key={s.skill_id}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-100 text-emerald-800"
                >
                  <CheckCircle2 size={12} /> {s.name}
                </span>
              ))}
            </div>
          </div>

          <div className="rounded-xl border border-amber-200 bg-amber-50/40 p-4 space-y-2">
            <h2 className="text-sm font-semibold text-amber-900">
              Missing Required Skills ({detail.missing_required_skills.length})
            </h2>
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
          </div>
        </div>
      </div>
    </div>
  );
}
