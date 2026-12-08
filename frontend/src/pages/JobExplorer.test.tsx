import '@testing-library/jest-dom/vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import JobExplorer from './JobExplorer';
import JobDetails from './JobDetails';
import { ApiError } from '../services/analyticsApi';
import { formatSalaryRange, jobsApi } from '../services/jobsApi';
import type { JobDetailResponse, JobFiltersResponse, JobsListResponse } from '../types/jobs';

const MOCK_FILTERS: JobFiltersResponse = {
  countries: [{ value: 'US', label: 'United States', count: 1200 }],
  cities: [{ value: 'San Francisco', label: 'San Francisco', count: 300 }],
  companies: [{ value: 'AcmeTech', label: 'AcmeTech', count: 25 }],
  skills: [
    { value: 'Python', label: 'Python', count: 900 },
    { value: 'PostgreSQL', label: 'PostgreSQL', count: 400 },
  ],
  roles: ['Backend Engineering'],
  employment_types: ['Full-time'],
  work_modes: ['remote', 'hybrid'],
  sources: ['greenhouse', 'lever'],
};

const MOCK_JOBS: JobsListResponse = {
  total_count: 25,
  page: 1,
  page_size: 20,
  total_pages: 2,
  items: [
    {
      job_id: 101,
      title: 'Senior Python Engineer',
      company_id: 1,
      company_name: 'AcmeTech',
      country_code: 'US',
      country_name: 'United States',
      city: 'San Francisco',
      location_label: 'San Francisco, United States',
      technology_role: 'Backend Engineering',
      employment_type: 'Full-time',
      work_mode: 'remote',
      posted_date: '2026-12-08',
      first_seen_at: '2026-12-08T06:55:00Z',
      salary_min: 140000,
      salary_max: 180000,
      salary_currency: 'USD',
      salary_period: 'annual',
      source_name: 'greenhouse',
      job_url: 'https://boards.greenhouse.io/acme/jobs/101',
      experience_level: 'fresher',
      experience_classification_status: 'confirmed',
      experience_required_years_min: 0,
      experience_required_years_max: 1,
      skills: [{ skill_id: 1, name: 'Python', category: 'Language' }],
    },
    {
      job_id: 102,
      title: 'Platform Engineer',
      company_id: 2,
      company_name: 'BetaCorp',
      country_code: 'XX',
      country_name: 'Unknown / Global',
      city: null,
      location_label: 'Remote / Unspecified',
      technology_role: 'DevOps & Cloud',
      employment_type: 'Unknown',
      work_mode: 'unknown',
      posted_date: null,
      first_seen_at: '2026-12-08T06:55:00Z',
      salary_min: 110000,
      salary_max: 130000,
      salary_currency: 'USD',
      salary_period: 'unknown',
      source_name: 'lever',
      job_url: null,
      experience_level: 'not_specified',
      experience_classification_status: 'ambiguous',
      experience_required_years_min: null,
      experience_required_years_max: null,
      skills: [],
    },
  ],
};

function NavProbe() {
  const location = useLocation();
  const navigate = useNavigate();
  return (
    <div>
      <span data-testid="current-url">{`${location.pathname}${location.search}`}</span>
      <button type="button" onClick={() => navigate(-1)}>
        Browser Back
      </button>
      <button type="button" onClick={() => navigate(1)}>
        Browser Forward
      </button>
    </div>
  );
}

