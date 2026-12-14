import { Link } from 'react-router-dom';
import { AlertCircle, ArrowRight, Info } from 'lucide-react';

interface CareerEmptyStateProps {
  title: string;
  description: string;
  actionLabel?: string;
  actionTo?: string;
  onRetry?: () => void;
  variant?: 'info' | 'warning' | 'error';
}

export default function CareerEmptyState({
  title,
  description,
  actionLabel,
  actionTo,
  onRetry,
  variant = 'info',
}: CareerEmptyStateProps) {
  const palette =
    variant === 'error'
      ? 'bg-red-50/90 border-red-200 text-red-900'
      : variant === 'warning'
        ? 'bg-amber-50/90 border-amber-200 text-amber-900'
        : 'bg-white/90 border-slate-200 text-slate-900';

  const Icon = variant === 'error' || variant === 'warning' ? AlertCircle : Info;

  return (
    <div className={`rounded-xl border p-6 ${palette}`}>
      <div className="flex items-start gap-3">
        <Icon size={18} className="mt-0.5 flex-shrink-0" />
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-semibold">{title}</h3>
          <p className="text-xs opacity-85 mt-1 leading-relaxed">{description}</p>
          <div className="flex flex-wrap items-center gap-3 mt-3">
            {actionLabel && actionTo && (
              <Link
                to={actionTo}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-700 hover:text-blue-800"
              >
                <span>{actionLabel}</span>
                <ArrowRight size={13} />
              </Link>
            )}
            {onRetry && (
              <button
                type="button"
                onClick={onRetry}
                className="px-3 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-medium hover:bg-slate-800"
              >
                Retry
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
