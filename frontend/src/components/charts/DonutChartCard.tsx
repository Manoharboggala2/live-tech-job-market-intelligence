import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import type { DistributionItem } from '../../types';
import EmptyState from '../common/EmptyState';

const DEFAULT_PALETTE = [
  '#2563eb',
  '#059669',
  '#d97706',
  '#7c3aed',
  '#0891b2',
  '#dc2626',
  '#4f46e5',
  '#db2777',
];

interface DonutChartCardProps {
  data: DistributionItem[];
  colors?: string[];
  emptyMessage?: string;
}

export default function DonutChartCard({
  data,
  colors = DEFAULT_PALETTE,
  emptyMessage = 'No distribution data available for the selected filters.',
}: DonutChartCardProps) {
  if (data.length === 0) {
    return <EmptyState title="No matching records" message={emptyMessage} />;
  }

  return (
    <div className="flex flex-col sm:flex-row items-center gap-4 min-h-[260px]">
      <div className="w-full sm:w-1/2 h-60">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="count"
              nameKey="name"
              cx="50%"
              cy="50%"
              innerRadius={54}
              outerRadius={88}
              paddingAngle={2}
              isAnimationActive={false}
            >
              {data.map((entry, idx) => (
                <Cell key={entry.name} fill={colors[idx % colors.length]} />
              ))}
            </Pie>
            <Tooltip
              contentStyle={{
                backgroundColor: '#ffffff',
                borderRadius: 6,
                border: '1px solid #d1d5db',
                fontSize: 13,
              }}
              formatter={(value: number, name: string, item) => {
                const row = item?.payload as DistributionItem | undefined;
                const pct = row ? `${row.percentage}%` : '';
                return [`${value.toLocaleString()} (${pct})`, name];
              }}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>

      <div className="w-full sm:w-1/2 space-y-2 max-h-60 overflow-y-auto pr-1">
        {data.map((item, idx) => (
          <div
            key={item.name}
            className="flex items-center justify-between gap-2 text-xs py-1 border-b border-gray-100 last:border-0"
          >
            <div className="flex items-center gap-2 min-w-0">
              <span
                className="w-2.5 h-2.5 rounded-sm flex-shrink-0"
                style={{ backgroundColor: colors[idx % colors.length] }}
              />
              <span className="text-gray-700 font-medium truncate">{item.name}</span>
            </div>
            <div className="flex items-center gap-2 flex-shrink-0 tabular-nums">
              <span className="text-gray-500">{item.count.toLocaleString()}</span>
              <span className="text-gray-900 font-semibold w-11 text-right">
                {item.percentage}%
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
