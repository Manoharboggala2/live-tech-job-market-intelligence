import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { MonthlyTrendItem } from '../../types';
import EmptyState from '../common/EmptyState';

interface JobTrendLineChartProps {
  data: MonthlyTrendItem[];
}

export default function JobTrendLineChart({ data }: JobTrendLineChartProps) {
  const hasData = data.some((d) => d.totalPostings > 0);

  if (!hasData) {
    return (
      <EmptyState
        title="No trend data for selected filters"
        message="Adjust your filters to view monthly job posting trends."
      />
    );
  }

  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false} />
          <XAxis
            dataKey="shortLabel"
            tick={{ fontSize: 12, fill: '#4b5563' }}
            axisLine={{ stroke: '#d1d5db' }}
            tickLine={false}
          />
          <YAxis
            allowDecimals={false}
            tick={{ fontSize: 12, fill: '#4b5563' }}
            axisLine={false}
            tickLine={false}
            width={36}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#ffffff',
              borderRadius: 6,
              border: '1px solid #d1d5db',
              fontSize: 13,
              boxShadow: '0 2px 6px rgba(0, 0, 0, 0.06)',
            }}
            labelFormatter={(_, payload) => {
              const item = payload?.[0]?.payload as MonthlyTrendItem | undefined;
              return item ? item.month : '';
            }}
            formatter={(value: number, name: string) => [value.toLocaleString(), name]}
          />
          <Legend
            verticalAlign="top"
            align="right"
            height={32}
            iconType="circle"
            wrapperStyle={{ fontSize: 12 }}
          />
          <Line
            type="monotone"
            dataKey="totalPostings"
            name="Total Postings"
            stroke="#2563eb"
            strokeWidth={2.25}
            dot={{ r: 3, fill: '#2563eb', strokeWidth: 0 }}
            activeDot={{ r: 5 }}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="remotePostings"
            name="Remote Postings"
            stroke="#059669"
            strokeWidth={2.25}
            dot={{ r: 3, fill: '#059669', strokeWidth: 0 }}
            activeDot={{ r: 5 }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
