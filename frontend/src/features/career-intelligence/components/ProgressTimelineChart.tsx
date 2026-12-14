import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { ReadinessSnapshotPoint } from '../types/careerIntelligence';

interface ProgressTimelineChartProps {
  snapshots: ReadinessSnapshotPoint[];
}

export default function ProgressTimelineChart({ snapshots }: ProgressTimelineChartProps) {
  const data = snapshots
    .filter((s) => s.overall_score !== null)
    .map((s) => ({
      date: s.snapshot_date,
      score: s.overall_score,
      skills: s.confirmed_skills_count,
    }));

  if (data.length === 0) {
    return null;
  }

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="ciScoreGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#2563eb" stopOpacity={0.28} />
              <stop offset="95%" stopColor="#2563eb" stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} />
          <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#64748b' }} />
          <Tooltip
            contentStyle={{
              borderRadius: '0.75rem',
              borderColor: '#e2e8f0',
              fontSize: '12px',
            }}
          />
          <Area
            type="monotone"
            dataKey="score"
            name="Readiness Score"
            stroke="#2563eb"
            strokeWidth={2}
            fill="url(#ciScoreGradient)"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
