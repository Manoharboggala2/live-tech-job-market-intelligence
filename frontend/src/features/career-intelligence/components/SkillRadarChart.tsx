import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { SkillDemandRadarItem } from '../types/careerIntelligence';

interface SkillRadarChartProps {
  items: SkillDemandRadarItem[];
}

export default function SkillRadarChart({ items }: SkillRadarChartProps) {
  const chartData = items.slice(0, 10).map((item) => ({
    name: item.skill_name,
    share: item.share_percent,
    jobs: item.job_count,
    status: item.user_skill_status,
  }));

  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chartData} layout="vertical" margin={{ top: 8, right: 20, left: 20, bottom: 8 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
          <XAxis type="number" unit="%" tick={{ fontSize: 11, fill: '#64748b' }} />
          <YAxis
            type="category"
            dataKey="name"
            width={110}
            tick={{ fontSize: 11, fill: '#334155' }}
          />
          <Tooltip
            formatter={(value: number) => [`${value}% of active jobs`, 'Market Share']}
            contentStyle={{
              borderRadius: '0.75rem',
              borderColor: '#e2e8f0',
              fontSize: '12px',
            }}
          />
          <Bar dataKey="share" radius={[0, 6, 6, 0]}>
            {chartData.map((entry, idx) => (
              <Cell
                key={`cell-${idx}`}
                fill={
                  entry.status === 'confirmed'
                    ? '#059669'
                    : entry.status === 'pending_review'
                      ? '#d97706'
                      : '#2563eb'
                }
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
