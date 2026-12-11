import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  ClipboardList,
  Plus,
  Search,
  Trash2,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import {
  createApplication,
  deleteApplication,
  listApplications,
  updateApplication,
} from '../services/savedJobsApi';
import type {
  ApplicationSort,
  ApplicationStatus,
  JobApplicationItem,
} from '../types/savedJobs';

const STATUS_OPTIONS: { value: ApplicationStatus; label: string; badgeClass: string }[] = [
  { value: 'interested', label: 'Interested', badgeClass: 'bg-slate-100 text-slate-700 border-slate-200' },
  { value: 'applied', label: 'Applied', badgeClass: 'bg-blue-50 text-blue-700 border-blue-200' },
  { value: 'assessment', label: 'Assessment', badgeClass: 'bg-purple-50 text-purple-700 border-purple-200' },
  { value: 'interview', label: 'Interview', badgeClass: 'bg-amber-50 text-amber-800 border-amber-200' },
  { value: 'offer', label: 'Offer', badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  { value: 'rejected', label: 'Rejected', badgeClass: 'bg-red-50 text-red-700 border-red-200' },
  { value: 'withdrawn', label: 'Withdrawn', badgeClass: 'bg-gray-100 text-gray-600 border-gray-200' },
];

const BADGE_MAP = Object.fromEntries(STATUS_OPTIONS.map((o) => [o.value, o]));

export default function ApplicationsPage() {
  const { accessToken } = useAuth();
  const [items, setItems] = useState<JobApplicationItem[]>([]);
  const [total, setTotal] = useState(0);
  const [statusCounts, setStatusCounts] = useState<Record<string, number>>({});
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(0);

  const [statusFilter, setStatusFilter] = useState<ApplicationStatus | ''>('');
  const [sort, setSort] = useState<ApplicationSort>('updated_desc');
  const [queryInput, setQueryInput] = useState('');
  const [appliedQuery, setAppliedQuery] = useState('');

  const [newJobId, setNewJobId] = useState('');
  const [newStatus, setNewStatus] = useState<ApplicationStatus>('applied');
  const [newNotes, setNewNotes] = useState('');
  const [adding, setAdding] = useState(false);

  const [notesDraft, setNotesDraft] = useState<Record<string, string>>({});
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadApplications = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await listApplications(accessToken, {
        status: statusFilter,
        q: appliedQuery || undefined,
        sort,
        page,
        page_size: 10,
      });
      setItems(resp.items);
      setTotal(resp.total);
      setTotalPages(resp.total_pages);
      setStatusCounts(resp.status_counts);
      const drafts: Record<string, string> = {};
      for (const app of resp.items) {
        drafts[app.application_id] = app.notes || '';
      }
      setNotesDraft(drafts);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load applications.');
    } finally {
      setLoading(false);
    }
  }, [accessToken, statusFilter, appliedQuery, sort, page]);

  useEffect(() => {
    void loadApplications();
  }, [loadApplications]);

  const handleAddManual = async (e: FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    setError(null);
    setNotice(null);
    const parsedId = Number(newJobId);
    if (!Number.isInteger(parsedId) || parsedId < 1) {
      setError('Please enter a valid numeric Job ID.');
      return;
    }
    setAdding(true);
    try {
      await createApplication(accessToken, {
        job_id: parsedId,
        application_status: newStatus,
        notes: newNotes.trim() || null,
      });
      setNewJobId('');
      setNewNotes('');
      setNotice('Application added.');
      await loadApplications();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to add application.');
    } finally {
      setAdding(false);
    }
  };

  const handleStatusChange = async (appId: string, nextStatus: ApplicationStatus) => {
    if (!accessToken) return;
    setBusyId(appId);
    setError(null);
    setNotice(null);
    try {
      await updateApplication(accessToken, appId, { application_status: nextStatus });
      setNotice('Application status updated.');
      await loadApplications();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update status.');
    } finally {
      setBusyId(null);
    }
  };

  const handleSaveNotes = async (appId: string) => {
    if (!accessToken) return;
    setBusyId(appId);
    setError(null);
    setNotice(null);
    try {
      await updateApplication(accessToken, appId, {
        notes: (notesDraft[appId] || '').trim() || null,
      });
      setNotice('Application notes saved.');
      await loadApplications();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save notes.');
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (appId: string) => {
    if (!accessToken) return;
    setBusyId(appId);
    setError(null);
    setNotice(null);
    try {
      await deleteApplication(accessToken, appId);
      setConfirmDeleteId(null);
      setNotice('Application deleted.');
      await loadApplications();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete application.');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Application Tracker ({total})</h1>
          <p className="text-sm text-gray-600 mt-1">
            Track application stages, interview notes, and outcomes.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            to="/saved-jobs"
            className="px-4 py-2 rounded-lg border border-gray-300 bg-white text-sm font-medium text-gray-700 hover:bg-gray-50"
          >
            Saved Jobs
          </Link>
          <Link
            to="/jobs"
            className="px-4 py-2 rounded-lg bg-blue-600 text-white text-sm font-medium hover:bg-blue-700"
          >
            Browse Jobs
          </Link>
        </div>
      </div>

      {/* Status Summary Pills */}
      <div className="flex flex-wrap gap-2">
        {STATUS_OPTIONS.map((opt) => (
          <button
            key={opt.value}
            type="button"
            onClick={() => {
              setPage(1);
              setStatusFilter((prev) => (prev === opt.value ? '' : opt.value));
            }}
            className={`px-3 py-1 rounded-full text-xs font-medium border transition-colors ${
              statusFilter === opt.value
                ? 'ring-2 ring-blue-500 ' + opt.badgeClass
                : opt.badgeClass
            }`}
          >
            {opt.label}: {statusCounts[opt.value] || 0}
          </button>
        ))}
      </div>

      {/* Manual Add Application Form */}
      <form
        onSubmit={handleAddManual}
        className="bg-white rounded-xl border border-gray-200 p-4 grid grid-cols-1 md:grid-cols-4 gap-3 items-end"
      >
        <div>
          <label htmlFor="manual-job-id" className="block text-xs font-medium text-gray-700 mb-1">
            Job ID
          </label>
          <input
            id="manual-job-id"
            type="number"
            min="1"
            value={newJobId}
            onChange={(e) => setNewJobId(e.target.value)}
            placeholder="e.g. 101"
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
          />
        </div>
        <div>
          <label htmlFor="manual-status" className="block text-xs font-medium text-gray-700 mb-1">
            Status
          </label>
          <select
            id="manual-status"
            value={newStatus}
            onChange={(e) => setNewStatus(e.target.value as ApplicationStatus)}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
          >
            {STATUS_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="manual-notes" className="block text-xs font-medium text-gray-700 mb-1">
            Notes (optional)
          </label>
          <input
            id="manual-notes"
            type="text"
            value={newNotes}
            onChange={(e) => setNewNotes(e.target.value)}
            placeholder="Referral, recruiter contact, etc."
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
          />
        </div>
        <button
          type="submit"
          disabled={adding}
          className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 text-white text-sm font-medium hover:bg-blue-700 disabled:opacity-60"
        >
          <Plus size={16} />
          {adding ? 'Adding...' : 'Add Application'}
        </button>
      </form>

      {/* Filter & Sort Controls */}
      <div className="flex flex-col sm:flex-row gap-3">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setPage(1);
            setAppliedQuery(queryInput.trim());
          }}
          className="flex-1 flex gap-2"
        >
          <div className="relative flex-1">
            <Search size={16} className="absolute left-3 top-2.5 text-gray-400" />
            <input
              type="search"
              aria-label="Search applications"
              value={queryInput}
              onChange={(e) => setQueryInput(e.target.value)}
              placeholder="Filter by job title or company..."
              className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
            />
          </div>
          <button
            type="submit"
            className="px-4 py-2 rounded-lg bg-slate-800 text-white text-sm font-medium"
          >
            Search
          </button>
        </form>

        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => {
            setPage(1);
            setStatusFilter(e.target.value as ApplicationStatus | '');
          }}
          className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
        >
          <option value="">All statuses</option>
          {STATUS_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>

        <select
          aria-label="Sort applications"
          value={sort}
          onChange={(e) => {
            setPage(1);
            setSort(e.target.value as ApplicationSort);
          }}
          className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
        >
          <option value="updated_desc">Recently updated</option>
          <option value="applied_desc">Recently applied</option>
          <option value="company_asc">Company (A–Z)</option>
          <option value="status_asc">Status</option>
        </select>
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

      {loading ? (
        <div className="h-48 bg-white rounded-xl border border-gray-200 animate-pulse" />
      ) : items.length === 0 ? (
        <div className="bg-white rounded-xl border border-dashed border-gray-300 p-10 text-center">
          <ClipboardList className="mx-auto text-gray-400 mb-3" size={28} />
          <p className="text-sm font-medium text-gray-800">No applications tracked yet.</p>
          <p className="text-xs text-gray-500 mt-1">
            Add an application manually above or track roles from your Saved Jobs.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((app) => {
            const badge = BADGE_MAP[app.application_status] || STATUS_OPTIONS[0];
            return (
              <div
                key={app.application_id}
                className="bg-white rounded-xl border border-gray-200 p-5 space-y-3"
              >
                <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        to={`/jobs/${app.job_id}`}
                        className="text-base font-semibold text-gray-900 hover:text-blue-600"
                      >
                        {app.title}
                      </Link>
                      <span
                        className={`px-2.5 py-0.5 rounded-full text-xs font-medium border ${badge.badgeClass}`}
                      >
                        {badge.label}
                      </span>
                    </div>
                    <p className="text-xs text-gray-600 mt-1 flex items-center gap-2">
                      <Building2 size={13} className="text-gray-400" />
                      <span>{app.company_name}</span>
                      <span>· {app.location_label}</span>
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      aria-label={`Status for ${app.title}`}
                      disabled={busyId === app.application_id}
                      value={app.application_status}
                      onChange={(e) =>
                        void handleStatusChange(
                          app.application_id,
                          e.target.value as ApplicationStatus
                        )
                      }
                      className="px-3 py-1.5 border border-gray-300 rounded-lg text-xs bg-white"
                    >
                      {STATUS_OPTIONS.map((o) => (
                        <option key={o.value} value={o.value}>
                          {o.label}
                        </option>
                      ))}
                    </select>

                    {confirmDeleteId === app.application_id ? (
                      <>
                        <button
                          type="button"
                          disabled={busyId === app.application_id}
                          onClick={() => void handleDelete(app.application_id)}
                          className="px-3 py-1.5 rounded-lg bg-red-600 text-white text-xs font-medium"
                        >
                          Confirm Delete
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(null)}
                          className="px-3 py-1.5 rounded-lg border border-gray-300 text-xs font-medium"
                        >
                          Cancel
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(app.application_id)}
                        aria-label={`Delete application ${app.title}`}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-300 text-xs font-medium text-red-600 hover:bg-red-50"
                      >
                        <Trash2 size={13} />
                        Delete
                      </button>
                    )}
                  </div>
                </div>

                <div className="flex flex-col sm:flex-row gap-2">
                  <input
                    type="text"
                    aria-label={`Notes for ${app.title}`}
                    value={notesDraft[app.application_id] ?? ''}
                    onChange={(e) =>
                      setNotesDraft((prev) => ({
                        ...prev,
                        [app.application_id]: e.target.value,
                      }))
                    }
                    placeholder="Add interview or follow-up notes..."
                    className="flex-1 px-3 py-1.5 border border-gray-200 rounded-lg text-xs"
                  />
                  <button
                    type="button"
                    disabled={busyId === app.application_id}
                    onClick={() => void handleSaveNotes(app.application_id)}
                    className="px-3 py-1.5 rounded-lg border border-gray-300 bg-gray-50 text-xs font-medium text-gray-700 hover:bg-gray-100"
                  >
                    Save Notes
                  </button>
                </div>
              </div>
            );
          })}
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
