import { AlertCircle, Clock, Loader2, RefreshCw, Server } from 'lucide-react';
import type { BackendConnectionStatus } from '../../context/BackendStatusContext';

interface BackendStatusScreenProps {
  status: Exclude<BackendConnectionStatus, 'connected'>;
  message: string;
  retryAttempt?: number;
  maxRetries?: number;
  onRetry?: () => void;
}

export default function BackendStatusScreen({
  status,
  message,
  retryAttempt = 0,
  maxRetries = 3,
  onRetry,
}: BackendStatusScreenProps) {
  const isError = status === 'error';
  const isWaking = status === 'waking';

  return (
    <div
      className="min-h-[60vh] flex items-center justify-center px-4"
      role="status"
      aria-live="polite"
    >
      <div className="w-full max-w-md bg-white border border-gray-200 rounded-xl shadow-sm p-8 text-center">
        <div
          className={`w-12 h-12 rounded-full mx-auto flex items-center justify-center mb-4 ${
            isError ? 'bg-red-50 text-red-600' : 'bg-blue-50 text-blue-600'
          }`}
        >
          {isError ? (
            <AlertCircle size={24} />
          ) : isWaking ? (
            <Server size={24} className="animate-pulse" />
          ) : (
            <Loader2 size={24} className="animate-spin" />
          )}
        </div>

        <h3 className="text-base font-semibold text-gray-900">
          {isError
            ? 'Analytics Engine Unavailable'
            : isWaking
              ? 'Waking Up Analytics Engine'
              : 'Initializing Analytics Hub'}
        </h3>

        <p className="text-sm text-gray-600 mt-2 leading-relaxed">{message}</p>

        {!isError && (
          <div className="mt-5 flex items-center justify-center gap-2 text-xs text-gray-500">
            <Clock size={14} className="text-blue-500 flex-shrink-0" />
            <span>
              {retryAttempt > 0
                ? `Waiting for service startup (attempt ${retryAttempt} of ${maxRetries})...`
                : 'Checking API readiness...'}
            </span>
          </div>
        )}

        {isError && onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="mt-6 inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 rounded-lg transition-colors"
          >
            <RefreshCw size={15} />
            Retry Connection
          </button>
        )}
      </div>
    </div>
  );
}
