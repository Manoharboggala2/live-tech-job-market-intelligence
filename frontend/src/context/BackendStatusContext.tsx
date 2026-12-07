import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import {
  API_CONFIG,
  ApiError,
  analyticsApi,
  isAbortError,
  type RetryAttemptInfo,
} from '../services/analyticsApi';

export type BackendConnectionStatus = 'connecting' | 'waking' | 'connected' | 'error';

export const BACKEND_STATUS_MESSAGES: Record<BackendConnectionStatus, string> = {
  connecting: 'Connecting to the analytics engine...',
  waking: 'Our analytics engine is starting. This may take up to a minute.',
  connected: 'Analytics engine connected.',
  error: "We're temporarily unable to reach the analytics service. Please try again.",
};

interface BackendStatusContextValue {
  status: BackendConnectionStatus;
  message: string;
  retryAttempt: number;
  maxRetries: number;
  retryConnection: () => void;
}

const BackendStatusContext = createContext<BackendStatusContextValue | undefined>(undefined);

interface BackendStatusProviderProps {
  children: ReactNode;
  /** Delay before escalating from initial connecting message to cold-start waking message. */
  wakingThresholdMs?: number;
}

export function BackendStatusProvider({
  children,
  wakingThresholdMs = 2500,
}: BackendStatusProviderProps) {
  const [status, setStatus] = useState<BackendConnectionStatus>('connecting');
  const [errorMessage, setErrorMessage] = useState<string>(BACKEND_STATUS_MESSAGES.error);
  const [retryAttempt, setRetryAttempt] = useState(0);
  const [checkTick, setCheckTick] = useState(0);
  const maxRetries = API_CONFIG.retryDelaysMs.length;
  const activeAttemptRef = useRef(0);

  const retryConnection = useCallback(() => {
    setCheckTick((t) => t + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const runId = ++activeAttemptRef.current;

    setStatus('connecting');
    setErrorMessage(BACKEND_STATUS_MESSAGES.error);
    setRetryAttempt(0);

    const wakingTimer = setTimeout(() => {
      if (!controller.signal.aborted && activeAttemptRef.current === runId) {
        setStatus((prev) => (prev === 'connecting' ? 'waking' : prev));
      }
    }, wakingThresholdMs);

    const handleRetry = (info: RetryAttemptInfo) => {
      if (controller.signal.aborted || activeAttemptRef.current !== runId) return;
      setRetryAttempt(info.attempt);
      setStatus('waking');
    };

    analyticsApi
      .checkHealth(controller.signal, {
        onRetry: handleRetry,
      })
      .then(() => {
        if (controller.signal.aborted || activeAttemptRef.current !== runId) return;
        clearTimeout(wakingTimer);
        setStatus('connected');
      })
      .catch((err: unknown) => {
        clearTimeout(wakingTimer);
        if (isAbortError(err) || controller.signal.aborted || activeAttemptRef.current !== runId) {
          return;
        }
        setErrorMessage(
          err instanceof ApiError ? err.userMessage : BACKEND_STATUS_MESSAGES.error
        );
        setStatus('error');
      });

    return () => {
      clearTimeout(wakingTimer);
      controller.abort();
    };
  }, [checkTick, wakingThresholdMs]);

  return (
    <BackendStatusContext.Provider
      value={{
        status,
        message: status === 'error' ? errorMessage : BACKEND_STATUS_MESSAGES[status],
        retryAttempt,
        maxRetries,
        retryConnection,
      }}
    >
      {children}
    </BackendStatusContext.Provider>
  );
}

export function useBackendStatus(): BackendStatusContextValue {
  const ctx = useContext(BackendStatusContext);
  if (!ctx) {
    throw new Error('useBackendStatus must be used within BackendStatusProvider');
  }
  return ctx;
}
