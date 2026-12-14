import type { ReadinessStatus } from '../types/careerIntelligence';

interface ReadinessGaugeProps {
  score: number | null;
  status: ReadinessStatus;
}

export default function ReadinessGauge({ score, status }: ReadinessGaugeProps) {
  const radius = 52;
  const circumference = 2 * Math.PI * radius;
  const clamped = score !== null ? Math.max(0, Math.min(100, score)) : 0;
  const offset = circumference - (clamped / 100) * circumference;

  const strokeColor =
    status !== 'ready'
      ? '#94a3b8'
      : clamped >= 75
        ? '#059669'
        : clamped >= 50
          ? '#2563eb'
          : '#0891b2';

  return (
    <div className="relative inline-flex items-center justify-center w-36 h-36">
      <svg className="w-36 h-36 -rotate-90" viewBox="0 0 128 128" aria-hidden="true">
        <circle
          cx="64"
          cy="64"
          r={radius}
          fill="none"
          stroke="#e2e8f0"
          strokeWidth="10"
        />
        {score !== null && (
          <circle
            cx="64"
            cy="64"
            r={radius}
            fill="none"
            stroke={strokeColor}
            strokeWidth="10"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
          />
        )}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        {score !== null ? (
          <>
            <span className="text-3xl font-bold text-slate-900">{score.toFixed(1)}</span>
            <span className="text-[11px] font-medium text-slate-500">out of 100</span>
          </>
        ) : (
          <>
            <span className="text-lg font-bold text-slate-700">Pending</span>
            <span className="text-[11px] font-medium text-slate-500 px-2">
              {status === 'incomplete_profile' ? 'Complete profile' : 'Awaiting market data'}
            </span>
          </>
        )}
      </div>
    </div>
  );
}
