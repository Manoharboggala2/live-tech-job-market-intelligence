import { useState } from 'react';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell,
} from 'recharts';
import { DollarSign, TrendingUp, Globe, Users } from 'lucide-react';
import KPICard from '../components/common/KPICard';
import PageHeader from '../components/common/PageHeader';
import ChartCard from '../components/common/ChartCard';
import FilterBar from '../components/common/FilterBar';
import {
  salaryByRole, salaryByCountry, salaryByExperience,
  remoteVsOnsiteSalary, salaryDistribution,
} from '../data/mockData';

const COLORS = ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4', '#ec4899', '#14b8a6', '#f97316', '#6366f1'];

export default function SalaryIntelligence() {
  const [view, setView] = useState('By Role');
  const views = ['By Role', 'Distribution', 'By Country', 'By Experience', 'Remote vs On-site'];

  return (
    <div>
      <PageHeader title="Salary Intelligence" description="Salary benchmarks and compensation insights across roles, countries, and experience levels (USD, yearly)" />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <KPICard title="Median Salary" value="$142,000" change={8.3} changeLabel="YoY" icon={DollarSign} />
        <KPICard title="Highest Median" value="$172,000" changeLabel="ML Engineer" icon={TrendingUp} />
        <KPICard title="Countries" value="10" icon={Globe} />
        <KPICard title="Experience Levels" value="5" icon={Users} />
      </div>

      <div className="mb-6">
        <FilterBar options={views} selected={view} onChange={setView} />
      </div>

      {view === 'By Role' && (
        <ChartCard title="Salary Comparison by Role" subtitle="Min / Median / Max salary (USD/year)">
          <div className="h-96">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={salaryByRole} layout="vertical" margin={{ left: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" horizontal={false} />
                <XAxis type="number" tick={{ fontSize: 12 }} tickFormatter={(v) => `$${v / 1000}K`} />
                <YAxis dataKey="role" type="category" tick={{ fontSize: 12 }} width={130} />
                <Tooltip formatter={(value: number) => [`$${value.toLocaleString()}`, '']} contentStyle={{ borderRadius: 8, border: '1px solid #e5e7eb', fontSize: 13 }} />
                <Bar dataKey="min" fill="#93c5fd" name="Min" />
                <Bar dataKey="median" fill="#3b82f6" name="Median" />
                <Bar dataKey="max" fill="#1d4ed8" name="Max" />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <p className="text-xs text-gray-400 mt-3">All values in USD per year. Grouped bars show min, median, and max ranges.</p>
        </ChartCard>
      )}

      {view === 'Distribution' && (
        <ChartCard title="Salary Distribution" subtitle="Number of postings by salary range (USD/year)">
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={salaryDistribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis dataKey="range" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip contentStyle={{ borderRadius: 8, border: '1px solid #e5e7eb', fontSize: 13 }} />
                <Bar dataKey="count" fill="#8b5cf6" radius={[4, 4, 0, 0]} name="Postings" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      )}

      {view === 'By Country' && (
        <ChartCard title="Median Salary by Country" subtitle="All values normalized to USD per year">
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={salaryByCountry} layout="vertical" margin={{ left: 10 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" horizontal={false} />
                <XAxis type="number" tick={{ fontSize: 12 }} tickFormatter={(v) => `$${v / 1000}K`} />
                <YAxis dataKey="country" type="category" tick={{ fontSize: 12 }} width={120} />
                <Tooltip formatter={(value: number) => [`$${value.toLocaleString()}`, 'Median']} contentStyle={{ borderRadius: 8, border: '1px solid #e5e7eb', fontSize: 13 }} />
                <Bar dataKey="median" radius={[0, 4, 4, 0]} name="Median Salary">
                  {salaryByCountry.map((_, i) => (
                    <Cell key={i} fill={COLORS[i % COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      )}

      {view === 'By Experience' && (
        <ChartCard title="Salary by Experience Level" subtitle="Min / Median / Max by seniority (USD/year)">
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={salaryByExperience}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis dataKey="level" tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} tickFormatter={(v) => `$${v / 1000}K`} />
                <Tooltip formatter={(value: number) => [`$${value.toLocaleString()}`, '']} contentStyle={{ borderRadius: 8, border: '1px solid #e5e7eb', fontSize: 13 }} />
                <Bar dataKey="min" fill="#93c5fd" radius={[4, 4, 0, 0]} name="Min" />
                <Bar dataKey="median" fill="#3b82f6" radius={[4, 4, 0, 0]} name="Median" />
                <Bar dataKey="max" fill="#1d4ed8" radius={[4, 4, 0, 0]} name="Max" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      )}

      {view === 'Remote vs On-site' && (
        <ChartCard title="Remote vs Hybrid vs On-site Salary" subtitle="Median salary comparison (USD/year)">
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={remoteVsOnsiteSalary}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis dataKey="type" tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} tickFormatter={(v) => `$${v / 1000}K`} />
                <Tooltip formatter={(value: number, name: string) => { if (name === 'Median Salary') return [`$${value.toLocaleString()}`, name]; return [value.toLocaleString(), name]; }} contentStyle={{ borderRadius: 8, border: '1px solid #e5e7eb', fontSize: 13 }} />
                <Bar dataKey="median" fill="#10b981" radius={[4, 4, 0, 0]} name="Median Salary" />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-4 grid grid-cols-3 gap-4">
            {remoteVsOnsiteSalary.map((item) => (
              <div key={item.type} className="text-center p-3 bg-gray-50 rounded-lg">
                <p className="text-sm font-medium text-gray-700">{item.type}</p>
                <p className="text-lg font-bold text-gray-900">${(item.median / 1000).toFixed(0)}K</p>
                <p className="text-xs text-gray-500">{item.count.toLocaleString()} postings</p>
              </div>
            ))}
          </div>
        </ChartCard>
      )}
    </div>
  );
}
