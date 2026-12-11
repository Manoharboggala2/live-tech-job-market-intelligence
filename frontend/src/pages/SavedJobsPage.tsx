import { FormEvent, useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  BookmarkCheck,
  Briefcase,
  Building2,
  CheckCircle2,
  ExternalLink,
  MapPin,
  Search,
  Trash2,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { isSafeExternalUrl } from '../services/jobsApi';
import { createApplication, listSavedJobs, unsaveJob } from '../services/savedJobsApi';
import type { SavedJobItem } from '../types/savedJobs';

export default function SavedJobsPage() {
  const { accessToken } = useAuth();
  const [items, setItems] = useState<SavedJobItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(0);
  const [queryInput, setQueryInput] = useState('');
  const [appliedQuery, setAppliedQuery] = useState('');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [removingId, setRemovingId] = useState<number | null>(null);
  const [trackingId, setTrackingId] = useState<number | null>(null);

  const loadSaved = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await listSavedJobs(accessToken, {
        q: appliedQuery || undefined,
        page,
        page_size: 10,
      });
      setItems(resp.items);
      setTotal(resp.total);
      setTotalPages(resp.total_pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load saved jobs.');
    } finally {
      setLoading(false);
    }
  }, [accessToken, appliedQuery, page]);

  useEffect(() => {
    void loadSaved();
  }, [loadSaved]);

  const handleSearch = (e: FormEvent) => {
    e.preventDefault();
    setPage(1);
    setAppliedQuery(queryInput.trim());
  };

  const handleRemove = async (jobId: number) => {
    if (!accessToken) return;
    setRemovingId(jobId);
    setError(null);
    setNotice(null);
    try {
      await unsaveJob(accessToken, jobId);
      setNotice('Job removed from Saved Jobs.');
      await loadSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to remove saved job.');
    } finally {
      setRemovingId(null);
    }
  };

  const handleTrackApplication = async (jobId: number) => {
    if (!accessToken) return;
    setTrackingId(jobId);
    setError(null);
    setNotice(null);
    try {
      await createApplication(accessToken, {
        job_id: jobId,
        application_status: 'interested',
      });
      setNotice('Added job to your Application Tracker.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to track application.');
    } finally {
      setTrackingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Saved Jobs ({total})</h1>
          <p className="text-sm text-gray-600 mt-1">
            Review bookmarked roles and move them into your Application Tracker.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            to="/applications"
            className="px-4 py-2 rounded-lg border border-gray-300 bg-white text-sm font-medium text-gray-700 hover:bg-gray-50"
          >
            Application Tracker
          </Link>
          <Link
            to="/jobs"
            className="px-4 py-2 rounded-lg bg-blue-600 text-white text-sm font-medium hover:bg-blue-700"
          >
            Browse Jobs
          </Link>
        </div>
      </div>

      <form onSubmit={handleSearch} className="flex gap-2">
        <div className="relative flex-1">
          <Search size={16} className="absolute left-3 top-2.5 text-gray-400" />
          <input
            type="search"
            aria-label="Search saved jobs"
            value={queryInput}
            onChange={(e) => setQueryInput(e.target.value)}
            placeholder="Search saved jobs by title or company..."
            className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
          />
        </div>
        <button
          type="submit"
          className="px-4 py-2 rounded-lg bg-slate-800 text-white text-sm font-medium hover:bg-slate-900"
        >
          Search
        </button>
      </form>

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
        <div className="space-y-3">
          <div className="h-24 bg-white rounded-xl border border-gray-200 animate-pulse" />
          <div className="h-24 bg-white rounded-xl border border-gray-200 animate-pulse" />
        </div>
      ) : items.length === 0 ? (
        <div className="bg-white rounded-xl border border-dashed border-gray-300 p-10 text-center">
          <BookmarkCheck className="mx-auto text-gray-400 mb-3" size={28} />
          <p className="text-sm font-medium text-gray-800">
            {appliedQuery ? 'No saved jobs match your search.' : 'No saved jobs yet.'}
          </p>
          <p className="text-xs text-gray-500 mt-1">
            Save roles from Job Explorer to keep track of opportunities.
          </p>
          <Link
            to="/jobs"
            className="inline-block mt-4 px-4 py-2 rounded-lg bg-blue-600 text-white text-xs font-medium hover:bg-blue-700"
          >
            Explore Jobs
          </Link>
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((job) => (
            <div
              key={job.saved_job_id}
              className="bg-white rounded-xl border border-gray-200 p-5 flex flex-col md:flex-row md:items-center md:justify-between gap-4"
            >
              <div className="min-w-0">
                <Link
                  to={`/jobs/${job.job_id}`}
                  className="text-base font-semibold text-gray-900 hover:text-blue-600"
                >
                  {job.title}
                </Link>
                <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-gray-600">
                  <span className="inline-flex items-center gap-1 font-medium text-gray-800">
                    <Building2 size={13} className="text-gray-400" />
                    {job.company_name}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <MapPin size={13} className="text-gray-400" />
                    {job.location_label}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <Briefcase size={13} className="text-gray-400" />
                    {job.work_mode} · {job.employment_type}
                  </span>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2 flex-shrink-0">
                <button
                  type="button"
                  disabled={trackingId === job.job_id}
                  onClick={() => void handleTrackApplication(job.job_id)}
                  className="px-3 py-1.5 rounded-lg border border-blue-200 bg-blue-50 text-blue-700 text-xs font-medium hover:bg-blue-100"
                >
                  {trackingId === job.job_id ? 'Adding...' : 'Track Application'}
                </button>
                {isSafeExternalUrl(job.job_url) && (
                  <a
                    href={job.job_url!}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-xs font-medium text-gray-700 hover:bg-gray-50"
                  >
                    Apply <ExternalLink size={12} />
                  </a>
                )}
                <button
                  type="button"
                  disabled={removingId === job.job_id}
                  onClick={() => void handleRemove(job.job_id)}
                  aria-label={`Remove saved job ${job.title}`}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-300 bg-white text-xs font-medium text-red-600 hover:bg-red-50"
                >
                  <Trash2 size={13} />
                  Remove
                </button>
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
