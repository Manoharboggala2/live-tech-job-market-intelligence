import { Calendar, TrendingDown, TrendingUp } from 'lucide-react';
import DepthCard3D from './DepthCard3D';
import type { WeeklyReportSummary } from '../types/careerIntelligence';

interface WeeklyReportCardProps {
  report: WeeklyReportSummary;
  onSelect?: (weekStart: string) => void;
  selected?: boolean;
}

export default function WeeklyReportCard({
  report,
  onSelect,
  selected = false,
}: WeeklyReportCardProps) {
  const delta = report.readiness_delta;

  return (
    <DepthCard3D className={selected ? 'ring-2 ring-blue-500/40' : ''}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500">
            <Calendar size={13} />
            <span>
              {report.week_start} – {report.week_end}
            </span>
          </div>
          <div className="flex items-baseline gap-2.5 mt-2">
            <span className="text-2xl font-bold text-slate-900">
              {report.readiness_score !== null ? `${report.readiness_score.toFixed(1)}` : 'N/A'}
            </span>
            {delta !== null && (
              <span
                className={`inline-flex items-center gap-1 text-xs font-semibold ${
                  delta >= 0 ? 'text-emerald-600' : 'text-red-600'
                }`}
              >
                {delta >= 0 ? <TrendingUp size={12} /> : <TrendingDown size={12} />}
                {delta >= 0 ? `+${delta.toFixed(1)}` : delta.toFixed(1)}
              </span>
            )}
          </div>
        </div>
        {onSelect && (
          <button
            type="button"
            onClick={() => onSelect(report.week_start)}
            className="text-xs font-semibold text-blue-700 hover:text-blue-800 px-3 py-1.5 rounded-lg bg-blue-50 hover:bg-blue-100 transition-colors"
          >
            {selected ? 'Viewing' : 'View report'}
          </button>
        )}
      </div>

      <div className="grid grid-cols-3 gap-3 mt-4 pt-3 border-t border-slate-100 text-xs">
        <div>
          <p className="text-slate-500">Matching Jobs</p>
          <p className="font-semibold text-slate-900 mt-0.5">{report.new_matching_jobs_count}</p>
        </div>
        <div>
          <p className="text-slate-500">Applications</p>
          <p className="font-semibold text-slate-900 mt-0.5">{report.applications_count}</p>
        </div>
        <div>
          <p className="text-slate-500">Missions Done</p>
          <p className="font-semibold text-slate-900 mt-0.5">{report.missions_completed_count}</p>
        </div>
      </div>
    </DepthCard3D>
  );
}
