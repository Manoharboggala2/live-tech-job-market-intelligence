import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Briefcase,
  CheckCircle2,
  Clock,
  Sparkles,
  UserCheck,
  Wrench,
  XCircle,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { getMyProfile, getMySkills } from '../services/usersApi';
import { listApplications, listSavedJobs } from '../services/savedJobsApi';
import { getRecommendationsSummary } from '../services/recommendationsApi';
import type { SkillStatus, UserProfile, UserSkillItem } from '../types/users';
import type { RecommendationItem } from '../types/recommendations';

const EXPERIENCE_LABELS: Record<string, string> = {
  fresher: 'Fresher / Entry Level',
  internship: 'Internship',
  junior: 'Junior (1–2 yrs)',
  mid: 'Mid-Level (3–5 yrs)',
  senior: 'Senior (5+ yrs)',
  not_specified: 'Not specified',
};

function statusBadge(status: SkillStatus) {
  switch (status) {
    case 'confirmed':
      return (
        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full">
          <CheckCircle2 size={11} />
          Confirmed
        </span>
      );
    case 'pending_review':
      return (
        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-700 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded-full">
          <Clock size={11} />
          Pending review
        </span>
      );
    case 'rejected':
      return (
        <span className="inline-flex items-center gap-1 text-[11px] font-medium text-gray-600 bg-gray-100 border border-gray-200 px-2 py-0.5 rounded-full">
          <XCircle size={11} />
          Rejected
        </span>
      );
  }
}

