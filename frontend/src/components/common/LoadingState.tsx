import { Loader2 } from 'lucide-react';

interface LoadingStateProps {
  message?: string;
  hint?: string;
}

export default function LoadingState({
  message = 'Loading data...',
  hint,
}: LoadingStateProps) {
  return (
    <div
      className="flex flex-col items-center justify-center py-16 text-gray-500 text-center"
      role="status"
      aria-live="polite"
    >
      <Loader2 size={32} className="animate-spin mb-3 text-blue-600" />
      <p className="text-sm font-medium text-gray-700">{message}</p>
      {hint && <p className="text-xs text-gray-500 mt-1 max-w-sm">{hint}</p>}
    </div>
  );
}
