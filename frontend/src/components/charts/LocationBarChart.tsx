import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { DistributionItem } from '../../types';
import EmptyState from '../common/EmptyState';

interface LocationBarChartProps {
  data: DistributionItem[];
}

export default function LocationBarChart({ data }: LocationBarChartProps) {
  if (data.length === 0) {
    return (
      <EmptyState
        title="No location data"
        message="Try adjusting your filters to view country distribution."
      />
    );
  }

  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 24 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false} />
          <XAxis
            dataKey="name"
            tick={{ fontSize: 11, fill: '#4b5563' }}
            axisLine={{ stroke: '#d1d5db' }}
            tickLine={false}
            interval={0}
            angle={-20}
            textAnchor="end"
            height={48}
          />
          <YAxis
            allowDecimals={false}
            tick={{ fontSize: 12, fill: '#4b5563' }}
            axisLine={false}
            tickLine={false}
            width={36}
          />
          <Tooltip
            cursor={{ fill: '#f3f4f6' }}
            contentStyle={{
              backgroundColor: '#ffffff',
              borderRadius: 6,
              border: '1px solid #d1d5db',
              fontSize: 13,
            }}
            formatter={(value: number, _name: string, item) => {
              const row = item?.payload as DistributionItem | undefined;
              const pct = row ? ` (${row.percentage}%)` : '';
              return [`${value.toLocaleString()} postings${pct}`, 'Count'];
            }}
          />
          <Bar
            dataKey="count"
            name="Job Postings"
            fill="#0284c7"
            radius={[4, 4, 0, 0]}
            maxBarSize={42}
            isAnimationActive={false}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
