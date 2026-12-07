import { RotateCcw, SlidersHorizontal } from 'lucide-react';
import { useGlobalFilters } from '../../context/FiltersContext';
import type { WorkModeFilter } from '../../types/analytics';

interface GlobalFilterBarProps {
  /** Whether to show skill-level dimension filters (country, work_mode, source, employment_type). */
  showDimensionFilters?: boolean;
  /** Optional helper note explaining which filters apply to the current view. */
  scopeNote?: string;
}

const WORK_MODE_LABELS: Record<string, string> = {
  remote: 'Remote',
  hybrid: 'Hybrid',
  on_site: 'On-site',
  unknown: 'Unknown',
};

export default function GlobalFilterBar({
  showDimensionFilters = true,
  scopeNote,
}: GlobalFilterBarProps) {
  const { filters, metadata, loadingMetadata, metadataError, setFilter, resetFilters, reloadMetadata } =
    useGlobalFilters();

  const hasActiveDimensionFilter = Boolean(
    filters.country || filters.work_mode || filters.source || filters.employment_type
  );

  return (
    <div className="bg-white border border-gray-200 rounded-lg p-4 mb-6">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-gray-700 uppercase tracking-wider">
          <SlidersHorizontal size={14} className="text-blue-600" />
          <span>Global Filters</span>
          {loadingMetadata && (
            <span className="text-[11px] font-normal normal-case text-gray-400">
              Syncing options...
            </span>
          )}
        </div>
        <div className="flex items-center gap-3">
          {metadataError && (
            <button
              type="button"
              onClick={reloadMetadata}
              className="text-xs font-medium text-red-600 hover:text-red-700"
            >
              Filter options unavailable · Retry
            </button>
          )}
          {scopeNote && <span className="text-xs text-gray-500">{scopeNote}</span>}
          {hasActiveDimensionFilter && (
            <button
              type="button"
              onClick={resetFilters}
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-700"
            >
              <RotateCcw size={12} />
              Reset
            </button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        <div>
          <label className="block text-[11px] font-medium text-gray-500 mb-1">
            Snapshot Date
          </label>
          <select
            value={filters.snapshot_date || ''}
            onChange={(e) => setFilter('snapshot_date', e.target.value)}
            className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
          >
            {!metadata?.snapshot_dates.length && <option value="">Latest snapshot</option>}
            {metadata?.snapshot_dates.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </div>

        {showDimensionFilters && (
          <>
            <div>
              <label className="block text-[11px] font-medium text-gray-500 mb-1">
                Country
              </label>
              <select
                value={filters.country || ''}
                onChange={(e) => setFilter('country', e.target.value)}
                className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
              >
                <option value="">All Countries</option>
                {metadata?.countries.map((c) => (
                  <option key={c.code} value={c.code}>
                    {c.name} ({c.code})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-gray-500 mb-1">
                Work Mode
              </label>
              <select
                value={filters.work_mode || ''}
                onChange={(e) => setFilter('work_mode', e.target.value as WorkModeFilter | '')}
                className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
              >
                <option value="">All Work Modes</option>
                {metadata?.work_modes.map((wm) => (
                  <option key={wm} value={wm}>
                    {WORK_MODE_LABELS[wm] || wm}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-gray-500 mb-1">
                Source
              </label>
              <select
                value={filters.source || ''}
                onChange={(e) => setFilter('source', e.target.value)}
                className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
              >
                <option value="">All Sources</option>
                {metadata?.sources.map((src) => (
                  <option key={src} value={src}>
                    {src}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-gray-500 mb-1">
                Employment Type
              </label>
              <select
                value={filters.employment_type || ''}
                onChange={(e) => setFilter('employment_type', e.target.value)}
                className="w-full px-3 py-2 text-sm border border-gray-200 rounded-lg bg-white text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
              >
                <option value="">All Employment Types</option>
                {metadata?.employment_types.map((et) => (
                  <option key={et} value={et}>
                    {et}
                  </option>
                ))}
              </select>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
