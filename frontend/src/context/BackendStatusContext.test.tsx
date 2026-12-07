import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import Layout from '../components/layout/Layout';
import LoadingState from '../components/common/LoadingState';
import ErrorState from '../components/common/ErrorState';
import {
  BACKEND_STATUS_MESSAGES,
  BackendStatusProvider,
} from './BackendStatusContext';
import { ApiError, TIMEOUT_USER_MESSAGE, analyticsApi } from '../services/analyticsApi';

function renderWithLayout(wakingThresholdMs = 50) {
  return render(
    <MemoryRouter initialEntries={['/market-overview']}>
      <BackendStatusProvider wakingThresholdMs={wakingThresholdMs}>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/market-overview" element={<div>Dashboard Content Ready</div>} />
          </Route>
        </Routes>
      </BackendStatusProvider>
    </MemoryRouter>
  );
}

describe('BackendStatusProvider cold-start UX and UI states', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('displays initial connecting message, transitions to waking state, then connects', async () => {
    let resolveHealth!: (val: { status: string }) => void;

    vi.spyOn(analyticsApi, 'checkHealth').mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveHealth = resolve;
        })
    );

    renderWithLayout(30);

    expect(screen.getByText(BACKEND_STATUS_MESSAGES.connecting)).toBeInTheDocument();
    expect(screen.queryByText('Dashboard Content Ready')).not.toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText(BACKEND_STATUS_MESSAGES.waking)).toBeInTheDocument();
    });

    resolveHealth({ status: 'ok' });

    await waitFor(() => {
      expect(screen.getByText('Dashboard Content Ready')).toBeInTheDocument();
      expect(screen.getByText(BACKEND_STATUS_MESSAGES.connected)).toBeInTheDocument();
    });
  });

  it('shows friendly error message on permanent failure and recovers on retry', async () => {
    const healthSpy = vi
      .spyOn(analyticsApi, 'checkHealth')
      .mockRejectedValueOnce(new ApiError(503, 'Service unavailable'))
      .mockResolvedValueOnce({ status: 'ok' });

    renderWithLayout(1000);

    await waitFor(() => {
      expect(screen.getByText(BACKEND_STATUS_MESSAGES.error)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /retry connection/i }));

    await waitFor(() => {
      expect(screen.getByText('Dashboard Content Ready')).toBeInTheDocument();
    });
    expect(healthSpy).toHaveBeenCalledTimes(2);
  });

  it('renders reusable LoadingState and ErrorState components cleanly', () => {
    const onRetry = vi.fn();
    render(
      <div>
        <LoadingState message="Loading market overview..." hint="Waiting for snapshot" />
        <ErrorState
          message="We're temporarily unable to reach the analytics service. Please try again."
          onRetry={onRetry}
        />
      </div>
    );

    expect(screen.getByText('Loading market overview...')).toBeInTheDocument();
    expect(screen.getByText('Waiting for snapshot')).toBeInTheDocument();
    expect(
      screen.getByText("We're temporarily unable to reach the analytics service. Please try again.")
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /retry/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('shows clear timeout message when cold-start total deadline expires', async () => {
    vi.spyOn(analyticsApi, 'checkHealth').mockRejectedValueOnce(
      new ApiError(0, 'Total request deadline exceeded after 100000ms', {
        userMessage: TIMEOUT_USER_MESSAGE,
        isTransient: true,
      })
    );

    renderWithLayout(1000);

    await waitFor(() => {
      expect(screen.getByText(TIMEOUT_USER_MESSAGE)).toBeInTheDocument();
    });
  });
});
