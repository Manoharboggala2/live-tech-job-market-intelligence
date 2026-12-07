import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { SkillDemandItem } from '../../types';
import EmptyState from '../common/EmptyState';

interface HorizontalSkillBarChartProps {
  data: SkillDemandItem[];
}

export default function HorizontalSkillBarChart({ data }: HorizontalSkillBarChartProps) {
  if (data.length === 0) {
    return (
      <EmptyState
        title="No skill demand data"
        message="Try broadening your filter selection."
      />
    );
  }

  return (
    <div className="h-80 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={data}
          layout="vertical"
          margin={{ top: 4, right: 36, left: 8, bottom: 4 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" horizontal={false} />
          <XAxis
            type="number"
            allowDecimals={false}
            tick={{ fontSize: 12, fill: '#4b5563' }}
            axisLine={{ stroke: '#d1d5db' }}
            tickLine={false}
          />
          <YAxis
            dataKey="skill"
            type="category"
            width={96}
            tick={{ fontSize: 12, fill: '#1f2937', fontWeight: 500 }}
            axisLine={false}
            tickLine={false}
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
              const row = item?.payload as SkillDemandItem | undefined;
              const pct = row ? ` (${row.sharePercent}% of postings)` : '';
              return [`${value.toLocaleString()} jobs${pct}`, 'Demand'];
            }}
          />
          <Bar
            dataKey="demandCount"
            name="Job Demand"
            fill="#2563eb"
            radius={[0, 4, 4, 0]}
            barSize={18}
            isAnimationActive={false}
          >
            <LabelList
              dataKey="demandCount"
              position="right"
              style={{ fontSize: 11, fill: '#4b5563', fontWeight: 500 }}
            />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
