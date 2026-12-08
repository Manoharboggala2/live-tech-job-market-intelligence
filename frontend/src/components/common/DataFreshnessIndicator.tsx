import { AlertCircle, AlertTriangle, CheckCircle2, Clock } from 'lucide-react';
import type { FreshnessMetadata } from '../../types/analytics';
import { deriveFreshnessState, type FreshnessFormatOptions } from '../../utils/freshness';

interface DataFreshnessIndicatorProps {
  freshness: FreshnessMetadata | null | undefined;
  formatOptions?: FreshnessFormatOptions;
}

const STYLE_BY_KIND = {
  fresh: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  partial: 'bg-amber-50 text-amber-800 border-amber-200',
  stale: 'bg-orange-50 text-orange-800 border-orange-200',
  unavailable: 'bg-gray-100 text-gray-700 border-gray-200',
} as const;

export default function DataFreshnessIndicator({
  freshness,
  formatOptions,
}: DataFreshnessIndicatorProps) {
  const derived = deriveFreshnessState(freshness, formatOptions);

  const Icon =
    derived.kind === 'fresh'
      ? CheckCircle2
      : derived.kind === 'partial'
        ? AlertTriangle
        : derived.kind === 'stale'
          ? Clock
          : AlertCircle;

  return (
    <div
      data-testid="data-freshness-indicator"
      data-freshness-kind={derived.kind}
      title={derived.tooltip}
      className={`inline-flex items-start gap-2 rounded-lg border px-3 py-2 text-xs leading-tight max-w-full ${STYLE_BY_KIND[derived.kind]}`}
    >
      <Icon size={14} className="mt-0.5 flex-shrink-0" aria-hidden="true" />
      <div className="min-w-0">
        <div className="font-semibold">{derived.primaryLabel}</div>
        <div className="text-[11px] opacity-85 truncate">
          {derived.rawUtcIso ? (
            <time dateTime={derived.rawUtcIso}>{derived.secondaryLabel}</time>
          ) : (
            <span>{derived.secondaryLabel}</span>
          )}
        </div>
      </div>
    </div>
  );
}
