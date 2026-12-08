import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import DataFreshnessIndicator from './DataFreshnessIndicator';
import MarketOverview from '../../pages/MarketOverview';
import { BackendStatusProvider } from '../../context/BackendStatusContext';
import { FiltersProvider } from '../../context/FiltersContext';
import { analyticsApi } from '../../services/analyticsApi';
import type { FreshnessMetadata, OverviewResponse } from '../../types/analytics';
import { deriveFreshnessState, formatLocalTimestamp, parseUtcTimestamp } from '../../utils/freshness';

if (typeof globalThis.ResizeObserver === 'undefined') {
  globalThis.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}

function buildOverviewResponse(freshness: FreshnessMetadata, snapshotDate = '2026-12-08'): OverviewResponse {
  return {
    snapshot_date: snapshotDate,
    total_jobs: 1036,
    by_source: [{ label: 'greenhouse', count: 759 }],
    by_work_mode: [{ label: 'remote', count: 400 }],
    by_employment_type: [{ label: 'Full-time', count: 1036 }],
    by_location: [{ country_code: 'US', country_name: 'United States', count: 500 }],
    by_company: [{ label: 'Example Corp', count: 50 }],
    freshness,
  };
}

describe('DataFreshnessIndicator and freshness helpers', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('renders valid successful timestamp with relative time and exact local tooltip', () => {
    const now = new Date('2026-12-08T10:00:00Z');
    const freshness: FreshnessMetadata = {
      snapshot_dates_available: 2,
      latest_etl_run_at: '2026-12-08T08:00:00Z',
      latest_etl_status: 'success',
      sources: [
        {
          source_name: 'greenhouse',
          last_success_at: '2026-12-08T07:58:00Z',
          records_extracted: 5618,
        },
      ],
    };

    render(
      <DataFreshnessIndicator
        freshness={freshness}
        formatOptions={{ now, timeZone: 'UTC', locale: 'en-US' }}
      />
    );

    const badge = screen.getByTestId('data-freshness-indicator');
    expect(badge).toHaveAttribute('data-freshness-kind', 'fresh');
    expect(screen.getByText('Updated 2 hours ago')).toBeInTheDocument();
    expect(badge.getAttribute('title')).toContain('greenhouse');
    expect(screen.getByText(/Dec 8, 2026/)).toBeInTheDocument();
  });

  it('renders partial_success distinctly from full success', () => {
    const now = new Date('2026-12-08T10:00:00Z');
    const freshness: FreshnessMetadata = {
      snapshot_dates_available: 2,
      latest_etl_run_at: '2026-12-08T08:00:00Z',
      latest_etl_status: 'partial_success',
      sources: [],
    };

    render(
      <DataFreshnessIndicator
        freshness={freshness}
        formatOptions={{ now, timeZone: 'UTC', locale: 'en-US' }}
      />
    );

    const badge = screen.getByTestId('data-freshness-indicator');
    expect(badge).toHaveAttribute('data-freshness-kind', 'partial');
    expect(screen.getByText('Partial update · 2 hours ago')).toBeInTheDocument();
    expect(screen.getByText(/Some sources incomplete/)).toBeInTheDocument();
  });

  it('never reports a failed ETL run as a successful update', () => {
    const now = new Date('2026-12-08T10:00:00Z');
    const freshness: FreshnessMetadata = {
      snapshot_dates_available: 2,
      latest_etl_run_at: '2026-12-08T09:55:00Z',
      latest_etl_status: 'failed',
      sources: [],
    };

    render(<DataFreshnessIndicator freshness={freshness} formatOptions={{ now }} />);

    const badge = screen.getByTestId('data-freshness-indicator');
    expect(badge).toHaveAttribute('data-freshness-kind', 'unavailable');
    expect(screen.getByText('Last update unavailable')).toBeInTheDocument();
    expect(screen.getByText(/Latest run failed/)).toBeInTheDocument();
  });

  it('handles missing timestamp without falling back to browser current time', () => {
    const freshness: FreshnessMetadata = {
      snapshot_dates_available: 1,
      latest_etl_run_at: null,
      latest_etl_status: null,
      sources: [],
    };

    render(<DataFreshnessIndicator freshness={freshness} />);

    const badge = screen.getByTestId('data-freshness-indicator');
    expect(badge).toHaveAttribute('data-freshness-kind', 'unavailable');
    expect(screen.getByText('Last update unavailable')).toBeInTheDocument();
    expect(screen.queryByText(/just now/i)).not.toBeInTheDocument();
  });

  it('handles invalid or impossible timestamps safely', () => {
    expect(parseUtcTimestamp('not-a-timestamp')).toBeNull();
    expect(parseUtcTimestamp('2026-02-30T10:00:00Z')).toBeNull();
    expect(parseUtcTimestamp('')).toBeNull();

    render(
      <DataFreshnessIndicator
        freshness={{
          snapshot_dates_available: 1,
          latest_etl_run_at: 'invalid-date-value',
          latest_etl_status: 'success',
          sources: [],
        }}
      />
    );

    const badge = screen.getByTestId('data-freshness-indicator');
    expect(badge).toHaveAttribute('data-freshness-kind', 'unavailable');
    expect(screen.getByText('Collection timestamp unavailable')).toBeInTheDocument();
  });

  it('marks data older than the 8-hour freshness window as stale', () => {
    const now = new Date('2026-12-08T20:00:00Z');
    const freshness: FreshnessMetadata = {
      snapshot_dates_available: 2,
      latest_etl_run_at: '2026-12-08T10:00:00Z',
      latest_etl_status: 'success',
      sources: [],
    };

    render(
      <DataFreshnessIndicator
        freshness={freshness}
        formatOptions={{ now, timeZone: 'UTC', locale: 'en-US' }}
      />
    );

    const badge = screen.getByTestId('data-freshness-indicator');
    expect(badge).toHaveAttribute('data-freshness-kind', 'stale');
    expect(screen.getByText('Stale · Updated 10 hours ago')).toBeInTheDocument();
  });

  it('converts UTC timestamps accurately into the target local timezone', () => {
    const parsed = parseUtcTimestamp('2026-12-08T04:30:00Z');
    expect(parsed).not.toBeNull();

    const istFormatted = formatLocalTimestamp(parsed!, {
      timeZone: 'Asia/Kolkata',
      locale: 'en-US',
    });
    const nyFormatted = formatLocalTimestamp(parsed!, {
      timeZone: 'America/New_York',
      locale: 'en-US',
    });

    expect(istFormatted).toContain('Dec 8, 2026');
    expect(istFormatted).toContain('10:00 AM');
    expect(nyFormatted).toContain('Dec 7, 2026');
    expect(nyFormatted).toContain('11:30 PM');

    // Naive ISO strings from backend without offset are normalized as UTC cleanly
    const derived = deriveFreshnessState(
      {
        snapshot_dates_available: 1,
        latest_etl_run_at: '2026-12-08T04:30:00',
        latest_etl_status: 'success',
        sources: [],
      },
      { now: new Date('2026-12-08T05:30:00Z'), timeZone: 'Asia/Kolkata', locale: 'en-US' }
    );
    expect(derived.relativeTime).toBe('1 hour ago');
    expect(derived.exactLocalTime).toContain('10:00 AM');
  });

  it('refreshes the indicator on MarketOverview when overview data is refetched', async () => {
    vi.spyOn(analyticsApi, 'checkHealth').mockResolvedValue({ status: 'ok' });
    vi.spyOn(analyticsApi, 'getFilters').mockResolvedValue({
      sources: ['greenhouse'],
      work_modes: ['remote'],
      employment_types: ['Full-time'],
      countries: [{ code: 'US', name: 'United States' }],
      snapshot_dates: ['2026-12-08', '2026-12-07'],
      skill_categories: ['Language'],
    });
    vi.spyOn(analyticsApi, 'getSkills').mockResolvedValue({
      snapshot_date: '2026-12-08',
      population_jobs: 1036,
      page: 1,
      page_size: 10,
      total_skills: 1,
      items: [
        { skill_id: 1, skill_name: 'Python', category: 'Language', job_count: 500, demand_percentage: 48.3 },
      ],
    });
    vi.spyOn(analyticsApi, 'getDataQuality').mockResolvedValue({
      total_core_jobs: 1036,
      jobs_with_valid_url: 1036,
      jobs_missing_location: 0,
      jobs_missing_skills: 0,
      cross_source_duplicate_candidates: 0,
      salary_coverage_count: 100,
      snapshot_dates_count: 2,
      latest_snapshot_date: '2026-12-08',
      latest_snapshot_jobs: 1036,
      source_coverage: [{ source_name: 'greenhouse', core_jobs: 759 }],
      summary_notes: [],
    });

    const recentFirst = new Date(Date.now() - 2 * 60 * 60 * 1000).toISOString();
    const recentRefetch = new Date(Date.now() - 30 * 60 * 1000).toISOString();

    const getOverviewSpy = vi
      .spyOn(analyticsApi, 'getOverview')
      .mockResolvedValueOnce(
        buildOverviewResponse(
          {
            snapshot_dates_available: 2,
            latest_etl_run_at: recentFirst,
            latest_etl_status: 'success',
            sources: [],
          },
          '2026-12-08'
        )
      )
      .mockResolvedValueOnce(
        buildOverviewResponse(
          {
            snapshot_dates_available: 2,
            latest_etl_run_at: recentRefetch,
            latest_etl_status: 'partial_success',
            sources: [],
          },
          '2026-12-07'
        )
      );

    render(
      <BackendStatusProvider>
        <FiltersProvider>
          <MarketOverview />
        </FiltersProvider>
      </BackendStatusProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId('data-freshness-indicator')).toHaveAttribute(
        'data-freshness-kind',
        'fresh'
      );
    });
    expect(screen.getByText('Updated 2 hours ago')).toBeInTheDocument();

    // Changing snapshot filter refetches overview and updates freshness indicator cleanly without extra polling
    const selects = screen.getAllByRole('combobox');
    fireEvent.change(selects[0], { target: { value: '2026-12-07' } });

    await waitFor(() => {
      expect(screen.getByTestId('data-freshness-indicator')).toHaveAttribute(
        'data-freshness-kind',
        'partial'
      );
    });
    expect(screen.getByText('Partial update · 30 minutes ago')).toBeInTheDocument();
    expect(getOverviewSpy).toHaveBeenCalledTimes(2);
  });
});
