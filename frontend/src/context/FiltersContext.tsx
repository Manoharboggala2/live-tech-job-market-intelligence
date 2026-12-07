import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { analyticsApi, ApiError, isAbortError } from '../services/analyticsApi';
import { useBackendStatus } from './BackendStatusContext';
import type { AnalyticsFilterParams, FiltersMetadataResponse, WorkModeFilter } from '../types/analytics';

interface FiltersContextValue {
  filters: AnalyticsFilterParams;
  metadata: FiltersMetadataResponse | null;
  loadingMetadata: boolean;
  metadataError: string | null;
  setFilter: <K extends keyof AnalyticsFilterParams>(key: K, value: AnalyticsFilterParams[K]) => void;
  resetFilters: () => void;
  reloadMetadata: () => void;
}

const DEFAULT_FILTERS: AnalyticsFilterParams = {
  snapshot_date: '',
  country: '',
  work_mode: '',
  source: '',
  employment_type: '',
};

const FiltersContext = createContext<FiltersContextValue | undefined>(undefined);

export function FiltersProvider({ children }: { children: ReactNode }) {
  const { status: backendStatus } = useBackendStatus();
  const [filters, setFilters] = useState<AnalyticsFilterParams>(DEFAULT_FILTERS);
  const [metadata, setMetadata] = useState<FiltersMetadataResponse | null>(null);
  const [loadingMetadata, setLoadingMetadata] = useState(true);
  const [metadataError, setMetadataError] = useState<string | null>(null);
  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    if (backendStatus !== 'connected') {
      return;
    }

    const controller = new AbortController();
    setLoadingMetadata(true);
    setMetadataError(null);

    analyticsApi
      .getFilters(controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return;
        setMetadata(data);
        setFilters((prev) => ({
          ...prev,
          snapshot_date: prev.snapshot_date || data.snapshot_dates[0] || '',
        }));
      })
      .catch((err: unknown) => {
        if (isAbortError(err) || controller.signal.aborted) return;
        setMetadataError(
          err instanceof ApiError ? err.userMessage : 'Unable to load filter options right now.'
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingMetadata(false);
        }
      });

    return () => controller.abort();
  }, [backendStatus, reloadTick]);

  const setFilter = useCallback(
    <K extends keyof AnalyticsFilterParams>(key: K, value: AnalyticsFilterParams[K]) => {
      setFilters((prev) => ({
        ...prev,
        [key]: (value ?? '') as WorkModeFilter | string,
      }));
    },
    []
  );

  const resetFilters = useCallback(() => {
    setFilters({
      ...DEFAULT_FILTERS,
      snapshot_date: metadata?.snapshot_dates[0] || '',
    });
  }, [metadata]);

  const reloadMetadata = useCallback(() => {
    setReloadTick((t) => t + 1);
  }, []);

  return (
    <FiltersContext.Provider
      value={{
        filters,
        metadata,
        loadingMetadata,
        metadataError,
        setFilter,
        resetFilters,
        reloadMetadata,
      }}
    >
      {children}
    </FiltersContext.Provider>
  );
}

export function useGlobalFilters(): FiltersContextValue {
  const ctx = useContext(FiltersContext);
  if (!ctx) {
    throw new Error('useGlobalFilters must be used within FiltersProvider');
  }
  return ctx;
}
