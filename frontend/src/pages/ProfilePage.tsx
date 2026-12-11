import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertCircle, CheckCircle2, Trash2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { deleteMyAccount, getMyProfile, updateMyProfile } from '../services/usersApi';
import type { ExperienceLevel, UserProfile, UserProfileUpdatePayload, WorkMode } from '../types/users';

interface FormState {
  full_name: string;
  phone_number: string;
  location: string;
  country: string;
  headline: string;
  years_of_experience: string;
  experience_level: ExperienceLevel;
  current_job_title: string;
  preferred_job_title: string;
  preferred_work_mode: WorkMode;
  linkedin_url: string;
  github_url: string;
  portfolio_url: string;
  summary: string;
}

function toFormState(profile: UserProfile): FormState {
  return {
    full_name: profile.full_name || '',
    phone_number: profile.phone_number || '',
    location: profile.location || '',
    country: profile.country || '',
    headline: profile.headline || '',
    years_of_experience:
      profile.years_of_experience !== null && profile.years_of_experience !== undefined
        ? String(profile.years_of_experience)
        : '',
    experience_level: profile.experience_level || 'not_specified',
    current_job_title: profile.current_job_title || '',
    preferred_job_title: profile.preferred_job_title || '',
    preferred_work_mode: profile.preferred_work_mode || 'unknown',
    linkedin_url: profile.linkedin_url || '',
    github_url: profile.github_url || '',
    portfolio_url: profile.portfolio_url || '',
    summary: profile.summary || '',
  };
}

function isValidOptionalUrl(value: string): boolean {
  const trimmed = value.trim();
  if (!trimmed) return true;
  try {
    const u = new URL(trimmed);
    return u.protocol === 'http:' || u.protocol === 'https:';
  } catch {
    return false;
  }
}

