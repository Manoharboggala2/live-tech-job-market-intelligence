import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  MapPin,
  Sparkles,
  Target,
  TrendingUp,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { getSkillMatchSummary, listSkillMatchedJobs } from '../services/skillMatchApi';
import type {
  JobSkillMatchCard,
  SkillMatchSort,
  SkillMatchSummaryResponse,
} from '../types/skillMatch';

function matchBadgeClass(pct: number): string {
  if (pct >= 70) return 'bg-emerald-50 text-emerald-700 border-emerald-200';
  if (pct >= 40) return 'bg-blue-50 text-blue-700 border-blue-200';
  return 'bg-amber-50 text-amber-800 border-amber-200';
}

export default function SkillMatchPage() {
  const { accessToken } = useAuth();
  const [summary, setSummary] = useState<SkillMatchSummaryResponse | null>(null);
  const [jobs, setJobs] = useState<JobSkillMatchCard[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(0);

  const [country, setCountry] = useState('');
  const [experienceLevel, setExperienceLevel] = useState('');
  const [minMatch, setMinMatch] = useState(0);
  const [sort, setSort] = useState<SkillMatchSort>('match_desc');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadMatchData = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const [summaryResp, jobsResp] = await Promise.all([
        getSkillMatchSummary(accessToken),
        listSkillMatchedJobs(accessToken, {
          country: country.trim() || undefined,
          experience_level: experienceLevel || undefined,
          min_match: minMatch,
          sort,
          page,
          page_size: 10,
        }),
      ]);
      setSummary(summaryResp);
      setJobs(jobsResp.items);
      setTotal(jobsResp.total);
      setTotalPages(jobsResp.total_pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load skill match insights.');
    } finally {
      setLoading(false);
    }
  }, [accessToken, country, experienceLevel, minMatch, sort, page]);

  useEffect(() => {
    void loadMatchData();
  }, [loadMatchData]);

  if (loading && !summary) {
    return (
      <div className="space-y-4">
        <div className="h-28 bg-white rounded-xl border border-gray-200 animate-pulse" />
        <div className="h-64 bg-white rounded-xl border border-gray-200 animate-pulse" />
      </div>
    );
  }

  if (error && !summary) {
    return (
      <div className="bg-white rounded-xl border border-red-200 p-6">
        <div className="flex items-center gap-2 text-red-700 font-semibold text-sm">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
        <button
          type="button"
          onClick={() => void loadMatchData()}
          className="mt-3 px-4 py-2 rounded-lg bg-blue-600 text-white text-xs font-medium"
        >
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Skill Match &amp; Gap Intelligence</h1>
          <p className="text-sm text-gray-600 mt-1">
            Matches your confirmed skills against active job requirements.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            to="/profile/skills"
            className="px-3 py-2 rounded-lg border border-gray-300 bg-white text-xs font-medium text-gray-700 hover:bg-gray-50"
          >
            Update Skills
          </Link>
          <Link
            to="/profile/resume"
            className="px-3 py-2 rounded-lg bg-blue-600 text-white text-xs font-medium hover:bg-blue-700"
          >
            Review Resume Skills
          </Link>
        </div>
      </div>

      {/* Empty state if user has no confirmed skills */}
      {summary && summary.confirmed_skills_count === 0 ? (
        <div className="bg-white rounded-xl border border-dashed border-gray-300 p-10 text-center space-y-3">
          <Sparkles className="mx-auto text-blue-600" size={30} />
          <h2 className="text-base font-semibold text-gray-900">
            No confirmed skills in your profile yet
          </h2>
          <p className="text-sm text-gray-600 max-w-md mx-auto">
            Only confirmed skills are used for matching. Select skills in your profile or confirm
            skills extracted from your resume.
            {summary.pending_review_skills_count > 0
              ? ` You currently have ${summary.pending_review_skills_count} skill(s) awaiting review.`
              : ''}
          </p>
          <div className="flex items-center justify-center gap-3 pt-2">
            <Link
              to="/profile/skills"
              className="px-4 py-2 rounded-lg bg-blue-600 text-white text-xs font-medium hover:bg-blue-700"
            >
              Add Confirmed Skills
            </Link>
            <Link
              to="/profile/resume"
              className="px-4 py-2 rounded-lg border border-gray-300 bg-white text-xs font-medium text-gray-700 hover:bg-gray-50"
            >
              Review Resume Skills
            </Link>
          </div>
        </div>
      ) : (
        summary && (
          <>
            {/* Summary Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="bg-white rounded-xl border border-gray-200 p-4">
                <p className="text-xs font-medium text-gray-500">Confirmed Skills</p>
                <p className="text-2xl font-bold text-gray-900 mt-1">
                  {summary.confirmed_skills_count}
                </p>
                {summary.pending_review_skills_count > 0 && (
                  <Link
                    to="/profile/resume"
                    className="text-[11px] text-amber-700 hover:underline mt-1 inline-block"
                  >
                    {summary.pending_review_skills_count} pending review →
                  </Link>
                )}
              </div>

              <div className="bg-white rounded-xl border border-gray-200 p-4">
                <p className="text-xs font-medium text-gray-500">Matching Jobs</p>
                <p className="text-2xl font-bold text-gray-900 mt-1">
                  {summary.matching_jobs_count}
                </p>
                <p className="text-[11px] text-gray-500 mt-1">
                  of {summary.jobs_with_skills_count} jobs with skill data
                </p>
              </div>

              <div className="bg-white rounded-xl border border-gray-200 p-4">
                <p className="text-xs font-medium text-gray-500">Strong Matches (≥70%)</p>
                <p className="text-2xl font-bold text-emerald-700 mt-1">
                  {summary.strong_matches_count}
                </p>
              </div>

              <div className="bg-white rounded-xl border border-gray-200 p-4">
                <p className="text-xs font-medium text-gray-500">Average Match</p>
                <p className="text-2xl font-bold text-blue-700 mt-1">
                  {summary.average_match_percentage}%
                </p>
              </div>
            </div>

            {/* Top Missing Skills Gap */}
            {summary.top_missing_skills.length > 0 && (
              <div className="bg-white rounded-xl border border-gray-200 p-5">
                <div className="flex items-center gap-2 mb-3">
                  <TrendingUp size={16} className="text-blue-600" />
                  <h2 className="text-sm font-semibold text-gray-900">
                    Highest-Impact Skills to Learn
                  </h2>
                </div>
                <div className="flex flex-wrap gap-2">
                  {summary.top_missing_skills.map((gap) => (
                    <span
                      key={gap.skill_id}
                      className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs border border-amber-200 bg-amber-50 text-amber-800"
                    >
                      <span className="font-medium">{gap.name}</span>
                      <span className="text-[11px] text-amber-700">
                        ({gap.missing_in_jobs_count} jobs)
                      </span>
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Filters */}
            <div className="bg-white rounded-xl border border-gray-200 p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <div>
                <label htmlFor="match-country" className="block text-xs font-medium text-gray-700 mb-1">
                  Country Code (2-letter)
                </label>
                <input
                  id="match-country"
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
                <label htmlFor="match-exp" className="block text-xs font-medium text-gray-700 mb-1">
                  Experience Level
                </label>
                <select
                  id="match-exp"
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
                <label htmlFor="match-min" className="block text-xs font-medium text-gray-700 mb-1">
                  Minimum Match %
                </label>
                <select
                  id="match-min"
                  value={minMatch}
                  onChange={(e) => {
                    setPage(1);
                    setMinMatch(Number(e.target.value));
                  }}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
                >
                  <option value={0}>Any match (0%+)</option>
                  <option value={25}>25%+</option>
                  <option value={50}>50%+</option>
                  <option value={70}>70%+</option>
                </select>
              </div>

              <div>
                <label htmlFor="match-sort" className="block text-xs font-medium text-gray-700 mb-1">
                  Sort By
                </label>
                <select
                  id="match-sort"
                  value={sort}
                  onChange={(e) => {
                    setPage(1);
                    setSort(e.target.value as SkillMatchSort);
                  }}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
                >
                  <option value="match_desc">Highest Match %</option>
                  <option value="newest">Newest Jobs</option>
                </select>
              </div>
            </div>

            {/* Ranked Jobs */}
            <div className="space-y-3">
              <div className="text-xs font-medium text-gray-500">
                Showing {jobs.length} of {total} matched jobs
              </div>
              {jobs.length === 0 ? (
                <div className="bg-white rounded-xl border border-dashed border-gray-300 p-8 text-center text-sm text-gray-600">
                  No jobs match your current filters. Try lowering the minimum match percentage.
                </div>
              ) : (
                jobs.map((job) => (
                  <div
                    key={job.job_id}
                    className="bg-white rounded-xl border border-gray-200 p-5 space-y-3"
                  >
                    <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                      <div>
                        <Link
                          to={`/skill-match/jobs/${job.job_id}`}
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

                      <div className="flex items-center gap-2 flex-shrink-0">
                        <span
                          className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border ${matchBadgeClass(
                            job.match_percentage
                          )}`}
                        >
                          <Target size={13} />
                          {job.has_skill_requirements
                            ? `${job.match_percentage}% Match (${job.matched_count}/${job.total_required_skills})`
                            : 'No skill requirements'}
                        </span>
                      </div>
                    </div>

                    {job.has_skill_requirements && (
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                        <div>
                          <p className="font-medium text-emerald-700 mb-1">
                            Matching ({job.matching_skills.length})
                          </p>
                          <div className="flex flex-wrap gap-1.5">
                            {job.matching_skills.length === 0 ? (
                              <span className="text-gray-400">None</span>
                            ) : (
                              job.matching_skills.map((s) => (
                                <span
                                  key={s.skill_id}
                                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200"
                                >
                                  <CheckCircle2 size={11} />
                                  {s.name}
                                </span>
                              ))
                            )}
                          </div>
                        </div>

                        <div>
                          <p className="font-medium text-amber-800 mb-1">
                            Missing ({job.missing_required_skills.length})
                          </p>
                          <div className="flex flex-wrap gap-1.5">
                            {job.missing_required_skills.length === 0 ? (
                              <span className="text-emerald-700">All required skills met!</span>
                            ) : (
                              job.missing_required_skills.map((s) => (
                                <span
                                  key={s.skill_id}
                                  className="px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200"
                                >
                                  {s.name}
                                </span>
                              ))
                            )}
                          </div>
                        </div>
                      </div>
                    )}

                    <div className="pt-2 border-t border-gray-100 flex justify-end">
                      <Link
                        to={`/skill-match/jobs/${job.job_id}`}
                        className="text-xs font-medium text-blue-600 hover:underline"
                      >
                        View Skill-Gap Breakdown →
                      </Link>
                    </div>
                  </div>
                ))
              )}
            </div>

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
          </>
        )
      )}
    </div>
  );
}
