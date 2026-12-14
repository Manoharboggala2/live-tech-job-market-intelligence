import type { ReactNode } from 'react';
import { NavLink } from 'react-router-dom';
import {
  Activity,
  Award,
  CalendarDays,
  Compass,
  FileBarChart2,
  Radar,
} from 'lucide-react';
import '../styles/career-intelligence.css';

const MODULE_TABS = [
  { label: 'Overview', path: '/career-intelligence', icon: Compass, end: true },
  { label: 'Readiness', path: '/career-intelligence/readiness', icon: Award },
  { label: 'Missions', path: '/career-intelligence/missions', icon: CalendarDays },
  { label: 'Skill Demand', path: '/career-intelligence/skill-demand', icon: Radar },
  { label: 'Progress', path: '/career-intelligence/progress', icon: Activity },
  { label: 'Reports', path: '/career-intelligence/reports', icon: FileBarChart2 },
];

interface CareerShellLayoutProps {
  title: string;
  subtitle: string;
  actions?: ReactNode;
  children: ReactNode;
}

export default function CareerShellLayout({
  title,
  subtitle,
  actions,
  children,
}: CareerShellLayoutProps) {
  return (
    <div className="ci-root p-4 sm:p-6 space-y-6">
      <header className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 border-b border-slate-200/80 pb-4">
        <div>
          <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-blue-700 bg-blue-50 border border-blue-200/80 px-2.5 py-0.5 rounded-full">
            Career Intelligence
          </span>
          <h1 className="text-2xl font-bold text-slate-900 mt-1.5">{title}</h1>
          <p className="text-sm text-slate-600 mt-0.5">{subtitle}</p>
        </div>
        {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
      </header>

      <nav
        aria-label="Career Intelligence modules"
        className="flex items-center gap-1.5 overflow-x-auto pb-1"
      >
        {MODULE_TABS.map((tab) => {
          const Icon = tab.icon;
          return (
            <NavLink
              key={tab.path}
              to={tab.path}
              end={tab.end}
              className={({ isActive }) =>
                `inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-semibold whitespace-nowrap transition-colors border ${
                  isActive
                    ? 'bg-slate-900 text-white border-slate-900 shadow-sm'
                    : 'bg-white/80 text-slate-700 border-slate-200 hover:bg-white hover:border-blue-300 hover:text-blue-700'
                }`
              }
            >
              <Icon size={14} />
              <span>{tab.label}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="ci-fade-in space-y-6">{children}</div>
    </div>
  );
}
