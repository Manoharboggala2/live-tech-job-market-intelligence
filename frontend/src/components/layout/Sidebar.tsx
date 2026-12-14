import { NavLink, useLocation } from 'react-router-dom';
import {
  BarChart3,
  Briefcase,
  Search,
  Globe,
  Building2,
  ShieldCheck,
  TrendingUp,
  LayoutDashboard,
  UserCircle,
  FileText,
  Bookmark,
  ClipboardList,
  Target,
  BellRing,
  Bell,
  Sparkles,
  Menu,
  X,
  Compass,
  ChevronDown,
} from 'lucide-react';
import { useState } from 'react';
import { useOptionalAuth } from '../../context/AuthContext';

const careerSubItems = [
  { label: 'Overview', path: '/career-intelligence' },
  { label: 'Readiness Score', path: '/career-intelligence/readiness' },
  { label: 'Weekly Missions', path: '/career-intelligence/missions' },
  { label: 'Skill Demand', path: '/career-intelligence/skill-demand' },
  { label: 'Progress Timeline', path: '/career-intelligence/progress' },
  { label: 'Weekly Reports', path: '/career-intelligence/reports' },
];

const navItems = [
  { label: 'Market Overview', path: '/market-overview', icon: BarChart3 },
  { label: 'Job Explorer', path: '/jobs', icon: Briefcase },
  { label: 'Skill Intelligence', path: '/skill-explorer', icon: Search },
  { label: 'Location Intelligence', path: '/remote-intelligence', icon: Globe },
  { label: 'Company Intelligence', path: '/company-intelligence', icon: Building2 },
  { label: 'Data Quality', path: '/data-quality', icon: ShieldCheck },
];

export default function Sidebar() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const [careerOpen, setCareerOpen] = useState(() =>
    location.pathname.startsWith('/career-intelligence')
  );
  const auth = useOptionalAuth();
  const isAuthenticated = auth?.isAuthenticated ?? false;

  const allNavItems = isAuthenticated
    ? [
        ...navItems,
        { label: 'My Dashboard', path: '/dashboard', icon: LayoutDashboard },
        { label: 'For You', path: '/recommendations', icon: Sparkles },
        { label: 'Skill Match', path: '/skill-match', icon: Target },
        { label: 'Saved Jobs', path: '/saved-jobs', icon: Bookmark },
        { label: 'Applications', path: '/applications', icon: ClipboardList },
        { label: 'Job Alerts', path: '/job-alerts', icon: BellRing },
        { label: 'Notifications', path: '/notifications', icon: Bell },
        { label: 'My Profile', path: '/profile', icon: UserCircle },
        { label: 'Resume & Skills', path: '/profile/resume', icon: FileText },
      ]
    : navItems;

  const sidebarContent = (
    <div className="flex flex-col h-full">
      {/* Logo */}
      <div className="px-5 py-5 border-b border-slate-700/50">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 bg-blue-500 rounded-lg flex items-center justify-center flex-shrink-0">
            <TrendingUp size={20} className="text-white" />
          </div>
          <div className="min-w-0">
            <h1 className="text-sm font-semibold text-white leading-tight truncate">
              Tech Job Market
            </h1>
            <p className="text-[11px] text-slate-400 leading-tight">Intelligence Hub</p>
          </div>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto scrollbar-thin">
        {allNavItems.map((item) => {
          const Icon = item.icon;
          const isActive = location.pathname === item.path;
          return (
            <NavLink
              key={item.path}
              to={item.path}
              onClick={() => setMobileOpen(false)}
              className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-blue-500/15 text-blue-400 border border-blue-500/20'
                  : 'text-slate-300 hover:bg-slate-700/50 hover:text-white border border-transparent'
              }`}
            >
              <Icon size={18} className={isActive ? 'text-blue-400' : 'text-slate-400'} />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
        {isAuthenticated && (
          <div className="pt-1">
            <button
              type="button"
              aria-expanded={careerOpen}
              onClick={() => setCareerOpen((prev) => !prev)}
              className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors border ${
                location.pathname.startsWith('/career-intelligence')
                  ? 'bg-blue-500/15 text-blue-400 border-blue-500/20'
                  : 'text-slate-300 hover:bg-slate-700/50 hover:text-white border-transparent'
              }`}
            >
              <span className="flex items-center gap-3">
                <Compass
                  size={18}
                  className={
                    location.pathname.startsWith('/career-intelligence')
                      ? 'text-blue-400'
                      : 'text-slate-400'
                  }
                />
                <span>Career Intelligence</span>
              </span>
              <ChevronDown
                size={15}
                className={`transition-transform ${careerOpen ? 'rotate-180' : ''}`}
              />
            </button>
            {careerOpen && (
              <div className="mt-1 ml-4 pl-3 border-l border-slate-700/70 space-y-1">
                {careerSubItems.map((sub) => {
                  const active = location.pathname === sub.path;
                  return (
                    <NavLink
                      key={sub.path}
                      to={sub.path}
                      onClick={() => setMobileOpen(false)}
                      className={`block px-2.5 py-1.5 rounded-md text-xs font-medium transition-colors ${
                        active
                          ? 'bg-blue-500/15 text-blue-300'
                          : 'text-slate-400 hover:text-white hover:bg-slate-700/40'
                      }`}
                    >
                      {sub.label}
                    </NavLink>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </nav>

      {/* Footer */}
      <div className="px-5 py-4 border-t border-slate-700/50">
        <div className="flex items-center gap-2">
          <div className="w-2 h-2 bg-emerald-400 rounded-full" />
          <span className="text-xs text-slate-400">Live Analytics API</span>
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Mobile toggle */}
      <button
        onClick={() => setMobileOpen(!mobileOpen)}
        className="lg:hidden fixed top-4 left-4 z-50 p-2 bg-slate-800 rounded-lg text-white shadow-lg"
        aria-label="Toggle menu"
      >
        {mobileOpen ? <X size={20} /> : <Menu size={20} />}
      </button>

      {/* Mobile overlay */}
      {mobileOpen && (
        <div
          className="lg:hidden fixed inset-0 bg-black/50 z-30"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Sidebar - mobile */}
      <aside
        className={`lg:hidden fixed inset-y-0 left-0 z-40 w-64 bg-slate-900 transform transition-transform ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {sidebarContent}
      </aside>

      {/* Sidebar - desktop */}
      <aside className="hidden lg:block w-64 bg-slate-900 border-r border-slate-700/50 flex-shrink-0">
        {sidebarContent}
      </aside>
    </>
  );
}
