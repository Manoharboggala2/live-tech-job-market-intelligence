import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  Building2,
  ClipboardPlus,
  MapPin,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
} from 'lucide-react';
import SaveJobButton from '../components/jobs/SaveJobButton';
import { useAuth } from '../context/AuthContext';
import {
  listRecommendations,
  submitRecommendationFeedback,
} from '../services/recommendationsApi';
import { createApplication, listSavedJobs } from '../services/savedJobsApi';
import type {
  FeedbackValue,
  RecommendationItem,
  RecommendationSort,
} from '../types/recommendations';

export default function RecommendationsPage() {
  const { accessToken } = useAuth();
  const [items, setItems] = useState<RecommendationItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(0);
  const [hasSufficientProfile, setHasSufficientProfile] = useState(true);
  const [savedIds, setSavedIds] = useState<Set<number>>(new Set());

  const [country, setCountry] = useState('');
  const [experienceLevel, setExperienceLevel] = useState('');
  const [minScore, setMinScore] = useState(0);
  const [sort, setSort] = useState<RecommendationSort>('score_desc');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const [recResp, savedResp] = await Promise.all([
        listRecommendations(accessToken, {
          country: country.trim() || undefined,
          experience_level: experienceLevel || undefined,
          min_score: minScore,
          sort,
          page,
          page_size: 10,
        }),
        listSavedJobs(accessToken, { page: 1, page_size: 100 }).catch(() => ({ items: [] })),
      ]);
      setItems(recResp.items);
      setTotal(recResp.total);
      setTotalPages(recResp.total_pages);
      setHasSufficientProfile(recResp.has_sufficient_profile);
      setSavedIds(new Set(savedResp.items.map((i) => i.job_id)));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load recommendations.');
    } finally {
      setLoading(false);
    }
  }, [accessToken, country, experienceLevel, minScore, sort, page]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleFeedback = async (jobId: number, feedback: FeedbackValue) => {
    if (!accessToken) return;
    setNotice(null);
    setError(null);
    try {
      await submitRecommendationFeedback(accessToken, jobId, feedback);
      if (feedback === 'not_relevant' || feedback === 'already_applied') {
        setItems((prev) => prev.filter((item) => item.job_id !== jobId));
        setNotice('Feedback recorded. Recommendation list updated.');
      } else {
        setItems((prev) =>
          prev.map((item) =>
            item.job_id === jobId ? { ...item, user_feedback: feedback } : item
          )
        );
        setNotice('Marked as relevant.');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to submit feedback.');
    }
  };

  const handleTrackApplication = async (jobId: number) => {
    if (!accessToken) return;
    setNotice(null);
    try {
      await createApplication(accessToken, {
        job_id: jobId,
        application_status: 'interested',
      });
      setItems((prev) => prev.filter((item) => item.job_id !== jobId));
      setNotice('Added to your Application Tracker.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to track application.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Recommended Jobs ({total})</h1>
          <p className="text-sm text-gray-600 mt-1">
            Personalized ranking based on your confirmed skills, experience, role preferences, and activity.
          </p>
        </div>
        <Link
          to="/skill-match"
          className="px-4 py-2 rounded-lg border border-gray-300 bg-white text-xs font-medium text-gray-700 hover:bg-gray-50 self-start sm:self-auto"
        >
          View Skill-Gap Analysis →
        </Link>
      </div>

      {!hasSufficientProfile && !loading && (
        <div className="bg-blue-50 border border-blue-200 rounded-xl p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div className="flex items-start gap-3">
            <Sparkles className="text-blue-600 mt-0.5 flex-shrink-0" size={20} />
            <div>
              <h2 className="text-sm font-semibold text-blue-900">
                Add profile details and confirmed skills for better recommendations
              </h2>
              <p className="text-xs text-blue-800 mt-0.5">
                Your profile has limited preference signals. Complete your target role, location, and
                confirmed skills to unlock higher-accuracy recommendations.
              </p>
            </div>
          </div>
          <div className="flex gap-2">
            <Link
              to="/profile"
              className="px-3 py-1.5 rounded-lg bg-blue-600 text-white text-xs font-medium"
            >
              Complete Profile
            </Link>
            <Link
              to="/profile/skills"
              className="px-3 py-1.5 rounded-lg border border-blue-300 bg-white text-blue-700 text-xs font-medium"
            >
              Add Skills
            </Link>
          </div>
        </div>
      )}

      {/* Filters */}
      <div className="bg-white rounded-xl border border-gray-200 p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div>
          <label htmlFor="rec-country" className="block text-xs font-medium text-gray-700 mb-1">
            Country Code
          </label>
          <input
            id="rec-country"
            type="text"
            maxLength={2}
            value={country}
            onChange={(e) => {
              setPage(1);
              setCountry(e.target.value.toUpperCase());
            }}
            placeholder="e.g. IN, US"
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
          />
        </div>
        <div>
          <label htmlFor="rec-exp" className="block text-xs font-medium text-gray-700 mb-1">
            Experience Level
          </label>
          <select
            id="rec-exp"
            value={experienceLevel}
            onChange={(e) => {
              setPage(1);
              setExperienceLevel(e.target.value);
            }}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
          >
            <option value="">All levels</option>
            <option value="fresher">Fresher</option>
            <option value="internship">Internship</option>
            <option value="junior">Junior</option>
            <option value="mid">Mid-Level</option>
            <option value="senior">Senior</option>
          </select>
        </div>
        <div>
          <label htmlFor="rec-min" className="block text-xs font-medium text-gray-700 mb-1">
            Minimum Score
          </label>
          <select
            id="rec-min"
            value={minScore}
            onChange={(e) => {
              setPage(1);
              setMinScore(Number(e.target.value));
            }}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
          >
            <option value={0}>Any score (0+)</option>
            <option value={30}>30+</option>
            <option value={50}>50+</option>
            <option value={70}>70+</option>
          </select>
        </div>
        <div>
          <label htmlFor="rec-sort" className="block text-xs font-medium text-gray-700 mb-1">
            Sort By
          </label>
          <select
            id="rec-sort"
            value={sort}
            onChange={(e) => {
              setPage(1);
              setSort(e.target.value as RecommendationSort);
            }}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
          >
            <option value="score_desc">Best Recommendation Score</option>
            <option value="newest">Newest Jobs</option>
          </select>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700"
        >
          {notice}
        </div>
      )}

      {loading ? (
        <div className="h-48 bg-white rounded-xl border border-gray-200 animate-pulse" />
      ) : items.length === 0 ? (
        <div className="bg-white rounded-xl border border-dashed border-gray-300 p-10 text-center">
          <p className="text-sm font-medium text-gray-800">No recommendations match your current filters.</p>
          <p className="text-xs text-gray-500 mt-1">
            Try lowering the minimum score or clearing filters.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((job) => (
            <div
              key={job.job_id}
              className="bg-white rounded-xl border border-gray-200 p-5 space-y-3"
            >
              <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                <div>
                  <Link
                    to={`/recommendations/jobs/${job.job_id}`}
                    className="text-base font-semibold text-gray-900 hover:text-blue-600"
                  >
                    {job.title}
                  </Link>
                  <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-gray-600">
                    <span className="inline-flex items-center gap-1 font-medium text-gray-800">
                      <Building2 size={13} className="text-gray-400" />
                      {job.company_name}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <MapPin size={13} className="text-gray-400" />
                      {job.location_label}
                    </span>
                  </div>
                </div>

                <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-semibold bg-blue-50 text-blue-700 border border-blue-200 self-start">
                  Score: {job.recommendation_score}/100
                </span>
              </div>

              <p className="text-xs text-gray-700 bg-gray-50 border border-gray-200 rounded-lg px-3 py-2">
                <span className="font-semibold">Why this matches:</span> {job.explanation}
              </p>

              <div className="flex flex-wrap gap-2 text-[11px]">
                <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                  Experience: {job.experience_compatibility}
                </span>
                <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                  Title: {job.title_relevance}
                </span>
                <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                  Location: {job.location_compatibility}
                </span>
              </div>

              <div className="pt-2 border-t border-gray-100 flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleFeedback(job.job_id, 'relevant')}
                    aria-label={`Mark relevant ${job.title}`}
                    className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border text-xs ${
                      job.user_feedback === 'relevant'
                        ? 'bg-emerald-50 border-emerald-300 text-emerald-700'
                        : 'bg-white border-gray-300 text-gray-700'
                    }`}
                  >
                    <ThumbsUp size={12} /> Relevant
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleFeedback(job.job_id, 'not_relevant')}
                    aria-label={`Mark not relevant ${job.title}`}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-gray-300 bg-white text-xs text-gray-700 hover:bg-gray-50"
                  >
                    <ThumbsDown size={12} /> Not Relevant
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleFeedback(job.job_id, 'already_applied')}
                    className="px-2.5 py-1 rounded-lg border border-gray-300 bg-white text-xs text-gray-700 hover:bg-gray-50"
                  >
                    Already Applied
                  </button>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <SaveJobButton
                    jobId={job.job_id}
                    isSaved={savedIds.has(job.job_id)}
                    onToggle={(jid, next) =>
                      setSavedIds((prev) => {
                        const s = new Set(prev);
                        if (next) s.add(jid);
                        else s.delete(jid);
                        return s;
                      })
                    }
                    size="sm"
                  />
                  <button
                    type="button"
                    onClick={() => void handleTrackApplication(job.job_id)}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-xs font-medium text-gray-700 hover:bg-gray-50"
                  >
                    <ClipboardPlus size={13} /> Track Application
                  </button>
                  <Link
                    to={`/recommendations/jobs/${job.job_id}`}
                    className="text-xs font-medium text-blue-600 hover:underline ml-1"
                  >
                    Details →
                  </Link>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-between pt-2">
          <span className="text-xs text-gray-600">
            Page {page} of {totalPages}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-xs font-medium disabled:opacity-50"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
              className="px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-xs font-medium disabled:opacity-50"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
