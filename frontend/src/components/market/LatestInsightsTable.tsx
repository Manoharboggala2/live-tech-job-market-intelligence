import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import type { MarketJobRecord, WorkMode } from '../../types';
import DataTable from '../common/DataTable';
import EmptyState from '../common/EmptyState';
import SkillBadge from '../common/SkillBadge';

interface LatestInsightsTableProps {
  postings: MarketJobRecord[];
  pageSize?: number;
}

const REMOTE_BADGE_STYLES: Record<WorkMode, string> = {
  Remote: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  Hybrid: 'bg-blue-50 text-blue-700 border-blue-200',
  'On-site': 'bg-gray-100 text-gray-700 border-gray-200',
};

export default function LatestInsightsTable({
  postings,
  pageSize = 8,
}: LatestInsightsTableProps) {
  const [page, setPage] = useState(1);

  const totalPages = Math.max(1, Math.ceil(postings.length / pageSize));

  useEffect(() => {
    setPage(1);
  }, [postings]);

  if (postings.length === 0) {
    return (
      <EmptyState
        title="No matching job postings"
        message="Try clearing or adjusting one or more dashboard filters."
      />
    );
  }

  const startIndex = (page - 1) * pageSize;
  const visibleRows = postings.slice(startIndex, startIndex + pageSize);

  const rows = visibleRows.map((job) => [
    <div key={`${job.job_id}-title`}>
      <p className="font-medium text-gray-900">{job.job_title}</p>
      <p className="text-xs text-gray-400 mt-0.5">
        {job.experience_level} • {job.posted_date}
      </p>
    </div>,
    <span key={`${job.job_id}-company`} className="font-medium text-gray-800">
      {job.company_name}
    </span>,
    <span key={`${job.job_id}-country`} className="text-gray-700">
      {job.country}
    </span>,
    <span
      key={`${job.job_id}-remote`}
      className={`inline-flex items-center px-2 py-0.5 text-xs font-medium border rounded ${REMOTE_BADGE_STYLES[job.work_mode]}`}
    >
      {job.work_mode}
    </span>,
    <span key={`${job.job_id}-emp`} className="text-gray-700 whitespace-nowrap">
      {job.employment_type}
    </span>,
    <div key={`${job.job_id}-skills`} className="flex flex-wrap gap-1 max-w-xs">
      {job.required_skills.slice(0, 4).map((skill) => (
        <SkillBadge key={skill} skill={skill} size="sm" />
      ))}
      {job.required_skills.length > 4 && (
        <span className="inline-flex items-center px-1.5 py-0.5 text-xs text-gray-500 bg-gray-50 border border-gray-200 rounded">
          +{job.required_skills.length - 4}
        </span>
      )}
    </div>,
  ]);

  return (
    <div>
      <DataTable
        headers={[
          'Job Title',
          'Company',
          'Country',
          'Remote Status',
          'Employment Type',
          'Required Skills',
        ]}
        rows={rows}
      />

      <div className="flex flex-wrap items-center justify-between gap-3 pt-4 mt-2 border-t border-gray-100 text-xs text-gray-500">
        <span>
          Showing {startIndex + 1}–{Math.min(startIndex + pageSize, postings.length)} of{' '}
          {postings.length.toLocaleString()} postings
        </span>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page === 1}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 border border-gray-200 rounded bg-white text-gray-700 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed"
          >
            <ChevronLeft size={14} />
            Prev
          </button>
          <span className="tabular-nums text-gray-600 font-medium">
            Page {page} of {totalPages}
          </span>
          <button
            type="button"
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            disabled={page === totalPages}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 border border-gray-200 rounded bg-white text-gray-700 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed"
          >
            Next
            <ChevronRight size={14} />
          </button>
        </div>
      </div>
    </div>
  );
}