describe('Public JobExplorer, URL sync, debounce, and salary safety', () => {
  afterEach(() => {
    vi.useRealTimers();
    cleanup();
    vi.restoreAllMocks();
  });

  it('does not reset rapid pagination on initial mount and removes salary sort/filter controls', async () => {
    vi.spyOn(jobsApi, 'getFilters').mockResolvedValue(MOCK_FILTERS);
    const getJobsSpy = vi
      .spyOn(jobsApi, 'getJobs')
      .mockResolvedValueOnce(MOCK_JOBS)
      .mockResolvedValueOnce({ ...MOCK_JOBS, page: 2 })
      .mockResolvedValueOnce({ items: [], total_count: 0, page: 1, page_size: 20, total_pages: 0 });

    render(
      <MemoryRouter initialEntries={['/jobs']}>
        <NavProbe />
        <Routes>
          <Route path="/jobs" element={<JobExplorer />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId('job-card-101')).toBeInTheDocument();
      expect(screen.getByRole('option', { name: /United States/ })).toBeInTheDocument();
    });

    // Salary sorting and salary min filter controls are completely removed
    expect(screen.queryByRole('option', { name: /Highest salary/i })).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Min Salary/i)).not.toBeInTheDocument();

    // Salary display labels annual and unknown periods distinctly without assuming annual
    expect(screen.getByText('USD 140,000 - USD 180,000 / annual')).toBeInTheDocument();
    expect(screen.getByText('USD 110,000 - USD 130,000 (period unspecified)')).toBeInTheDocument();
    expect(formatSalaryRange(null, null, null, null)).toBeNull();

    // Rapid pagination immediately after mount is NOT overwritten after 250ms
    fireEvent.click(screen.getByRole('button', { name: /Next/i }));
    await waitFor(() => {
      expect(screen.getByText('Page 2 of 2')).toBeInTheDocument();
      expect(screen.getByTestId('current-url')).toHaveTextContent('/jobs?page=2');
    });

    await new Promise((r) => setTimeout(r, 320));
    expect(getJobsSpy).toHaveBeenCalledTimes(2);
    expect(screen.getByTestId('current-url')).toHaveTextContent('/jobs?page=2');

    // Fresher Friendly badge renders ONLY for confirmed fresher (101), never for ambiguous (102)
    expect(screen.getByTestId('fresher-friendly-badge-101')).toBeInTheDocument();
    expect(screen.queryByTestId('fresher-friendly-badge-102')).not.toBeInTheDocument();

    // Changing country filter resets page to 1 and updates URL
    fireEvent.change(screen.getByLabelText('Country'), { target: { value: 'US' } });
    await waitFor(() => {
      expect(screen.getByText('No matching jobs found')).toBeInTheDocument();
    });
    expect(screen.getByTestId('current-url')).toHaveTextContent('/jobs?country=US');
  });

  it('debounces search input, resets page on query change, and cancels pending debounce cleanly', async () => {
    vi.useFakeTimers();
    vi.spyOn(jobsApi, 'getFilters').mockResolvedValue(MOCK_FILTERS);
    const getJobsSpy = vi.spyOn(jobsApi, 'getJobs').mockResolvedValue({ ...MOCK_JOBS, page: 2 });

    render(
      <MemoryRouter initialEntries={['/jobs?page=2']}>
        <NavProbe />
        <Routes>
          <Route path="/jobs" element={<JobExplorer />} />
        </Routes>
      </MemoryRouter>
    );

    await act(async () => {
      await vi.runOnlyPendingTimersAsync();
    });
    expect(getJobsSpy).toHaveBeenCalledTimes(1);
    expect(getJobsSpy).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2 }), expect.anything());

    const input = screen.getByPlaceholderText(/Search by job title/i);
    fireEvent.change(input, { target: { value: 'Py' } });
    // Cancel pending debounce by changing again before 250ms
    await act(async () => {
      await vi.advanceTimersByTimeAsync(150);
    });
    fireEvent.change(input, { target: { value: 'Python' } });
    // Not fired yet at 150ms + 100ms
    await act(async () => {
      await vi.advanceTimersByTimeAsync(100);
    });
    expect(getJobsSpy).toHaveBeenCalledTimes(1);

    // Fires after 250ms from second edit, resetting page back to 1
    await act(async () => {
      await vi.advanceTimersByTimeAsync(200);
    });
    expect(getJobsSpy).toHaveBeenLastCalledWith(
      expect.objectContaining({ q: 'Python', page: 1 }),
      expect.anything()
    );
    expect(screen.getByTestId('current-url')).toHaveTextContent('/jobs?q=Python');
  });

  it('restores direct URL params, browser Back/Forward, and return from JobDetails', async () => {
    vi.spyOn(jobsApi, 'getFilters').mockResolvedValue(MOCK_FILTERS);
    const getJobsSpy = vi.spyOn(jobsApi, 'getJobs').mockResolvedValue({ ...MOCK_JOBS, page: 2 });
    const detail: JobDetailResponse = {
      ...MOCK_JOBS.items[0],
      description: '<p>Build <strong>Python</strong> services.</p><script>alert(1)</script>',
      is_active: true,
      last_seen_at: '2026-12-08T06:55:00Z',
      company_website_url: 'https://acmetech.example.com',
      experience_classification_reason: 'Job description explicitly confirms zero-experience eligibility.',
    };
    vi.spyOn(jobsApi, 'getJobDetail').mockResolvedValue(detail);

    render(
      <MemoryRouter initialEntries={['/jobs?country=US&sort=title_asc&page=2']}>
        <NavProbe />
        <Routes>
          <Route path="/jobs" element={<JobExplorer />} />
          <Route path="/jobs/:jobId" element={<JobDetails />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId('job-card-101')).toBeInTheDocument();
    });
    expect(getJobsSpy).toHaveBeenCalledWith(
      expect.objectContaining({ country: 'US', sort: 'title_asc', page: 2 }),
      expect.anything()
    );

    // Change sort -> updates URL to /jobs?country=US&sort=company_asc
    fireEvent.change(screen.getByLabelText('Sort by'), { target: { value: 'company_asc' } });
    await waitFor(() => {
      expect(screen.getByTestId('current-url')).toHaveTextContent('/jobs?country=US&sort=company_asc');
    });

    // Browser Back restores previous /jobs?country=US&sort=title_asc&page=2
    fireEvent.click(screen.getByRole('button', { name: 'Browser Back' }));
    await waitFor(() => {
      expect(screen.getByTestId('current-url')).toHaveTextContent('/jobs?country=US&sort=title_asc&page=2');
    });

    // Browser Forward restores /jobs?country=US&sort=company_asc
    fireEvent.click(screen.getByRole('button', { name: 'Browser Forward' }));
    await waitFor(() => {
      expect(screen.getByTestId('current-url')).toHaveTextContent('/jobs?country=US&sort=company_asc');
    });

    // Navigate into JobDetails and click Back to Job Explorer preserving search state
    fireEvent.click(screen.getByRole('link', { name: 'Senior Python Engineer' }));
    await waitFor(() => {
      expect(screen.getByText(/Build Python services\./)).toBeInTheDocument();
    });
    expect(screen.getByTestId('current-url')).toHaveTextContent('/jobs/101?country=US&sort=company_asc');

    fireEvent.click(screen.getByRole('link', { name: /Back to Job Explorer/i }));
    await waitFor(() => {
      expect(screen.getByTestId('current-url')).toHaveTextContent('/jobs?country=US&sort=company_asc');
    });

    // Toggling "Include job descriptions" persists in URL, passes include_descriptions=true, and resets page
    const descCheckbox = screen.getByLabelText(/Include job descriptions/i);
    expect(descCheckbox).not.toBeChecked();
    fireEvent.click(descCheckbox);
    await waitFor(() => {
      expect(screen.getByTestId('current-url')).toHaveTextContent(
        '/jobs?country=US&sort=company_asc&include_descriptions=true'
      );
      expect(getJobsSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ include_descriptions: true, page: 1 }),
        expect.anything()
      );
    });

    // Browser Back unchecks deep description search and restores previous URL
    fireEvent.click(screen.getByRole('button', { name: 'Browser Back' }));
    await waitFor(() => {
      expect(screen.getByTestId('current-url')).toHaveTextContent('/jobs?country=US&sort=company_asc');
      expect(screen.getByLabelText(/Include job descriptions/i)).not.toBeChecked();
    });

    // Selecting Experience Level persists in URL, passes experience_level, and resets page
    fireEvent.change(screen.getByLabelText('Experience Level'), { target: { value: 'fresher' } });
    await waitFor(() => {
      expect(screen.getByTestId('current-url')).toHaveTextContent(
        '/jobs?country=US&sort=company_asc&experience_level=fresher'
      );
      expect(getJobsSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({ experience_level: 'fresher', page: 1 }),
        expect.anything()
      );
    });
  });

  it('shows error state and retries cleanly', async () => {
    vi.spyOn(jobsApi, 'getFilters').mockResolvedValue(MOCK_FILTERS);
    const spy = vi
      .spyOn(jobsApi, 'getJobs')
      .mockRejectedValueOnce(new ApiError(503, 'Service unavailable'))
      .mockResolvedValueOnce(MOCK_JOBS);

    render(
      <MemoryRouter initialEntries={['/jobs']}>
        <Routes>
          <Route path="/jobs" element={<JobExplorer />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(
        screen.getByText("We're temporarily unable to reach the analytics service. Please try again.")
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /retry/i }));
    await waitFor(() => {
      expect(screen.getByTestId('job-card-101')).toBeInTheDocument();
    });
    expect(spy).toHaveBeenCalledTimes(2);
  });
});