export default function ProfilePage() {
  const { accessToken, logout } = useAuth();
  const navigate = useNavigate();
  const [loadedProfile, setLoadedProfile] = useState<UserProfile | null>(null);
  const [form, setForm] = useState<FormState | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [confirmEmail, setConfirmEmail] = useState('');
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const loadProfile = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const data = await getMyProfile(accessToken);
      setLoadedProfile(data);
      setForm(toFormState(data));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load profile.');
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    void loadProfile();
  }, [loadProfile]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!accessToken || !form) return;
    setError(null);
    setSuccessMsg(null);

    if (form.years_of_experience.trim()) {
      const yrs = Number(form.years_of_experience);
      if (Number.isNaN(yrs) || yrs < 0 || yrs > 60) {
        setError('Years of experience must be between 0 and 60.');
        return;
      }
    }

    if (
      !isValidOptionalUrl(form.linkedin_url) ||
      !isValidOptionalUrl(form.github_url) ||
      !isValidOptionalUrl(form.portfolio_url)
    ) {
      setError('Profile links must be valid http:// or https:// URLs.');
      return;
    }

    const payload: UserProfileUpdatePayload = {
      full_name: form.full_name.trim() || null,
      phone_number: form.phone_number.trim() || null,
      location: form.location.trim() || null,
      country: form.country.trim() || null,
      headline: form.headline.trim() || null,
      years_of_experience: form.years_of_experience.trim()
        ? Number(form.years_of_experience)
        : null,
      experience_level: form.experience_level,
      current_job_title: form.current_job_title.trim() || null,
      preferred_job_title: form.preferred_job_title.trim() || null,
      preferred_work_mode: form.preferred_work_mode,
      linkedin_url: form.linkedin_url.trim() || null,
      github_url: form.github_url.trim() || null,
      portfolio_url: form.portfolio_url.trim() || null,
      summary: form.summary.trim() || null,
    };

    setSaving(true);
    try {
      const updated = await updateMyProfile(accessToken, payload);
      setLoadedProfile(updated);
      setForm(toFormState(updated));
      setSuccessMsg('Profile saved successfully.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save profile.');
    } finally {
      setSaving(false);
    }
  };

  const handleCancel = () => {
    if (loadedProfile) {
      setForm(toFormState(loadedProfile));
      setError(null);
      setSuccessMsg(null);
    }
  };

  const handleDeleteAccount = async () => {
    if (!accessToken || !loadedProfile) return;
    setDeleteError(null);
    if (confirmEmail.trim().toLowerCase() !== loadedProfile.email.toLowerCase()) {
      setDeleteError('Please type your exact account email to confirm deletion.');
      return;
    }
    setDeleting(true);
    try {
      await deleteMyAccount(accessToken, confirmEmail.trim());
      await logout();
      navigate('/jobs', { replace: true });
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : 'Unable to delete account.');
    } finally {
      setDeleting(false);
    }
  };

  if (loading || !form) {
    return <div className="h-96 bg-white rounded-xl border border-gray-200 animate-pulse" />;
  }

  return (
    <div className="max-w-3xl space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Your Profile</h1>
          <p className="text-sm text-gray-600 mt-1">
            Keep your career details current ({loadedProfile?.completion_percentage ?? 0}% complete).
          </p>
        </div>
        <Link to="/dashboard" className="text-sm font-medium text-blue-600 hover:underline">
          ← Back to Dashboard
        </Link>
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

      {successMsg && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700"
        >
          <CheckCircle2 size={16} />
          <span>{successMsg}</span>
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        className="bg-white rounded-xl border border-gray-200 p-6 space-y-5"
      >
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label htmlFor="profile-full-name" className="block text-sm font-medium text-gray-700 mb-1">
              Full name
            </label>
            <input
              id="profile-full-name"
              type="text"
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>

          <div>
            <label htmlFor="profile-phone" className="block text-sm font-medium text-gray-700 mb-1">
              Phone number
            </label>
            <input
              id="profile-phone"
              type="tel"
              value={form.phone_number}
              onChange={(e) => setForm({ ...form, phone_number: e.target.value })}
              placeholder="+1 555 010 9999"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>

          <div>
            <label htmlFor="profile-location" className="block text-sm font-medium text-gray-700 mb-1">
              Location (City / State)
            </label>
            <input
              id="profile-location"
              type="text"
              value={form.location}
              onChange={(e) => setForm({ ...form, location: e.target.value })}
              placeholder="Bengaluru, KA"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>

          <div>
            <label htmlFor="profile-country" className="block text-sm font-medium text-gray-700 mb-1">
              Country
            </label>
            <input
              id="profile-country"
              type="text"
              value={form.country}
              onChange={(e) => setForm({ ...form, country: e.target.value })}
              placeholder="India"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>
        </div>

        <div>
          <label htmlFor="profile-headline" className="block text-sm font-medium text-gray-700 mb-1">
            Professional headline
          </label>
          <input
            id="profile-headline"
            type="text"
            value={form.headline}
            onChange={(e) => setForm({ ...form, headline: e.target.value })}
            placeholder="Backend Engineer · Python, FastAPI & PostgreSQL"
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
          />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label htmlFor="profile-years" className="block text-sm font-medium text-gray-700 mb-1">
              Years of experience
            </label>
            <input
              id="profile-years"
              type="number"
              min="0"
              max="60"
              step="0.5"
              value={form.years_of_experience}
              onChange={(e) => setForm({ ...form, years_of_experience: e.target.value })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>

          <div>
            <label htmlFor="profile-exp-level" className="block text-sm font-medium text-gray-700 mb-1">
              Experience level
            </label>
            <select
              id="profile-exp-level"
              value={form.experience_level}
              onChange={(e) =>
                setForm({ ...form, experience_level: e.target.value as ExperienceLevel })
              }
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
            >
              <option value="not_specified">Not specified</option>
              <option value="fresher">Fresher / Entry Level</option>
              <option value="internship">Internship</option>
              <option value="junior">Junior (1–2 yrs)</option>
              <option value="mid">Mid-Level (3–5 yrs)</option>
              <option value="senior">Senior (5+ yrs)</option>
            </select>
          </div>

          <div>
            <label htmlFor="profile-current-title" className="block text-sm font-medium text-gray-700 mb-1">
              Current job title
            </label>
            <input
              id="profile-current-title"
              type="text"
              value={form.current_job_title}
              onChange={(e) => setForm({ ...form, current_job_title: e.target.value })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>

          <div>
            <label htmlFor="profile-preferred-title" className="block text-sm font-medium text-gray-700 mb-1">
              Preferred job title
            </label>
            <input
              id="profile-preferred-title"
              type="text"
              value={form.preferred_job_title}
              onChange={(e) => setForm({ ...form, preferred_job_title: e.target.value })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label htmlFor="profile-linkedin" className="block text-sm font-medium text-gray-700 mb-1">
              LinkedIn URL
            </label>
            <input
              id="profile-linkedin"
              type="url"
              value={form.linkedin_url}
              onChange={(e) => setForm({ ...form, linkedin_url: e.target.value })}
              placeholder="https://linkedin.com/in/..."
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>

          <div>
            <label htmlFor="profile-github" className="block text-sm font-medium text-gray-700 mb-1">
              GitHub URL
            </label>
            <input
              id="profile-github"
              type="url"
              value={form.github_url}
              onChange={(e) => setForm({ ...form, github_url: e.target.value })}
              placeholder="https://github.com/..."
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>

          <div>
            <label htmlFor="profile-portfolio" className="block text-sm font-medium text-gray-700 mb-1">
              Portfolio URL
            </label>
            <input
              id="profile-portfolio"
              type="url"
              value={form.portfolio_url}
              onChange={(e) => setForm({ ...form, portfolio_url: e.target.value })}
              placeholder="https://..."
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>
        </div>

        <div>
          <label htmlFor="profile-summary" className="block text-sm font-medium text-gray-700 mb-1">
            Short professional summary
          </label>
          <textarea
            id="profile-summary"
            rows={4}
            maxLength={2000}
            value={form.summary}
            onChange={(e) => setForm({ ...form, summary: e.target.value })}
            placeholder="Summarize your core engineering strengths and target roles."
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
          />
        </div>

        <div className="flex items-center gap-3 pt-2">
          <button
            type="submit"
            disabled={saving}
            className="px-5 py-2 rounded-lg bg-blue-600 text-white text-sm font-medium hover:bg-blue-700 disabled:opacity-60"
          >
            {saving ? 'Saving...' : 'Save profile'}
          </button>
          <button
            type="button"
            onClick={handleCancel}
            disabled={saving}
            className="px-4 py-2 rounded-lg border border-gray-300 text-gray-700 text-sm font-medium hover:bg-gray-50"
          >
            Cancel
          </button>
        </div>
      </form>

      {/* Account Deletion Safeguard */}
      <div className="bg-white rounded-xl border border-red-200 p-6 space-y-3">
        <h2 className="text-base font-semibold text-red-700">Delete Account</h2>
        <p className="text-xs text-gray-600">
          Permanently delete your account, profile, sessions, and saved skills. Type{' '}
          <span className="font-mono font-medium text-gray-900">{loadedProfile?.email}</span> to
          confirm.
        </p>
        {deleteError && (
          <p className="text-xs text-red-700" role="alert">
            {deleteError}
          </p>
        )}
        <div className="flex flex-col sm:flex-row gap-2">
          <input
            type="email"
            aria-label="Confirm account email for deletion"
            value={confirmEmail}
            onChange={(e) => setConfirmEmail(e.target.value)}
            placeholder={loadedProfile?.email || 'Confirm your email'}
            className="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm"
          />
          <button
            type="button"
            onClick={() => void handleDeleteAccount()}
            disabled={deleting}
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-red-600 text-white text-sm font-medium hover:bg-red-700 disabled:opacity-60"
          >
            <Trash2 size={15} />
            {deleting ? 'Deleting...' : 'Delete Account'}
          </button>
        </div>
      </div>
    </div>
  );
}
