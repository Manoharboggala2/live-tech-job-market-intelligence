import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertCircle, BellRing, CheckCircle2, Edit3, Plus, Trash2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import {
  createJobAlert,
  deleteJobAlert,
  listJobAlerts,
  updateJobAlert,
} from '../services/jobAlertsApi';
import { getMySkills } from '../services/usersApi';
import type { JobAlertItem, JobAlertPayload } from '../types/jobAlerts';
import type { CanonicalSkillItem } from '../types/users';

const EXP_LEVELS = ['fresher', 'internship', 'junior', 'mid', 'senior'];

function splitCsv(raw: string): string[] {
  return raw
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
}

export default function JobAlertsPage() {
  const { accessToken } = useAuth();
  const [alerts, setAlerts] = useState<JobAlertItem[]>([]);
  const [canonicalSkills, setCanonicalSkills] = useState<CanonicalSkillItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [alertName, setAlertName] = useState('');
  const [keywordsText, setKeywordsText] = useState('');
  const [countriesText, setCountriesText] = useState('');
  const [locationsText, setLocationsText] = useState('');
  const [selectedExp, setSelectedExp] = useState<string[]>([]);
  const [selectedSkillIds, setSelectedSkillIds] = useState<number[]>([]);
  const [minMatch, setMinMatch] = useState('');
  const [notifyInApp, setNotifyInApp] = useState(true);
  const [notifyEmail, setNotifyEmail] = useState(false);
  const [isActive, setIsActive] = useState(true);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const resetForm = () => {
    setEditingId(null);
    setAlertName('');
    setKeywordsText('');
    setCountriesText('');
    setLocationsText('');
    setSelectedExp([]);
    setSelectedSkillIds([]);
    setMinMatch('');
    setNotifyInApp(true);
    setNotifyEmail(false);
    setIsActive(true);
  };

  const loadData = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const [alertsResp, skillsResp] = await Promise.all([
        listJobAlerts(accessToken, { page: 1, page_size: 50 }),
        getMySkills(accessToken).catch(() => ({ skills: [], canonical_skills: [] })),
      ]);
      setAlerts(alertsResp.items);
      setCanonicalSkills(skillsResp.canonical_skills);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load job alerts.');
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleEdit = (alert: JobAlertItem) => {
    setEditingId(alert.alert_id);
    setAlertName(alert.alert_name);
    setKeywordsText(alert.keywords.join(', '));
    setCountriesText(alert.countries.join(', '));
    setLocationsText(alert.locations.join(', '));
    setSelectedExp(alert.experience_levels);
    setSelectedSkillIds(alert.required_skill_ids);
    setMinMatch(
      alert.min_match_percentage !== null && alert.min_match_percentage !== undefined
        ? String(alert.min_match_percentage)
        : ''
    );
    setNotifyInApp(alert.notify_in_app);
    setNotifyEmail(alert.notify_email);
    setIsActive(alert.is_active);
    setNotice(null);
    setError(null);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    setError(null);
    setNotice(null);

    if (!alertName.trim()) {
      setError('Alert name is required.');
      return;
    }

    const payload: JobAlertPayload = {
      alert_name: alertName.trim(),
      is_active: isActive,
      keywords: splitCsv(keywordsText),
      countries: splitCsv(countriesText).map((c) => c.toUpperCase()),
      locations: splitCsv(locationsText),
      experience_levels: selectedExp,
      required_skill_ids: selectedSkillIds,
      min_match_percentage: minMatch.trim() ? Number(minMatch) : null,
      notify_in_app: notifyInApp,
      notify_email: notifyEmail,
    };

    setSaving(true);
    try {
      if (editingId) {
        await updateJobAlert(accessToken, editingId, payload);
        setNotice('Job alert updated.');
      } else {
        await createJobAlert(accessToken, payload);
        setNotice('Job alert created.');
      }
      resetForm();
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save job alert.');
    } finally {
      setSaving(false);
    }
  };

  const handleToggleActive = async (alert: JobAlertItem) => {
    if (!accessToken) return;
    setError(null);
    try {
      await updateJobAlert(accessToken, alert.alert_id, {
        alert_name: alert.alert_name,
        is_active: !alert.is_active,
        keywords: alert.keywords,
        countries: alert.countries,
        locations: alert.locations,
        experience_levels: alert.experience_levels,
        required_skill_ids: alert.required_skill_ids,
        min_match_percentage: alert.min_match_percentage,
        notify_in_app: alert.notify_in_app,
        notify_email: alert.notify_email,
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to toggle alert status.');
    }
  };

  const handleDelete = async (alertId: string) => {
    if (!accessToken) return;
    setError(null);
    try {
      await deleteJobAlert(accessToken, alertId);
      setConfirmDeleteId(null);
      setNotice('Job alert deleted.');
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to delete alert.');
    }
  };

  const toggleExp = (lvl: string) => {
    setSelectedExp((prev) =>
      prev.includes(lvl) ? prev.filter((x) => x !== lvl) : [...prev, lvl]
    );
  };

  const toggleSkill = (sid: number) => {
    setSelectedSkillIds((prev) =>
      prev.includes(sid) ? prev.filter((x) => x !== sid) : [...prev, sid]
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Job Alerts</h1>
          <p className="text-sm text-gray-600 mt-1">
            Automatically receive notifications when newly collected jobs match your criteria.
          </p>
        </div>
        <Link
          to="/notifications"
          className="px-4 py-2 rounded-lg border border-gray-300 bg-white text-sm font-medium text-gray-700 hover:bg-gray-50 self-start sm:self-auto"
        >
          View Notifications →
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

      {notice && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700"
        >
          <CheckCircle2 size={16} />
          <span>{notice}</span>
        </div>
      )}

      {/* Create / Edit Alert Form */}
      <form
        onSubmit={handleSubmit}
        className="bg-white rounded-xl border border-gray-200 p-6 space-y-4"
      >
        <h2 className="text-base font-semibold text-gray-900">
          {editingId ? 'Edit Job Alert' : 'Create Job Alert'}
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label htmlFor="alert-name" className="block text-xs font-medium text-gray-700 mb-1">
              Alert name
            </label>
            <input
              id="alert-name"
              type="text"
              value={alertName}
              onChange={(e) => setAlertName(e.target.value)}
              placeholder="e.g. Remote Python Backend Roles"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>

          <div>
            <label htmlFor="alert-keywords" className="block text-xs font-medium text-gray-700 mb-1">
              Keywords (comma-separated)
            </label>
            <input
              id="alert-keywords"
              type="text"
              value={keywordsText}
              onChange={(e) => setKeywordsText(e.target.value)}
              placeholder="e.g. Python, FastAPI, Backend"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>

          <div>
            <label htmlFor="alert-countries" className="block text-xs font-medium text-gray-700 mb-1">
              Countries (2-letter ISO, comma-separated)
            </label>
            <input
              id="alert-countries"
              type="text"
              value={countriesText}
              onChange={(e) => setCountriesText(e.target.value)}
              placeholder="e.g. IN, US, GB"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>

          <div>
            <label htmlFor="alert-locations" className="block text-xs font-medium text-gray-700 mb-1">
              Locations (comma-separated)
            </label>
            <input
              id="alert-locations"
              type="text"
              value={locationsText}
              onChange={(e) => setLocationsText(e.target.value)}
              placeholder="e.g. Bengaluru, Remote"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <p className="text-xs font-medium text-gray-700 mb-1.5">Experience levels</p>
            <div className="flex flex-wrap gap-2">
              {EXP_LEVELS.map((lvl) => (
                <button
                  key={lvl}
                  type="button"
                  onClick={() => toggleExp(lvl)}
                  className={`px-2.5 py-1 rounded-full text-xs border capitalize ${
                    selectedExp.includes(lvl)
                      ? 'bg-blue-600 text-white border-blue-600'
                      : 'bg-white text-gray-700 border-gray-300'
                  }`}
                >
                  {lvl}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label htmlFor="alert-min-match" className="block text-xs font-medium text-gray-700 mb-1">
              Minimum skill match % (optional)
            </label>
            <input
              id="alert-min-match"
              type="number"
              min="0"
              max="100"
              step="5"
              value={minMatch}
              onChange={(e) => setMinMatch(e.target.value)}
              placeholder="e.g. 50"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>
        </div>

        {canonicalSkills.length > 0 && (
          <div>
            <p className="text-xs font-medium text-gray-700 mb-1.5">Required canonical skills</p>
            <div className="flex flex-wrap gap-1.5 max-h-28 overflow-y-auto p-2 border border-gray-200 rounded-lg">
              {canonicalSkills.map((sk) => {
                const active = selectedSkillIds.includes(sk.skill_id);
                return (
                  <button
                    key={sk.skill_id}
                    type="button"
                    onClick={() => toggleSkill(sk.skill_id)}
                    className={`px-2.5 py-1 rounded text-xs border ${
                      active
                        ? 'bg-emerald-600 text-white border-emerald-600'
                        : 'bg-gray-50 text-gray-700 border-gray-200'
                    }`}
                  >
                    {sk.name}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-6 text-xs text-gray-700 pt-1">
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={notifyInApp}
              onChange={(e) => setNotifyInApp(e.target.checked)}
            />
            <span>In-app notifications</span>
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={notifyEmail}
              onChange={(e) => setNotifyEmail(e.target.checked)}
            />
            <span>Email notifications</span>
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={isActive}
              onChange={(e) => setIsActive(e.target.checked)}
            />
            <span>Alert active</span>
          </label>
        </div>

        <div className="flex items-center gap-2 pt-2">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 text-white text-sm font-medium hover:bg-blue-700 disabled:opacity-60"
          >
            <Plus size={15} />
            {saving ? 'Saving...' : editingId ? 'Update Alert' : 'Create Alert'}
          </button>
          {editingId && (
            <button
              type="button"
              onClick={resetForm}
              className="px-4 py-2 rounded-lg border border-gray-300 text-sm font-medium text-gray-700"
            >
              Cancel Edit
            </button>
          )}
        </div>
      </form>

      {/* Alerts List */}
      <div className="bg-white rounded-xl border border-gray-200 p-6 space-y-4">
        <h2 className="text-base font-semibold text-gray-900">
          Configured Alerts ({alerts.length})
        </h2>

        {loading ? (
          <div className="h-24 bg-gray-100 rounded-lg animate-pulse" />
        ) : alerts.length === 0 ? (
          <div className="rounded-lg border border-dashed border-gray-300 p-8 text-center">
            <BellRing className="mx-auto text-gray-400 mb-2" size={26} />
            <p className="text-sm text-gray-600">No job alerts configured yet.</p>
          </div>
        ) : (
          <div className="space-y-3">
            {alerts.map((alert) => (
              <div
                key={alert.alert_id}
                className="p-4 rounded-lg border border-gray-200 bg-gray-50 flex flex-col md:flex-row md:items-center md:justify-between gap-3"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-gray-900">
                      {alert.alert_name}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
                        alert.is_active
                          ? 'bg-emerald-100 text-emerald-800'
                          : 'bg-gray-200 text-gray-700'
                      }`}
                    >
                      {alert.is_active ? 'Active' : 'Paused'}
                    </span>
                  </div>
                  <p className="text-xs text-gray-600 mt-1">
                    {alert.keywords.length > 0 && `Keywords: ${alert.keywords.join(', ')} · `}
                    {alert.countries.length > 0 && `Countries: ${alert.countries.join(', ')} · `}
                    {alert.min_match_percentage !== null &&
                      `Min match: ${alert.min_match_percentage}% · `}
                    Last evaluated:{' '}
                    {alert.last_evaluated_at
                      ? new Date(alert.last_evaluated_at).toLocaleString()
                      : 'Pending next ETL run'}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleToggleActive(alert)}
                    className="px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-xs font-medium text-gray-700"
                  >
                    {alert.is_active ? 'Pause' : 'Activate'}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleEdit(alert)}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-xs font-medium text-gray-700"
                  >
                    <Edit3 size={12} /> Edit
                  </button>
                  {confirmDeleteId === alert.alert_id ? (
                    <>
                      <button
                        type="button"
                        onClick={() => void handleDelete(alert.alert_id)}
                        className="px-3 py-1.5 rounded-lg bg-red-600 text-white text-xs font-medium"
                      >
                        Confirm Delete
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(null)}
                        className="px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-xs font-medium"
                      >
                        Cancel
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteId(alert.alert_id)}
                      aria-label={`Delete alert ${alert.alert_name}`}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-xs font-medium text-red-600"
                    >
                      <Trash2 size={12} /> Delete
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
