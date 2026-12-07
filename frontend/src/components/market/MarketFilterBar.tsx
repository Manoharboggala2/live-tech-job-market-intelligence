import { Filter, RotateCcw, Database } from 'lucide-react';
import type { DateRangeOption, MarketOverviewFilters } from '../../types';
import {
  COUNTRY_OPTIONS,
  DATE_RANGE_OPTIONS,
  DEFAULT_MARKET_FILTERS,
  EXPERIENCE_LEVEL_OPTIONS,
  ROLE_OPTIONS,
  WORK_MODE_OPTIONS,
} from '../../data/marketOverviewData';

interface MarketFilterBarProps {
  filters: MarketOverviewFilters;
  onChange: (next: MarketOverviewFilters) => void;
  totalMatches: number;
}

export default function MarketFilterBar({
  filters,
  onChange,
  totalMatches,
}: MarketFilterBarProps) {
  const activeCount = [
    filters.country !== DEFAULT_MARKET_FILTERS.country,
    filters.role !== DEFAULT_MARKET_FILTERS.role,
    filters.workMode !== DEFAULT_MARKET_FILTERS.workMode,
    filters.experienceLevel !== DEFAULT_MARKET_FILTERS.experienceLevel,
    filters.dateRange !== DEFAULT_MARKET_FILTERS.dateRange,
  ].filter(Boolean).length;

  const updateField = <K extends keyof MarketOverviewFilters>(
    key: K,
    value: MarketOverviewFilters[K]
  ) => {
    onChange({ ...filters, [key]: value });
  };

  return (
    <section
      aria-label="Dashboard Filters"
      className="bg-white border border-gray-200 rounded-lg p-4 mb-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2">
          <Filter size={15} className="text-gray-500" />
          <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-600">
            Dashboard Filters
          </h2>
          {activeCount > 0 && (
            <span className="inline-flex items-center px-2 py-0.5 text-xs font-medium bg-blue-50 text-blue-700 border border-blue-200 rounded">
              {activeCount} active
            </span>
          )}
          <span className="text-xs text-gray-400 hidden sm:inline">
            • {totalMatches.toLocaleString()} matching postings
          </span>
        </div>

        <div className="flex items-center gap-3">
          <span
            className="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium bg-amber-50 text-amber-800 border border-amber-200 rounded"
            title="Simulated dataset structured for future Oracle Autonomous Database API responses"
          >
            <Database size={12} className="text-amber-600" />
            Demo Dataset (Mock)
          </span>

          {activeCount > 0 && (
            <button
              type="button"
              onClick={() => onChange(DEFAULT_MARKET_FILTERS)}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium text-gray-600 hover:text-gray-900 bg-gray-100 hover:bg-gray-200 rounded transition-colors"
            >
              <RotateCcw size={12} />
              Reset
            </button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        <div>
          <label htmlFor="filter-country" className="block text-xs font-medium text-gray-600 mb-1">
            Country
          </label>
          <select
            id="filter-country"
            value={filters.country}
            onChange={(e) => updateField('country', e.target.value)}
            className="w-full h-9 px-2.5 text-sm bg-white border border-gray-300 rounded-md text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
          >
            {COUNTRY_OPTIONS.map((country) => (
              <option key={country} value={country}>
                {country}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="filter-role" className="block text-xs font-medium text-gray-600 mb-1">
            Technology Role
          </label>
          <select
            id="filter-role"
            value={filters.role}
            onChange={(e) => updateField('role', e.target.value)}
            className="w-full h-9 px-2.5 text-sm bg-white border border-gray-300 rounded-md text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
          >
            {ROLE_OPTIONS.map((role) => (
              <option key={role} value={role}>
                {role}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="filter-work-mode" className="block text-xs font-medium text-gray-600 mb-1">
            Work Mode
          </label>
          <select
            id="filter-work-mode"
            value={filters.workMode}
            onChange={(e) => updateField('workMode', e.target.value)}
            className="w-full h-9 px-2.5 text-sm bg-white border border-gray-300 rounded-md text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
          >
            {WORK_MODE_OPTIONS.map((mode) => (
              <option key={mode} value={mode}>
                {mode}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="filter-experience" className="block text-xs font-medium text-gray-600 mb-1">
            Experience Level
          </label>
          <select
            id="filter-experience"
            value={filters.experienceLevel}
            onChange={(e) => updateField('experienceLevel', e.target.value)}
            className="w-full h-9 px-2.5 text-sm bg-white border border-gray-300 rounded-md text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
          >
            {EXPERIENCE_LEVEL_OPTIONS.map((level) => (
              <option key={level} value={level}>
                {level}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="filter-date-range" className="block text-xs font-medium text-gray-600 mb-1">
            Date Range
          </label>
          <select
            id="filter-date-range"
            value={filters.dateRange}
            onChange={(e) => updateField('dateRange', e.target.value as DateRangeOption)}
            className="w-full h-9 px-2.5 text-sm bg-white border border-gray-300 rounded-md text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
          >
            {DATE_RANGE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>
    </section>
  );
}
