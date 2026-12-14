import { CheckCircle2, Clock, XCircle } from 'lucide-react';
import DepthCard3D from './DepthCard3D';
import type { MissionItem } from '../types/careerIntelligence';

interface MissionCardProps {
  mission: MissionItem;
  onDismiss?: (missionId: string) => void;
  dismissing?: boolean;
}

export default function MissionCard({
  mission,
  onDismiss,
  dismissing = false,
}: MissionCardProps) {
  const isCompleted = mission.status === 'completed';
  const isDismissed = mission.status === 'dismissed';

  return (
    <DepthCard3D interactive={!isDismissed}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            {isCompleted ? (
              <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full">
                <CheckCircle2 size={11} />
                Completed
              </span>
            ) : isDismissed ? (
              <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-600 bg-slate-100 border border-slate-200 px-2 py-0.5 rounded-full">
                <XCircle size={11} />
                Dismissed
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-blue-700 bg-blue-50 border border-blue-200 px-2 py-0.5 rounded-full">
                <Clock size={11} />
                Active
              </span>
            )}
            <span className="text-[11px] text-slate-400 font-mono">{mission.mission_code}</span>
          </div>
          <h3 className="text-sm font-semibold text-slate-900 mt-2">{mission.title}</h3>
          {mission.description && (
            <p className="text-xs text-slate-600 mt-1">{mission.description}</p>
          )}
        </div>
        {mission.status === 'active' && onDismiss && (
          <button
            type="button"
            disabled={dismissing}
            onClick={() => onDismiss(mission.mission_id)}
            className="text-xs font-medium text-slate-500 hover:text-red-600 px-2 py-1 rounded border border-slate-200 hover:border-red-200 transition-colors disabled:opacity-50"
          >
            {dismissing ? 'Dismissing...' : 'Dismiss'}
          </button>
        )}
      </div>

      <div className="mt-4">
        <div className="flex items-center justify-between text-xs text-slate-600 mb-1.5">
          <span>
            {mission.current_value} / {mission.target_value}
          </span>
          <span className="font-semibold text-slate-800">{mission.progress_percentage.toFixed(0)}%</span>
        </div>
        <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
          <div
            className={`h-full rounded-full transition-all duration-300 ${
              isCompleted ? 'bg-emerald-500' : isDismissed ? 'bg-slate-300' : 'bg-blue-600'
            }`}
            style={{ width: `${Math.min(100, Math.max(0, mission.progress_percentage))}%` }}
          />
        </div>
      </div>
    </DepthCard3D>
  );
}