export default function DashboardPage() {
  const { user, accessToken } = useAuth();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [skills, setSkills] = useState<UserSkillItem[]>([]);
  const [savedJobsCount, setSavedJobsCount] = useState<number>(0);
  const [applicationsCount, setApplicationsCount] = useState<number>(0);
  const [topRecs, setTopRecs] = useState<RecommendationItem[]>([]);
  const [recCount, setRecCount] = useState<number>(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const [profileData, skillsData, savedData, appsData, recData] = await Promise.all([
        getMyProfile(accessToken),
        getMySkills(accessToken),
        listSavedJobs(accessToken, { page: 1, page_size: 1 }).catch(() => ({ total: 0 })),
        listApplications(accessToken, { page: 1, page_size: 1 }).catch(() => ({ total: 0 })),
        getRecommendationsSummary(accessToken).catch(() => ({
          total_recommendations: 0,
          top_recommendations: [],
        })),
      ]);
      setProfile(profileData);
      setSkills(skillsData.skills);
      setSavedJobsCount(savedData.total);
      setApplicationsCount(appsData.total);
      setRecCount(recData.total_recommendations);
      setTopRecs(recData.top_recommendations.slice(0, 3));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load dashboard.');
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-28 bg-white rounded-xl border border-gray-200 animate-pulse" />
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="h-32 bg-white rounded-xl border border-gray-200 animate-pulse" />
          <div className="h-32 bg-white rounded-xl border border-gray-200 animate-pulse" />
          <div className="h-32 bg-white rounded-xl border border-gray-200 animate-pulse" />
        </div>
      </div>
    );
  }

  if (error || !profile) {
    return (
      <div className="bg-white rounded-xl border border-red-200 p-6">
        <h2 className="text-base font-semibold text-red-700">Unable to load dashboard</h2>
        <p className="text-sm text-gray-600 mt-1">{error || 'Profile unavailable.'}</p>
        <button
          type="button"
          onClick={() => void loadDashboard()}
          className="mt-4 px-4 py-2 rounded-lg bg-blue-600 text-white text-sm font-medium hover:bg-blue-700"
        >
          Retry
        </button>
      </div>
    );
  }

  const displayName = profile.full_name || user?.full_name || profile.email;
  const isProfileIncomplete =
    profile.completion_percentage === 0 || (!profile.headline && skills.length === 0);

  return (
    <div className="space-y-6">
      {/* Welcome Banner */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Welcome back, {displayName}</h1>
          <p className="text-sm text-gray-600 mt-1">
            {profile.headline || 'Add a professional headline to personalize your career workspace.'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            to="/profile"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 text-white text-sm font-medium hover:bg-blue-700 transition-colors"
          >
            <UserCheck size={16} />
            Edit Profile
          </Link>
          <Link
            to="/profile/skills"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-gray-300 bg-white text-gray-700 text-sm font-medium hover:bg-gray-50 transition-colors"
          >
            <Wrench size={16} />
            Manage Skills
          </Link>
          <Link
            to="/profile/resume"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-gray-300 bg-white text-gray-700 text-sm font-medium hover:bg-gray-50 transition-colors"
          >
            Upload Resume
          </Link>
          <Link
            to="/skill-match"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-blue-200 bg-blue-50 text-blue-700 text-sm font-medium hover:bg-blue-100 transition-colors"
          >
            Skill Match
          </Link>
          <Link
            to="/jobs"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-gray-300 bg-white text-gray-700 text-sm font-medium hover:bg-gray-50 transition-colors"
          >
            <Briefcase size={16} />
            Job Explorer
          </Link>
        </div>
      </div>

      {/* Empty-state callout for incomplete profiles */}
      {isProfileIncomplete && (
        <div className="bg-blue-50 border border-blue-200 rounded-xl p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div className="flex items-start gap-3">
            <Sparkles className="text-blue-600 mt-0.5 flex-shrink-0" size={20} />
            <div>
              <h2 className="text-sm font-semibold text-blue-900">Complete your career profile</h2>
              <p className="text-xs text-blue-800 mt-0.5">
                Fill in your target role, experience, and skills to prepare for personalized job matching.
              </p>
            </div>
          </div>
          <Link
            to="/profile"
            className="px-4 py-2 rounded-lg bg-blue-600 text-white text-xs font-medium hover:bg-blue-700 whitespace-nowrap self-start sm:self-auto"
          >
            Complete Profile
          </Link>
        </div>
      )}

      {/* Summary Metrics */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <div className="flex items-center justify-between text-xs font-medium text-gray-500">
            <span>Profile Completion</span>
            <span className="text-gray-900 font-semibold">{profile.completion_percentage}%</span>
          </div>
          <div className="w-full h-2.5 bg-gray-100 rounded-full overflow-hidden mt-3">
            <div
              className="h-full bg-blue-600 rounded-full transition-all"
              style={{ width: `${profile.completion_percentage}%` }}
            />
          </div>
          <p className="text-xs text-gray-500 mt-2">
            {profile.completion_percentage >= 80
              ? 'Your profile is in great shape.'
              : 'Add missing details in your profile settings.'}
          </p>
        </div>

        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <p className="text-xs font-medium text-gray-500">Experience Level</p>
          <p className="text-lg font-semibold text-gray-900 mt-2">
            {EXPERIENCE_LABELS[profile.experience_level] || 'Not specified'}
          </p>
          <p className="text-xs text-gray-500 mt-1">
            {profile.years_of_experience !== null
              ? `${profile.years_of_experience} years of experience`
              : 'Experience years not set'}
          </p>
        </div>

        <div className="bg-white rounded-xl border border-gray-200 p-5">
          <p className="text-xs font-medium text-gray-500">Target Role & Location</p>
          <p className="text-lg font-semibold text-gray-900 mt-2 truncate">
            {profile.preferred_job_title || profile.current_job_title || 'Not specified'}
          </p>
          <p className="text-xs text-gray-500 mt-1 truncate">
            {[profile.location, profile.country].filter(Boolean).join(', ') || 'Location not set'}
          </p>
        </div>
      </div>

      {/* Saved Jobs & Application Tracker Summary */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-white rounded-xl border border-gray-200 p-5 flex items-center justify-between">
          <div>
            <p className="text-xs font-medium text-gray-500">Saved Jobs</p>
            <p className="text-2xl font-bold text-gray-900 mt-1">{savedJobsCount}</p>
          </div>
          <Link
            to="/saved-jobs"
            className="px-3 py-1.5 rounded-lg border border-gray-300 text-xs font-medium text-gray-700 hover:bg-gray-50"
          >
            View Saved Jobs →
          </Link>
        </div>

        <div className="bg-white rounded-xl border border-gray-200 p-5 flex items-center justify-between">
          <div>
            <p className="text-xs font-medium text-gray-500">Tracked Applications</p>
            <p className="text-2xl font-bold text-gray-900 mt-1">{applicationsCount}</p>
          </div>
          <Link
            to="/applications"
            className="px-3 py-1.5 rounded-lg border border-gray-300 text-xs font-medium text-gray-700 hover:bg-gray-50"
          >
            Open Tracker →
          </Link>
        </div>
      </div>

      {/* Recommended Jobs Summary */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-base font-semibold text-gray-900">
              Recommended Jobs ({recCount})
            </h2>
            <p className="text-xs text-gray-500 mt-0.5">
              Top personalized matches based on your profile and confirmed skills.
            </p>
          </div>
          <Link to="/recommendations" className="text-xs font-medium text-blue-600 hover:underline">
            View all recommendations →
          </Link>
        </div>

        {topRecs.length === 0 ? (
          <p className="text-sm text-gray-500">
            Complete your profile and confirm skills to see personalized job recommendations.
          </p>
        ) : (
          <div className="space-y-2.5">
            {topRecs.map((rec) => (
              <Link
                key={rec.job_id}
                to={`/recommendations/jobs/${rec.job_id}`}
                className="flex items-center justify-between p-3 rounded-lg border border-gray-200 hover:bg-gray-50"
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium text-gray-900 truncate">{rec.title}</p>
                  <p className="text-xs text-gray-500 truncate">
                    {rec.company_name} · {rec.location_label}
                  </p>
                </div>
                <span className="ml-3 px-2.5 py-1 rounded-full text-xs font-semibold bg-blue-50 text-blue-700 border border-blue-200 flex-shrink-0">
                  {rec.recommendation_score}/100
                </span>
              </Link>
            ))}
          </div>
        )}
      </div>

      {/* Selected Skills */}
      <div className="bg-white rounded-xl border border-gray-200 p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-base font-semibold text-gray-900">Your Skills ({skills.length})</h2>
            <p className="text-xs text-gray-500 mt-0.5">
              Canonical skills tracked in your profile.
            </p>
          </div>
          <Link
            to="/profile/skills"
            className="text-xs font-medium text-blue-600 hover:underline"
          >
            Edit skills →
          </Link>
        </div>

        {skills.length === 0 ? (
          <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center">
            <p className="text-sm text-gray-600">No skills selected yet.</p>
            <Link
              to="/profile/skills"
              className="inline-block mt-3 px-4 py-2 rounded-lg bg-blue-600 text-white text-xs font-medium hover:bg-blue-700"
            >
              Add Skills
            </Link>
          </div>
        ) : (
          <div className="flex flex-wrap gap-2">
            {skills.map((skill) => (
              <div
                key={skill.user_skill_id}
                className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-gray-200 bg-gray-50 text-xs"
              >
                <span className="font-medium text-gray-800">{skill.name}</span>
                {statusBadge(skill.status)}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
